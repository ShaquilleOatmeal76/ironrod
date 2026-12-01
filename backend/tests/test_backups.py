"""Nightly backups and "Download my notes"."""

import gzip
import io
import json
import os
import sqlite3
import zipfile
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from tests.test_library import client  # noqa: F401

PW = "correct horse battery"


def vid(c, ref):
    return c.get("/api/refs/resolve", params={"q": ref}).json()["start_verse_id"]


def test_backup_copy_is_complete_and_checked(client, tmp_path):
    from app import backups
    client.post("/api/notes", json={"body_html": "<p>backed up thought</p>", "start_verse_id": vid(client, "Alma 32:21"),
                                    "end_verse_id": vid(client, "Alma 32:21")})
    r = client.post("/api/admin/backups")
    assert r.status_code == 200, r.text
    meta = r.json()
    assert meta["check"] == "ok" and meta["reason"] == "by hand" and meta["counts"]["notes"] >= 1
    path = backups.path_for(meta["name"])
    assert path and path.stat().st_size == meta["size"]
    # the gzip really is a working database with the note in it
    raw = tmp_path / "restored.db"
    raw.write_bytes(gzip.decompress(path.read_bytes()))
    c = sqlite3.connect(raw)
    assert c.execute("SELECT COUNT(*) FROM notes WHERE body_text LIKE '%backed up thought%'").fetchone()[0] == 1
    c.close()
    # no half-written leftovers
    assert not list(backups.folder().glob("*.partial*"))

    listing = client.get("/api/admin/backups").json()
    assert listing["items"][0]["name"] == meta["name"] and listing["keep_days"] == 14 and listing["last"]
    log = client.get("/api/admin/security-log", params={"q": "backup"}).json()["items"]
    assert log[0]["event"] == "backup" and log[0]["detail"]["name"] == meta["name"]


def test_backup_download_needs_password_and_admin(client):
    name = client.get("/api/admin/backups").json()["items"][0]["name"]
    assert client.post(f"/api/admin/backups/{name}/download", json={"password": "nope nope"}).status_code == 403
    r = client.post(f"/api/admin/backups/{name}/download", json={"password": PW})
    assert r.status_code == 200 and r.headers["content-type"] == "application/gzip"
    assert gzip.decompress(r.content)[:15] == b"SQLite format 3"
    # names are checked strictly: no reaching outside the folder
    for bad in ("../ironrod.db", "ironrod.db", "ironrod-2026-01-01-0300.db.gz"):
        assert client.post(f"/api/admin/backups/{bad}/download", json={"password": PW}).status_code in (404, 405)
    events = [i["event"] for i in client.get("/api/admin/security-log").json()["items"][:3]]
    assert "backup_download" in events

    # someone who isn't the admin can't list or download
    inv = client.post("/api/invites", json={"household_id": client.get("/api/me").json()["household_id"]}).json()
    other = TestClient(client.app, headers={"x-ironrod": "1"})
    other.post(f"/api/join/{inv['token']}", json={"username": "bkup", "display_name": "B", "password": PW})
    assert other.get("/api/admin/backups").status_code == 403
    assert other.post("/api/admin/backups").status_code == 403
    assert other.post(f"/api/admin/backups/{name}/download", json={"password": PW}).status_code == 403


def test_old_backups_are_pruned_but_three_always_stay(client):
    from app import backups
    folder = backups.folder()
    for f in folder.iterdir():
        f.unlink()
    now = datetime.now(timezone.utc)
    for days in (1, 5, 20, 30, 40):
        t = now - timedelta(days=days)
        name = f"ironrod-{t:%Y-%m-%d-%H%M%S}.db.gz"
        (folder / name).write_bytes(gzip.compress(b"x"))
        (folder / name.replace(".db.gz", ".json")).write_text(json.dumps({"created": t.strftime("%Y-%m-%d %H:%M:%S")}))
    removed = backups.prune(14)
    assert len(removed) == 2   # 30 and 40 days; 20 days survives as one of the newest three
    assert len(backups.list_backups()) == 3
    # newest is a day old, so one is due; right after making one, it isn't
    assert backups.due()
    backups.make_backup("test")
    assert not backups.due()
    for f in folder.iterdir():
        f.unlink()
    assert backups.due()


def test_download_my_notes(client):
    v = vid(client, "Alma 32:21")
    client.post("/api/notes", json={"body_html": "<h2>Faith</h2><p>Faith is <strong>not</strong> a perfect"
                                                 " <em>knowledge</em>.</p><ul><li>hope</li><li>true</li></ul>",
                                    "start_verse_id": v, "end_verse_id": v})
    labels = client.get("/api/highlight-labels").json()["labels"]
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": labels[0]["id"]})
    client.post("/api/journal/setup", json={"password": PW})
    client.put("/api/journal/2026-11-30", json={"html": "<p>quiet morning study</p>"})

    r = client.get("/api/me/export")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert "attachment" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    files = {n.split("/", 1)[1]: z.read(n).decode() for n in z.namelist()}
    assert set(files) == {"notes.md", "highlights.md", "journal.md", "data.json", "README.txt"}
    notes = files["notes.md"]
    assert "## Alma 32:21" in notes and "Faith is **not** a perfect *knowledge*." in notes
    assert "#### Faith" in notes and "- hope" in notes
    assert f"## {labels[0]['name']}" in files["highlights.md"] and "Alma 32:21" in files["highlights.md"]
    assert "quiet morning study" in files["journal.md"]
    data = json.loads(files["data.json"])
    assert data["user"] == "kade" and len(data["notes"]) >= 1 and data["journal"][0]["day"] == "2026-11-30"

    # with the journal locked, it's left out and the README says why
    client.app.state.journal_keys.clear()
    z = zipfile.ZipFile(io.BytesIO(client.get("/api/me/export").content))
    names = [n.split("/", 1)[1] for n in z.namelist()]
    assert "journal.md" not in names
    readme = z.read(next(n for n in z.namelist() if n.endswith("README.txt"))).decode()
    assert "journal was locked" in readme
    # only my own notes
    assert "backed up thought" in json.dumps(json.loads(z.read(next(n for n in z.namelist() if n.endswith("data.json")))))
    assert client.get("/api/admin/security-log", params={"q": "export"}).json()["items"][0]["event"] == "export"


def test_export_is_only_mine(client):
    inv = client.post("/api/invites", json={"household_id": client.get("/api/me").json()["household_id"]}).json()
    other = TestClient(client.app, headers={"x-ironrod": "1"})
    other.post(f"/api/join/{inv['token']}", json={"username": "exporter", "display_name": "E", "password": PW})
    z = zipfile.ZipFile(io.BytesIO(other.get("/api/me/export").content))
    data = json.loads(z.read(next(n for n in z.namelist() if n.endswith("data.json"))))
    assert data["notes"] == [] and data["highlights"] == [] and data["journal"] is None
    assert TestClient(client.app).get("/api/me/export").status_code == 401


def test_html_to_markdown_edge_cases():
    from app.routers.export import html_to_md
    assert html_to_md(None) == ""
    assert html_to_md('<p><a href="https://x.org">link</a> and <a href="javascript:alert(1)">bad</a></p>') == \
        "[link](https://x.org) and bad"
    assert html_to_md("<blockquote><p>a</p><p>b</p></blockquote>") == "> a\n>\n> b"
    assert html_to_md("<ol><li>one</li><li>two<ul><li>sub</li></ul></li></ol>") == "1. one\n2. two\n  - sub"


def test_background_loop_makes_a_backup_and_survives_errors(client, monkeypatch):
    import asyncio
    from app import backups
    for f in backups.folder().iterdir():
        f.unlink()
    seen = []

    async def go():
        task = asyncio.create_task(backups.run_forever(lambda m, e: seen.append((m, e)), first_wait=0, every=0.05))
        # copying the whole scripture library takes a few seconds on a slow machine
        for _ in range(300):
            if seen:
                break
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.3)   # a few more checks: none of them should back up again
        task.cancel()
    asyncio.run(go())
    assert seen and seen[0][0]["check"] == "ok" and seen[0][0]["reason"] == "nightly"
    assert len(backups.list_backups()) == 1   # only one: after that it isn't due

    # a failing backup is reported, not fatal
    seen.clear()
    monkeypatch.setattr(backups, "due", lambda: True)
    monkeypatch.setattr(backups, "make_backup", lambda reason: (_ for _ in ()).throw(OSError("disk full")))

    async def go2():
        task = asyncio.create_task(backups.run_forever(lambda m, e: seen.append((m, e)), first_wait=0, every=0.05))
        await asyncio.sleep(0.2)
        assert not task.done()
        task.cancel()
    asyncio.run(go2())
    assert seen and seen[0][0] is None and "disk full" in str(seen[0][1])
