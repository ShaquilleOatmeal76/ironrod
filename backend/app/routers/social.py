"""Family feed, comments and reactions."""

import json

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.deps import get_conn, get_refs, get_user_id
from app.routers.docs import para_ref
from app.routers.markup import REACTIONS, note_dict
from app.visibility import can_see_note, note_visible, person, same_household

router = APIRouter(prefix="/api", tags=["social"])


@router.get("/feed")
def feed(before: int | None = None, limit: int = Query(30, le=100), include_mine: bool = True,
         conn=Depends(get_conn), refs=Depends(get_refs), user_id=Depends(get_user_id)):
    """What the people you share with have been doing, newest first.
    Every item's visibility is checked again here, at read time."""
    items, cursor = [], before
    vis, vargs = note_visible("n", user_id)
    while len(items) < limit:
        rows = conn.execute(
            "SELECT * FROM activity WHERE (? IS NULL OR id < ?) ORDER BY id DESC LIMIT ?",
            (cursor, cursor, limit * 3)).fetchall()
        if not rows:
            break
        for a in rows:
            cursor = a["id"]
            if not include_mine and a["actor_id"] == user_id:
                continue
            item = _item(conn, refs, a, user_id, vis, vargs)
            if item:
                items.append(item)
                if len(items) >= limit:
                    break
    return {"items": items, "next": cursor if len(items) >= limit else None}


def _item(conn, refs, a, me, vis, vargs):
    base = {"id": a["id"], "verb": a["verb"], "at": a["created_at"], "actor": person(conn, a["actor_id"]),
            "mine": a["actor_id"] == me}
    if a["verb"] == "note":
        n = conn.execute(f"SELECT * FROM notes n WHERE n.id = ? AND {vis}", (a["object_id"], *vargs)).fetchone()
        if not n or (n["visibility"] == "private"):
            return None
        return {**base, "note": note_dict(conn, refs, n, me=me)}
    if a["verb"] == "comment":
        c = conn.execute("SELECT * FROM comments WHERE id = ?", (a["object_id"],)).fetchone()
        if not c or not can_see_note(conn, c["note_id"], me):
            return None
        n = conn.execute("SELECT * FROM notes WHERE id = ?", (c["note_id"],)).fetchone()
        if n["visibility"] == "private" and n["owner_id"] != me:
            return None
        return {**base, "comment": {"id": c["id"], "body": c["body"]},
                "note": {"id": n["id"], "text": n["body_text"][:160], "author": person(conn, n["owner_id"]),
                         "anchor": refs.describe(n["start_verse_id"], n["end_verse_id"]) if n["start_verse_id"] else None,
                         "para": para_ref(conn, n["para_id"]) if n["para_id"] else None}}
    if not same_household(conn, a["actor_id"], me):
        return None   # links and progress are shared with your household only
    if a["verb"] == "link":
        l = conn.execute("SELECT * FROM links WHERE id = ?", (a["object_id"],)).fetchone()
        if not l:
            return None
        return {**base, "label": l["label"], "a": refs.describe(l["a_start_verse_id"], l["a_end_verse_id"]),
                "b": refs.describe(l["b_start_verse_id"], l["b_end_verse_id"])}
    if a["verb"] == "para_link":
        l = conn.execute("SELECT * FROM para_links WHERE id = ?", (a["object_id"],)).fetchone()
        if not l:
            return None
        return {**base, "label": l["label"], "a": refs.describe(l["start_verse_id"], l["end_verse_id"]),
                "para": para_ref(conn, l["para_id"])}
    if a["verb"] == "milestone":
        return {**base, "milestone": json.loads(a["detail"] or "{}")}
    return None


# --- comments -----------------------------------------------------------------------
class CommentIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)


def _visible_or_404(conn, note_id, me):
    if not can_see_note(conn, note_id, me):
        raise HTTPException(404, "Note not found")


@router.get("/notes/{note_id}/comments")
def comments(note_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    _visible_or_404(conn, note_id, user_id)
    return [{"id": c["id"], "body": c["body"], "at": c["created_at"], "author": person(conn, c["author_id"]),
             "mine": c["author_id"] == user_id}
            for c in conn.execute("SELECT * FROM comments WHERE note_id = ? ORDER BY id", (note_id,))]


@router.post("/notes/{note_id}/comments", status_code=201)
def add_comment(note_id: int, body: CommentIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    _visible_or_404(conn, note_id, user_id)
    text = body.body.strip()
    if not text:
        raise HTTPException(422, "Comment is empty")
    with conn:
        cur = conn.execute("INSERT INTO comments (note_id, author_id, body) VALUES (?, ?, ?)", (note_id, user_id, text))
        conn.execute("INSERT INTO activity (actor_id, verb, object_id) VALUES (?, 'comment', ?)", (user_id, cur.lastrowid))
    return {"id": cur.lastrowid, "body": text, "author": person(conn, user_id), "mine": True}


@router.delete("/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    c = conn.execute("SELECT c.author_id, n.owner_id FROM comments c JOIN notes n ON n.id = c.note_id WHERE c.id = ?",
                     (comment_id,)).fetchone()
    # you can delete your own comments, and any comment on your own note
    if not c or user_id not in (c["author_id"], c["owner_id"]):
        raise HTTPException(404, "Comment not found")
    with conn:
        conn.execute("DELETE FROM comments WHERE id = ?", (comment_id,))
        conn.execute("DELETE FROM activity WHERE verb = 'comment' AND object_id = ?", (comment_id,))


# --- reactions ------------------------------------------------------------------------
class ReactionIn(BaseModel):
    emoji: str


@router.post("/notes/{note_id}/reactions")
def toggle_reaction(note_id: int, body: ReactionIn, conn=Depends(get_conn), refs=Depends(get_refs),
                    user_id=Depends(get_user_id)):
    _visible_or_404(conn, note_id, user_id)
    if body.emoji not in REACTIONS:
        raise HTTPException(422, "Unknown reaction")
    with conn:
        if conn.execute("SELECT 1 FROM reactions WHERE note_id = ? AND user_id = ? AND emoji = ?",
                        (note_id, user_id, body.emoji)).fetchone():
            conn.execute("DELETE FROM reactions WHERE note_id = ? AND user_id = ? AND emoji = ?",
                         (note_id, user_id, body.emoji))
        else:
            conn.execute("INSERT INTO reactions VALUES (?, ?, ?)", (note_id, user_id, body.emoji))
    n = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return note_dict(conn, refs, n, me=user_id)["reactions"]
