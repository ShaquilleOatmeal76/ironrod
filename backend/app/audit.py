"""The security log: who signed in, who failed, and what changed on accounts.

Every event goes three places:
  1. the auth_events table, shown to admins on the Security page (kept 180 days)
  2. one JSON line on the server's output, so `docker logs ironrod` shows it
  3. /data/logs/security.jsonl (rotated at 5 MB, 5 files): a file a log
     collector like Wazuh, Promtail or Filebeat can watch

Passwords, codes and tokens are never logged. Only the username that was typed,
where the request came from, and what happened.
"""

import json
import logging
import os
import random
import sys
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import Request

from app import netinfo

KEEP_DAYS = 180
_log = logging.getLogger("ironrod.security")


def _setup_logger():
    if _log.handlers:
        return
    _log.setLevel(logging.INFO)
    _log.propagate = False
    out = logging.StreamHandler(sys.stdout)
    out.setFormatter(logging.Formatter("%(message)s"))
    _log.addHandler(out)
    db = os.environ.get("IRONROD_DB", "data/ironrod.db")
    folder = Path(os.environ.get("IRONROD_LOG_DIR", Path(db).parent / "logs"))
    try:
        folder.mkdir(parents=True, exist_ok=True)
        f = RotatingFileHandler(folder / "security.jsonl", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
        f.setFormatter(logging.Formatter("%(message)s"))
        _log.addHandler(f)
    except OSError:
        pass   # read-only or missing folder: the table and stdout still work


def where(request: Request | None) -> str:
    if request is None:
        return "home"
    if request.headers.get("tailscale-user-login"):
        return "tailnet"
    return "internet" if netinfo.from_internet(request) else "home"


def record(conn, request: Request | None, event: str, outcome: str = "ok", *, user_id: int | None = None,
           username: str | None = None, actor_id: int | None = None, **detail) -> None:
    _setup_logger()
    ip = netinfo.client_ip(request) if request else None
    via = where(request)
    ua = ((request.headers.get("user-agent") or "") if request else "")[:200]
    username = (username or "").strip().lower()[:64] or None
    at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        with conn:
            conn.execute(
                "INSERT INTO auth_events (at, event, outcome, user_id, username, actor_id, ip, via, user_agent, detail)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (at, event, outcome, user_id, username, actor_id, ip, via, ua, json.dumps(detail) if detail else None))
            if random.random() < 0.02:
                conn.execute("DELETE FROM auth_events WHERE at < datetime('now', ?)", (f"-{KEEP_DAYS} days",))
    except Exception:  # never let logging break signing in
        pass
    _log.info(json.dumps({"ts": at.replace(" ", "T") + "Z", "app": "ironrod", "type": "security", "event": event,
                          "outcome": outcome, "user": username, "user_id": user_id, "actor_id": actor_id,
                          "ip": ip, "via": via, "device": netinfo.describe_device(ua), **detail}))
