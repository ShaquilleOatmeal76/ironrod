"""Read this week: a personal list of talks, speeches and chapters to get to soon.

Private to each person. Each item sits in a week (its Monday) or in the Later
pile (no week). When a new week starts, anything unread from before it counts
as Later, so the week starts clean. Pasting a Gospel Library or BYU link adds
it and imports it, so it can be read here.
"""

import re
import time
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.deps import get_conn, get_user_id
from app.importers import fetch, sources

router = APIRouter(prefix="/api/reading-list", tags=["reading list"])

IMPORTS_PER_HOUR = 20
_imports: dict[int, list[float]] = {}


def monday(today: date | None = None) -> date:
    d = today or date.today()
    return d - timedelta(days=d.weekday())


def _today(value: str | None) -> date:
    """The person's own date (their device knows their time zone); the server's if missing."""
    try:
        return date.fromisoformat(value) if value else date.today()
    except ValueError:
        return date.today()


def _row(r, week: date) -> dict:
    href = f"/doc/{r['doc_id']}" if r["doc_id"] else r["href"]
    this_week = bool(r["week_start"]) and r["week_start"] >= week.isoformat()
    return {"id": r["id"], "title": r["title"], "subtitle": r["subtitle"], "href": href,
            "doc_id": r["doc_id"], "kind": r["kind"] or ("chapter" if r["href"] else None),
            "added_at": r["added_at"], "done_at": r["done_at"], "done": bool(r["done_at"]),
            "week": "this" if this_week else "later"}


_SELECT = ("SELECT rl.*, c.kind FROM reading_list rl LEFT JOIN docs d ON d.id = rl.doc_id"
           " LEFT JOIN collections c ON c.id = d.collection_id WHERE rl.user_id = ?")


@router.get("")
def get_list(today: str | None = None, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    week = monday(_today(today))
    rows = [_row(r, week) for r in conn.execute(_SELECT + " ORDER BY rl.added_at, rl.id", (user_id,))]
    return {"week_start": week.isoformat(),
            "this_week": [r for r in rows if not r["done"] and r["week"] == "this"],
            "later": [r for r in rows if not r["done"] and r["week"] == "later"],
            # read this week, newest first
            "done": sorted([r for r in rows if r["done"] and r["done_at"] >= week.isoformat()],
                           key=lambda r: r["done_at"], reverse=True)}


@router.get("/doc/{doc_id}")
def for_doc(doc_id: int, today: str | None = None, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    r = conn.execute(_SELECT + " AND rl.doc_id = ?", (user_id, doc_id)).fetchone()
    return {"item": _row(r, monday(_today(today))) if r else None}


class AddIn(BaseModel):
    doc_id: int | None = None
    url: str | None = Field(None, max_length=400)
    # a scripture chapter: /read/<volume>/<book>/<chapter>
    href: str | None = Field(None, max_length=120, pattern=r"^/read/[a-z0-9-]+/[a-z0-9-]+/\d{1,3}$")
    later: bool = False
    today: str | None = None


def _limit(user_id: int):
    now = time.time()
    recent = [t for t in _imports.get(user_id, []) if now - t < 3600]
    if len(recent) >= IMPORTS_PER_HOUR:
        raise HTTPException(429, "That's a lot of new links for one hour. Try again a bit later.")
    _imports[user_id] = recent + [now]


@router.post("", status_code=201)
def add(body: AddIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    week = monday(_today(body.today))
    doc_id, href, title, subtitle = body.doc_id, None, None, None
    if body.url:
        _limit(user_id)
        try:
            doc_id = sources.single(conn, body.url)
        except fetch.FetchError as e:
            msg = str(e)
            if msg.startswith("couldn't reach") or re.match(r"^\d{3} from ", msg):   # network trouble, not a bad link
                msg = "Couldn't reach the Gospel Library just now. Try again in a minute."
            raise HTTPException(422, msg) from None
    if doc_id:
        d = conn.execute("SELECT d.title, d.author, d.date_label, c.title AS coll, c.kind FROM docs d"
                         " JOIN collections c ON c.id = d.collection_id WHERE d.id = ?", (doc_id,)).fetchone()
        if not d:
            raise HTTPException(404, "Not found")
        title = d["title"]
        subtitle = " · ".join(x for x in (d["author"], d["date_label"] if d["kind"] in ("conference", "byu") else d["coll"]) if x)
    elif body.href:
        _, _, vol, book, ch = body.href.split("/")
        b = conn.execute("SELECT b.title FROM books b JOIN volumes v ON v.id = b.volume_id WHERE v.slug = ? AND b.slug = ?",
                         (vol, book)).fetchone()
        if not b:
            raise HTTPException(404, "No such chapter")
        href, title, subtitle = body.href, f"{b['title']} {ch}", "Scriptures"
    else:
        raise HTTPException(422, "Nothing to add")
    when = None if body.later else week.isoformat()
    existing = conn.execute("SELECT id FROM reading_list WHERE user_id = ? AND (doc_id = ? OR href = ?)",
                            (user_id, doc_id, href)).fetchone()
    with conn:
        if existing:   # already listed: bring it back to this week (or Later), unread
            conn.execute("UPDATE reading_list SET week_start = ?, done_at = NULL WHERE id = ?", (when, existing["id"]))
            rid = existing["id"]
        else:
            rid = conn.execute("INSERT INTO reading_list (user_id, doc_id, href, title, subtitle, week_start)"
                               " VALUES (?, ?, ?, ?, ?, ?)", (user_id, doc_id, href, title, subtitle, when)).lastrowid
    return _row(conn.execute(_SELECT + " AND rl.id = ?", (user_id, rid)).fetchone(), week)


class PatchIn(BaseModel):
    done: bool | None = None
    week: str | None = Field(None, pattern="^(this|later)$")
    today: str | None = None


@router.patch("/{item_id}")
def update(item_id: int, body: PatchIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    week = monday(_today(body.today))
    if not conn.execute("SELECT 1 FROM reading_list WHERE id = ? AND user_id = ?", (item_id, user_id)).fetchone():
        raise HTTPException(404, "Not on your list")
    with conn:
        if body.done is not None:
            # stamped with the person's own date, so "read this week" matches their week
            stamp = f"{_today(body.today).isoformat()} {time.strftime('%H:%M:%S', time.gmtime())}"
            conn.execute("UPDATE reading_list SET done_at = ? WHERE id = ?", (stamp if body.done else None, item_id))
            if not body.done and body.week is None:   # un-checking puts it back on this week
                conn.execute("UPDATE reading_list SET week_start = ? WHERE id = ?", (week.isoformat(), item_id))
        if body.week:
            conn.execute("UPDATE reading_list SET week_start = ? WHERE id = ?",
                         (week.isoformat() if body.week == "this" else None, item_id))
    return _row(conn.execute(_SELECT + " AND rl.id = ?", (user_id, item_id)).fetchone(), week)


@router.delete("/{item_id}", status_code=204)
def remove(item_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    with conn:
        conn.execute("DELETE FROM reading_list WHERE id = ? AND user_id = ?", (item_id, user_id))
