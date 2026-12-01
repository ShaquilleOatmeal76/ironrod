"""Nightly database backups.

How it works:
  - Once a day (checked every 10 minutes) Iron Rod copies the live database
    with SQLite's own online backup, which is safe while people are using it.
  - The copy is checked with `PRAGMA quick_check`, then gzipped into
    /data/backups/ironrod-YYYY-MM-DD-HHMM.db.gz, with a small .json beside it
    describing the copy (when, why, size, check result, counts).
  - Backups older than IRONROD_BACKUP_KEEP days (default 14) are deleted, but
    the newest three are always kept, so a long outage never leaves you with none.

Backups live on the same disk as the database, which protects against mistakes
and bad updates, not against the disk dying. docs/BACKUPS.md explains how to
pull copies onto another machine.

Journal entries are stored encrypted, so they stay encrypted in every backup.
"""

import asyncio
import gzip
import json
import os
import re
import shutil
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import db

KEEP_DAYS = int(os.environ.get("IRONROD_BACKUP_KEEP", "14"))
EVERY_HOURS = float(os.environ.get("IRONROD_BACKUP_HOURS", "24"))
ENABLED = os.environ.get("IRONROD_BACKUPS", "1") == "1"
ALWAYS_KEEP = 3
NAME = re.compile(r"^ironrod-\d{4}-\d{2}-\d{2}-\d{4,6}\.db\.gz$")

_lock = threading.Lock()   # one backup at a time, whether nightly or "back up now"


def folder() -> Path:
    return Path(os.environ.get("IRONROD_BACKUP_DIR", db.DB_PATH.parent / "backups"))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _meta_path(gz: Path) -> Path:
    return gz.with_name(gz.name.removesuffix(".db.gz") + ".json")


def make_backup(reason: str = "nightly", source: Path | None = None) -> dict:
    """Copy, check, compress. Returns the description that's saved beside it."""
    source = source or db.DB_PATH
    out = folder()
    out.mkdir(parents=True, exist_ok=True)
    with _lock:
        stamp = _now()
        name = f"ironrod-{stamp:%Y-%m-%d-%H%M%S}.db.gz"
        raw = out / (name + ".partial-db")
        gz_tmp = out / (name + ".partial")
        try:
            # A separate connection, so a backup never holds up the app's own one.
            src = sqlite3.connect(source)
            dst = sqlite3.connect(raw)
            try:
                src.backup(dst)
            finally:
                src.close()
            try:
                check = dst.execute("PRAGMA quick_check").fetchone()[0]
                counts = {}
                for table in ("users", "notes", "highlights", "journal_entries"):
                    try:
                        counts[table] = dst.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    except sqlite3.Error:
                        pass
            finally:
                dst.close()
            raw_size = raw.stat().st_size
            with open(raw, "rb") as f_in, gzip.open(gz_tmp, "wb", compresslevel=6) as f_out:
                shutil.copyfileobj(f_in, f_out, 1024 * 1024)
            final = out / name
            gz_tmp.replace(final)   # appears all at once, never half-written
            meta = {"name": name, "created": stamp.strftime("%Y-%m-%d %H:%M:%S"), "reason": reason,
                    "size": final.stat().st_size, "db_size": raw_size, "check": check, "counts": counts}
            _meta_path(final).write_text(json.dumps(meta, indent=1))
        finally:
            raw.unlink(missing_ok=True)
            gz_tmp.unlink(missing_ok=True)
        prune()
        return meta


def _read_meta(gz: Path) -> dict:
    try:
        meta = json.loads(_meta_path(gz).read_text())
    except (OSError, ValueError):
        st = gz.stat()
        meta = {"name": gz.name, "created": datetime.fromtimestamp(st.st_mtime, timezone.utc)
                .strftime("%Y-%m-%d %H:%M:%S"), "reason": "unknown", "check": None, "counts": {}}
    meta["size"] = gz.stat().st_size
    meta["name"] = gz.name
    return meta


def list_backups() -> list[dict]:
    out = folder()
    if not out.is_dir():
        return []
    items = [_read_meta(p) for p in out.iterdir() if NAME.match(p.name) and p.is_file()]
    return sorted(items, key=lambda m: m["name"], reverse=True)


def path_for(name: str) -> Path | None:
    """The file for a backup name, or None. Names are checked strictly so a
    request can never reach outside the backups folder."""
    if not NAME.match(name):
        return None
    p = folder() / name
    return p if p.is_file() else None


def prune(keep_days: int | None = None) -> list[str]:
    keep_days = KEEP_DAYS if keep_days is None else keep_days
    cutoff = (_now() - timedelta(days=keep_days)).strftime("%Y-%m-%d %H:%M:%S")
    removed = []
    for m in list_backups()[ALWAYS_KEEP:]:
        if m["created"] < cutoff:
            p = folder() / m["name"]
            p.unlink(missing_ok=True)
            _meta_path(p).unlink(missing_ok=True)
            removed.append(m["name"])
    # leftovers from a backup that was interrupted (power cut, restart)
    out = folder()
    if out.is_dir():
        for p in out.glob("*.partial*"):
            if not _lock.locked():
                p.unlink(missing_ok=True)
    return removed


def last_backup_at() -> datetime | None:
    items = list_backups()
    if not items:
        return None
    return datetime.strptime(items[0]["created"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)


def due() -> bool:
    last = last_backup_at()
    return last is None or _now() - last >= timedelta(hours=EVERY_HOURS)


def status() -> dict:
    last = last_backup_at()
    nxt = (last + timedelta(hours=EVERY_HOURS)) if last else None
    return {"enabled": ENABLED, "keep_days": KEEP_DAYS, "every_hours": EVERY_HOURS,
            "last": last.strftime("%Y-%m-%d %H:%M:%S") if last else None,
            "next": nxt.strftime("%Y-%m-%d %H:%M:%S") if nxt else None}


async def run_forever(on_done=None, first_wait: float = 60, every: float = 600):
    """Started when the app starts. Waits a minute (so startup stays quick),
    then checks every 10 minutes whether a backup is due."""
    await asyncio.sleep(first_wait)
    while True:
        try:
            if due():
                meta = await asyncio.to_thread(make_backup, "nightly")
                print(json.dumps({"app": "ironrod", "type": "backup", "name": meta["name"], "check": meta["check"]}))
                if on_done:
                    on_done(meta, None)
        except Exception as e:   # a failed backup must never take the app down
            print(json.dumps({"app": "ironrod", "type": "backup", "error": str(e)[:300]}))
            if on_done:
                on_done(None, e)
        await asyncio.sleep(every)
