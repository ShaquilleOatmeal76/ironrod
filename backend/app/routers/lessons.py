"""A Come Follow Me week as a reading list.

The list is: the lesson itself, then each chapter of the week's reading, then
the talks the lesson points to (and any other page it links that's imported
here). Checking items off is per person. A chapter also counts as done if you
marked it read any time since the week started.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.deps import get_conn, get_user_id
from app.routers.plans import _lesson_chapters

router = APIRouter(prefix="/api/lessons", tags=["lessons"])

CHURCH = "https://www.churchofjesuschrist.org/study"


def _lesson(conn, doc_id: int):
    d = conn.execute("SELECT d.*, c.kind FROM docs d JOIN collections c ON c.id = d.collection_id WHERE d.id = ?",
                     (doc_id,)).fetchone()
    if not d or d["kind"] != "cfm":
        raise HTTPException(404, "Not a Come Follow Me lesson")
    return d


def plan_items(conn, d, user_id: int) -> list[dict]:
    items = [{"key": f"doc:{d['id']}", "kind": "lesson", "title": "The lesson", "sub": d["title"],
              "href": f"/doc/{d['id']}", "external": False}]
    for cid in _lesson_chapters(conn, d["id"]):
        c = conn.execute("SELECT c.number, b.slug, b.title, v.slug AS volume FROM chapters c JOIN books b ON b.id = c.book_id"
                         " JOIN volumes v ON v.id = b.volume_id WHERE c.id = ?", (cid,)).fetchone()
        title = "D&C" if c["title"] == "Doctrine and Covenants" else c["title"]
        items.append({"key": f"ch:{cid}", "kind": "chapter", "title": f"{title} {c['number']}", "sub": None,
                      "href": f"/read/{c['volume']}/{c['slug']}/{c['number']}", "external": False})
    seen = set()
    for link in conn.execute(
            "SELECT l.text, l.uri FROM doc_links l JOIN doc_paras p ON p.id = l.para_id"
            " WHERE p.doc_id = ? AND l.kind = 'doc' AND l.note_id IS NULL ORDER BY p.position, l.position", (d["id"],)):
        uri = link["uri"]
        if uri in seen:
            continue
        seen.add(uri)
        target = conn.execute("SELECT id, title, author FROM docs WHERE source_uri = ?", (uri,)).fetchone()
        if target:
            items.append({"key": f"doc:{target['id']}", "kind": "talk" if uri.startswith("/general-conference") else "page",
                          "title": target["title"], "sub": target["author"], "href": f"/doc/{target['id']}", "external": False})
        elif uri.startswith("/general-conference/"):
            items.append({"key": f"uri:{uri}", "kind": "talk", "title": link["text"], "sub": "on the Church site",
                          "href": f"{CHURCH}{uri}?lang=eng", "external": True})
    done = {r[0] for r in conn.execute("SELECT item FROM lesson_progress WHERE owner_id = ? AND doc_id = ?",
                                       (user_id, d["id"]))}
    read = {r[0] for r in conn.execute("SELECT chapter_id FROM reading_log WHERE owner_id = ? AND read_on >= ?",
                                       (user_id, d["week_start"] or "0000"))}
    for it in items:
        it["done"] = it["key"] in done or (it["kind"] == "chapter" and int(it["key"][3:]) in read)
    return items


@router.get("/{doc_id}")
def lesson_plan(doc_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    d = _lesson(conn, doc_id)
    items = plan_items(conn, d, user_id)
    return {"doc_id": d["id"], "title": d["title"], "reading": d["reading"], "date_label": d["date_label"],
            "items": items, "done": sum(i["done"] for i in items)}


class DoneIn(BaseModel):
    item: str = Field(pattern=r"^(doc:\d+|ch:\d+|uri:/[\w\-/.]{1,200})$")
    done: bool = True


@router.put("/{doc_id}/done")
def set_done(doc_id: int, body: DoneIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    d = _lesson(conn, doc_id)
    if body.item not in {i["key"] for i in plan_items(conn, d, user_id)}:
        raise HTTPException(404, "That isn't part of this lesson")
    with conn:
        if body.done:
            conn.execute("INSERT OR IGNORE INTO lesson_progress (owner_id, doc_id, item) VALUES (?, ?, ?)",
                         (user_id, doc_id, body.item))
        else:
            conn.execute("DELETE FROM lesson_progress WHERE owner_id = ? AND doc_id = ? AND item = ?",
                         (user_id, doc_id, body.item))
    return lesson_plan(doc_id, conn, user_id)
