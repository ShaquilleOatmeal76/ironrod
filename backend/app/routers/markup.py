"""Markup endpoints: references, highlights, notes, tags and links."""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app import notes_html
from app.deps import get_conn, get_refs, get_user_id
from app.search import fts_query
from app.routers.docs import para_ref
from app.visibility import (default_share, household_owned, is_shared, legacy_visibility, my_group_ids,
                            note_groups, note_visible, person, summary)

router = APIRouter(prefix="/api", tags=["markup"])

from app.routers.highlights import resolve_label, set_verse_range, set_words, word_marks
MAX_NOTE_HTML = 50_000


# --- helpers -------------------------------------------------------------
def _check_range(conn, start: int | None, end: int | None, required=True):
    if start is None and end is None and not required:
        return None, None
    if start is None or end is None or end < start:
        raise HTTPException(422, "Invalid verse range")
    if conn.execute("SELECT COUNT(*) FROM verses WHERE id IN (?, ?)", (start, end)).fetchone()[0] != (1 if start == end else 2):
        raise HTTPException(422, "Unknown verse")
    return start, end


def _chapter_bounds(conn, volume, book, chapter):
    row = conn.execute(
        "SELECT MIN(vs.id), MAX(vs.id) FROM verses vs JOIN chapters c ON c.id = vs.chapter_id"
        " JOIN books b ON b.id = c.book_id JOIN volumes v ON v.id = b.volume_id"
        " WHERE v.slug = ? AND b.slug = ? AND c.number = ?", (volume, book, chapter)).fetchone()
    if row[0] is None:
        raise HTTPException(404, "Chapter not found")
    return row


VISIBILITIES = ("private", "household", "selected")
REACTIONS = ("\u2764\ufe0f", "\U0001f64f", "\U0001f4a1", "\U0001f44d")   # heart, praying hands, light bulb, thumbs up


def note_dict(conn, refs, row, relation="on", me: int | None = None):
    tags = [r[0] for r in conn.execute(
        "SELECT t.name FROM note_tags nt JOIN tags t ON t.id = nt.tag_id WHERE nt.note_id = ? ORDER BY t.name",
        (row["id"],))]
    mentions = [refs.describe(r[0], r[1]) for r in conn.execute(
        "SELECT start_verse_id, end_verse_id FROM note_refs WHERE note_id = ? ORDER BY start_verse_id",
        (row["id"],))]
    anchor = refs.describe(row["start_verse_id"], row["end_verse_id"]) if row["start_verse_id"] else None
    para = para_ref(conn, row["para_id"]) if row["para_id"] else None
    groups = note_groups(conn, row["id"])
    reactions = {}
    mine_r = set()
    for emoji, uid in conn.execute("SELECT emoji, user_id FROM reactions WHERE note_id = ?", (row["id"],)):
        reactions[emoji] = reactions.get(emoji, 0) + 1
        if uid == me:
            mine_r.add(emoji)
    comments = conn.execute("SELECT COUNT(*) FROM comments WHERE note_id = ?", (row["id"],)).fetchone()[0]
    return {
        "id": row["id"], "html": row["body_html"], "text": row["body_text"], "tags": tags,
        "anchor": anchor, "para": para, "mentions": mentions, "relation": relation,
        "created_at": row["created_at"], "updated_at": row["updated_at"],
        "author": person(conn, row["owner_id"]), "mine": row["owner_id"] == me,
        "visibility": summary(bool(row["share_everyone"]), bool(row["share_household"]), bool(groups)),
        "share": {"everyone": bool(row["share_everyone"]), "household": bool(row["share_household"]), "groups": groups},
        "groups": groups, "comments": comments,
        "reactions": [{"emoji": e, "count": reactions.get(e, 0), "mine": e in mine_r} for e in REACTIONS],
    }


def _save_note_parts(conn, note_id: int, parsed: dict):
    conn.execute("DELETE FROM note_refs WHERE note_id = ?", (note_id,))
    conn.execute("DELETE FROM note_tags WHERE note_id = ?", (note_id,))
    valid_max = conn.execute("SELECT MAX(id) FROM verses").fetchone()[0]
    for start, end in parsed["refs"]:
        if end <= valid_max:
            conn.execute("INSERT OR IGNORE INTO note_refs VALUES (?, ?, ?)", (note_id, start, end))
    for name in parsed["tags"]:
        name = name[:40]
        conn.execute("INSERT OR IGNORE INTO tags (name) VALUES (?)", (name,))
        tag_id = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()[0]
        conn.execute("INSERT OR IGNORE INTO note_tags VALUES (?, ?)", (note_id, tag_id))


# --- references ------------------------------------------------------------
@router.get("/refs/resolve")
def resolve_ref(q: str, refs=Depends(get_refs)):
    ref = refs.parse(q)
    if not ref:
        raise HTTPException(404, "Couldn't read that reference")
    return refs.describe(ref.start_verse_id, ref.end_verse_id)


@router.get("/refs/suggest")
def suggest_refs(q: str = "", refs=Depends(get_refs)):
    """Autocomplete for @references: a full match, or books to finish typing."""
    ref = refs.parse(q)
    if ref:
        return {"refs": [refs.describe(ref.start_verse_id, ref.end_verse_id)], "books": []}
    books = refs.suggest_books(q.strip()) if q.strip() else []
    return {"refs": [], "books": [{"title": b.title, "slug": b.slug, "chapters": b.chapters} for b in books]}


# --- chapter overview --------------------------------------------------------
@router.get("/annotations/{volume}/{book}/{chapter}")
def chapter_annotations(volume: str, book: str, chapter: int, conn=Depends(get_conn),
                        user_id=Depends(get_user_id)):
    """Per-verse highlight (your label id) and note/link counts, keyed by verse number."""
    first, last = _chapter_bounds(conn, volume, book, chapter)
    out: dict[int, dict] = {}

    def slot(verse_id):
        return out.setdefault(verse_id - first + 1, {"highlight": None, "notes": 0, "links": 0})

    for h in conn.execute(
            "SELECT start_verse_id, end_verse_id, label_id FROM highlights"
            " WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ? AND start_offset IS NULL ORDER BY id",
            (user_id, last, first)):
        for vid in range(max(h[0], first), min(h[1], last) + 1):
            slot(vid)["highlight"] = h[2]
    for vid, marks in word_marks(conn, user_id, first, last).items():
        slot(vid)["marks"] = marks

    vis, vargs = note_visible("n", user_id)
    note_ranges = conn.execute(
        f"SELECT n.id, n.start_verse_id, n.end_verse_id FROM notes n WHERE n.start_verse_id <= ? AND n.end_verse_id >= ? AND {vis}"
        f" UNION SELECT r.note_id, r.start_verse_id, r.end_verse_id FROM note_refs r JOIN notes n ON n.id = r.note_id"
        f" WHERE r.start_verse_id <= ? AND r.end_verse_id >= ? AND {vis}",
        (last, first, *vargs, last, first, *vargs)).fetchall()
    hh, hargs = household_owned("l", user_id)
    counted = set()
    for note_id, s, e in note_ranges:
        for vid in range(max(s, first), min(e, last) + 1):
            if (note_id, vid) not in counted:
                counted.add((note_id, vid))
                slot(vid)["notes"] += 1

    for s1, e1, s2, e2 in conn.execute(
            "SELECT a_start_verse_id, a_end_verse_id, b_start_verse_id, b_end_verse_id FROM links l"
            f" WHERE ((a_start_verse_id <= ? AND a_end_verse_id >= ?) OR (b_start_verse_id <= ? AND b_end_verse_id >= ?)) AND {hh}",
            (last, first, last, first, *hargs)):
        touched = set(range(max(s1, first), min(e1, last) + 1)) | set(range(max(s2, first), min(e2, last) + 1))
        for vid in touched:
            slot(vid)["links"] += 1
    for s1, e1 in conn.execute(
            f"SELECT start_verse_id, end_verse_id FROM para_links l WHERE start_verse_id <= ? AND end_verse_id >= ? AND {hh}",
            (last, first, *hargs)):
        for vid in range(max(s1, first), min(e1, last) + 1):
            slot(vid)["links"] += 1
    return out


# --- a passage, for reading in place ("peek") ---------------------------------
PASSAGE_MAX = 200


@router.get("/passage")
def passage(start: int, end: int | None = None, conn=Depends(get_conn), refs=Depends(get_refs),
            user_id=Depends(get_user_id)):
    """The verses of a range with their numbers and my highlights, for showing a
    reference without leaving the page. Long ranges stop after 200 verses."""
    end = start if end is None else end
    _check_range(conn, start, end)
    last = min(end, start + PASSAGE_MAX - 1)
    rows = conn.execute(
        "SELECT v.id, v.number, v.text, c.number AS chapter FROM verses v JOIN chapters c ON c.id = v.chapter_id"
        " WHERE v.id BETWEEN ? AND ? ORDER BY v.id", (start, last)).fetchall()
    marks = conn.execute(
        "SELECT start_verse_id, end_verse_id, label_id FROM highlights WHERE owner_id = ?"
        " AND start_verse_id <= ? AND end_verse_id >= ? AND start_offset IS NULL", (user_id, last, start)).fetchall()
    verses = []
    for r in rows:
        hl = next((m["label_id"] for m in marks if m["start_verse_id"] <= r["id"] <= m["end_verse_id"]), None)
        verses.append({"id": r["id"], "number": r["number"], "chapter": r["chapter"], "text": r["text"], "highlight": hl})
    vis, vargs = note_visible("n", user_id)
    notes = conn.execute(f"SELECT COUNT(*) FROM notes n WHERE n.start_verse_id <= ? AND n.end_verse_id >= ? AND {vis}",
                         (end, start, *vargs)).fetchone()[0]
    return {"ref": refs.describe(start, end), "verses": verses, "truncated": last < end, "notes": notes}


def cited_by(conn, start: int, end: int, limit: int = 30) -> list[dict]:
    """Imported pages that point to these verses: study helps first, then talks,
    lessons, hymns and books. [{doc_id, title, kind, collection, para, text}]"""
    rows = conn.execute(
        "SELECT d.id, d.title, d.author, c.kind, c.title AS collection, p.position, p.text,"
        " CASE c.kind WHEN 'help' THEN 0 WHEN 'conference' THEN 1 WHEN 'cfm' THEN 2 ELSE 3 END AS rank"
        " FROM doc_links l JOIN doc_paras p ON p.id = l.para_id JOIN docs d ON d.id = p.doc_id"
        " JOIN collections c ON c.id = d.collection_id"
        " WHERE l.kind = 'scripture' AND l.start_verse_id <= ? AND l.end_verse_id >= ?"
        " ORDER BY rank, d.published DESC, d.id, p.position", (end, start)).fetchall()
    out, seen = [], set()
    for r in rows:
        if r["id"] in seen:
            continue
        seen.add(r["id"])
        text = r["text"] if len(r["text"]) <= 180 else r["text"][:177].rsplit(" ", 1)[0] + "…"
        out.append({"doc_id": r["id"], "title": r["title"], "author": r["author"], "kind": r["kind"],
                    "collection": r["collection"], "para": r["position"], "text": text})
        if len(out) >= limit:
            break
    return out


# --- one verse in detail -------------------------------------------------------
@router.get("/verses/{verse_id}")
def verse_details(verse_id: int, end: int | None = None, conn=Depends(get_conn), refs=Depends(get_refs),
                  user_id=Depends(get_user_id)):
    """One verse, or a range with ?end=<verse id>: highlight, notes and links that touch it."""
    start, end = verse_id, (end if end is not None else verse_id)
    _check_range(conn, start, end)
    hl = conn.execute(
        "SELECT label_id FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ?"
        " AND start_offset IS NULL ORDER BY id DESC LIMIT 1", (user_id, start, start)).fetchone()
    vis, vargs = note_visible("n", user_id)
    on = conn.execute(
        f"SELECT n.* FROM notes n WHERE n.start_verse_id <= ? AND n.end_verse_id >= ? AND {vis} ORDER BY n.created_at DESC",
        (end, start, *vargs)).fetchall()
    mentioned = conn.execute(
        f"SELECT n.* FROM notes n JOIN note_refs r ON r.note_id = n.id"
        f" WHERE r.start_verse_id <= ? AND r.end_verse_id >= ? AND {vis} AND n.id NOT IN"
        f" (SELECT id FROM notes WHERE start_verse_id <= ? AND end_verse_id >= ?)"
        f" GROUP BY n.id ORDER BY n.created_at DESC", (end, start, *vargs, end, start)).fetchall()
    hh, hargs = household_owned("l", user_id)
    links = []
    for l in conn.execute(
            f"SELECT * FROM links l WHERE ((a_start_verse_id <= ? AND a_end_verse_id >= ?)"
            f" OR (b_start_verse_id <= ? AND b_end_verse_id >= ?)) AND {hh} ORDER BY created_at DESC",
            (end, start, end, start, *hargs)):
        on_a = l["a_start_verse_id"] <= end and l["a_end_verse_id"] >= start
        other = (l["b_start_verse_id"], l["b_end_verse_id"]) if on_a else (l["a_start_verse_id"], l["a_end_verse_id"])
        links.append({"id": l["id"], "label": l["label"], "kind": "verse", "other": refs.describe(*other),
                      "author": person(conn, l["owner_id"]), "mine": l["owner_id"] == user_id})
    for l in conn.execute(
            f"SELECT * FROM para_links l WHERE start_verse_id <= ? AND end_verse_id >= ? AND {hh} ORDER BY created_at DESC",
            (end, start, *hargs)):
        links.append({"id": l["id"], "label": l["label"], "kind": "para", "other": para_ref(conn, l["para_id"]),
                      "author": person(conn, l["owner_id"]), "mine": l["owner_id"] == user_id})
    return {
        "ref": refs.describe(start, end),
        "cited_by": cited_by(conn, start, end),
        "highlight": hl[0] if hl else None,
        "notes": [note_dict(conn, refs, n, "on", user_id) for n in on]
                 + [note_dict(conn, refs, n, "mentions", user_id) for n in mentioned],
        "links": links,
    }


# --- highlights ----------------------------------------------------------------
class HighlightIn(BaseModel):
    start_verse_id: int
    end_verse_id: int
    label_id: int | None = None   # one of your labels; leave out (and color) to remove
    color: str | None = None      # older app versions: promise | christ | doctrine | question
    # only some words: character positions in the first and last verse (end not included)
    start_offset: int | None = Field(None, ge=0, le=10000)
    end_offset: int | None = Field(None, ge=0, le=10000)


@router.put("/highlights")
def set_highlight(body: HighlightIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    _check_range(conn, body.start_verse_id, body.end_verse_id)
    label = resolve_label(conn, user_id, body.label_id, body.color)
    if body.start_offset is not None and body.end_offset is not None:
        set_words(conn, user_id, body.start_verse_id, body.start_offset, body.end_verse_id, body.end_offset, label)
    else:
        set_verse_range(conn, user_id, body.start_verse_id, body.end_verse_id, label)
    return {"label_id": label}


@router.delete("/highlights/words")
def clear_words(start: int, end: int | None = None, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    """Remove the word highlights in these verses (whole-verse highlights stay)."""
    end = start if end is None else end
    _check_range(conn, start, end)
    with conn:
        n = conn.execute("DELETE FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ?"
                         " AND start_offset IS NOT NULL", (user_id, end, start)).rowcount
    return {"removed": n}


# --- notes ---------------------------------------------------------------------
class ShareIn(BaseModel):
    """Who can see a note. Tick any mix; nothing ticked = only you."""
    everyone: bool = False
    household: bool = False
    group_ids: list[int] = Field(default_factory=list, max_length=50)


class NoteIn(BaseModel):
    body_html: str = Field(max_length=MAX_NOTE_HTML)
    start_verse_id: int | None = None
    end_verse_id: int | None = None
    para_id: int | None = None
    share: ShareIn | None = None              # leave out to use your default
    visibility: str | None = None             # older clients: private | household | selected
    group_ids: list[int] = Field(default_factory=list, max_length=50)


class NotePatch(BaseModel):
    body_html: str | None = Field(None, max_length=MAX_NOTE_HTML)
    share: ShareIn | None = None
    visibility: str | None = None
    group_ids: list[int] | None = Field(None, max_length=50)


def check_share(conn, user_id, share: ShareIn) -> tuple[bool, bool, list[int]]:
    """(everyone, household, group ids), checked. "Everyone" already covers the rest."""
    ids = sorted(set(share.group_ids))
    if ids and not set(ids) <= my_group_ids(conn, user_id):
        raise HTTPException(422, "You can only share with groups you're in")
    if share.everyone:
        return True, False, []
    return False, share.household, ids


def _resolve_share(conn, user_id, share: ShareIn | None, visibility: str | None, group_ids) -> tuple[bool, bool, list[int]]:
    if share is not None:
        return check_share(conn, user_id, share)
    if visibility is not None:   # the old one-choice format
        if visibility not in VISIBILITIES:
            raise HTTPException(422, "visibility must be private, household or selected")
        if visibility == "selected" and not group_ids:
            raise HTTPException(422, "Pick at least one group to share with")
        return check_share(conn, user_id, ShareIn(household=visibility == "household",
                                                  group_ids=group_ids if visibility == "selected" else []))
    return check_share(conn, user_id, ShareIn(**default_share(conn, user_id)))


def _apply_share(conn, note_id, everyone: bool, household: bool, ids: list[int]):
    conn.execute("UPDATE notes SET share_everyone = ?, share_household = ?, visibility = ? WHERE id = ?",
                 (int(everyone), int(household), legacy_visibility(everyone, household, bool(ids)), note_id))
    conn.execute("DELETE FROM note_shares WHERE note_id = ?", (note_id,))
    conn.executemany("INSERT INTO note_shares VALUES (?, ?)", [(note_id, g) for g in ids])


@router.get("/notes")
def list_notes(q: str | None = None, tag: str | None = None, author: str | None = None,
               limit: int = Query(50, le=200), conn=Depends(get_conn), refs=Depends(get_refs),
               user_id=Depends(get_user_id)):
    """Notes you can see. author=me for just yours, author=others for everyone else's."""
    sql, args = "SELECT n.* FROM notes n", []
    vis, vargs = note_visible("n", user_id)
    where, wargs = [vis], list(vargs)
    if author == "me":
        where.append("n.owner_id = ?")
        wargs.append(user_id)
    elif author == "others":
        where.append("n.owner_id != ?")
        wargs.append(user_id)
    if tag:
        sql += " JOIN note_tags nt ON nt.note_id = n.id JOIN tags t ON t.id = nt.tag_id"
        where.append("t.name = ?")
        wargs.append(tag.lstrip("#"))
    match = fts_query(q or "")
    if match:
        where.append("n.id IN (SELECT rowid FROM notes_fts WHERE notes_fts MATCH ?)")
        wargs.append(match)
    sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY n.updated_at DESC, n.id DESC LIMIT ?"
    return [note_dict(conn, refs, n, me=user_id) for n in conn.execute(sql, args + wargs + [limit])]


@router.post("/notes", status_code=201)
def create_note(body: NoteIn, conn=Depends(get_conn), refs=Depends(get_refs),
                user_id=Depends(get_user_id)):
    start, end = _check_range(conn, body.start_verse_id, body.end_verse_id, required=False)
    if body.para_id is not None and not conn.execute(
            "SELECT 1 FROM doc_paras WHERE id = ?", (body.para_id,)).fetchone():
        raise HTTPException(422, "Unknown paragraph")
    everyone, household, groups = _resolve_share(conn, user_id, body.share, body.visibility, body.group_ids)
    html = notes_html.sanitize(body.body_html)
    parsed = notes_html.read(html)
    if not parsed["text"]:
        raise HTTPException(422, "Note is empty")
    with conn:
        cur = conn.execute(
            "INSERT INTO notes (owner_id, start_verse_id, end_verse_id, para_id, body_html, body_text)"
            " VALUES (?, ?, ?, ?, ?, ?)", (user_id, start, end, body.para_id, html, parsed["text"]))
        _save_note_parts(conn, cur.lastrowid, parsed)
        _apply_share(conn, cur.lastrowid, everyone, household, groups)
        conn.execute("INSERT INTO activity (actor_id, verb, object_id) VALUES (?, 'note', ?)", (user_id, cur.lastrowid))
    return note_dict(conn, refs, conn.execute("SELECT * FROM notes WHERE id = ?", (cur.lastrowid,)).fetchone(), me=user_id)


def _own_note(conn, note_id, user_id):
    row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    if row is None or row["owner_id"] != user_id:
        raise HTTPException(404, "Note not found")
    return row


@router.patch("/notes/{note_id}")
def update_note(note_id: int, body: NotePatch, conn=Depends(get_conn), refs=Depends(get_refs),
                user_id=Depends(get_user_id)):
    row = _own_note(conn, note_id, user_id)
    with conn:
        if body.body_html is not None:
            html = notes_html.sanitize(body.body_html)
            parsed = notes_html.read(html)
            if not parsed["text"]:
                raise HTTPException(422, "Note is empty")
            conn.execute("UPDATE notes SET body_html = ?, body_text = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                         (html, parsed["text"], note_id))
            _save_note_parts(conn, note_id, parsed)
        if body.share is not None or body.visibility is not None:
            current = [r[0] for r in conn.execute("SELECT group_id FROM note_shares WHERE note_id = ?", (note_id,))]
            _apply_share(conn, note_id, *_resolve_share(conn, user_id, body.share, body.visibility,
                                                        body.group_ids if body.group_ids is not None else current))
    return note_dict(conn, refs, conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone(), me=user_id)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    _own_note(conn, note_id, user_id)
    with conn:
        conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))


@router.get("/tags")
def list_tags(q: str = "", conn=Depends(get_conn), user_id=Depends(get_user_id)):
    vis, vargs = note_visible("n", user_id)
    return [{"name": r[0], "count": r[1]} for r in conn.execute(
        "SELECT t.name, COUNT(n.id) FROM tags t JOIN note_tags nt ON nt.tag_id = t.id JOIN notes n ON n.id = nt.note_id"
        f" WHERE t.name LIKE ? AND {vis} GROUP BY t.id ORDER BY COUNT(n.id) DESC, t.name LIMIT 20",
        (q.lstrip("#") + "%", *vargs))]


# --- links -----------------------------------------------------------------------
LINK_LABELS = ("related", "same principle", "expands on", "contrast", "fulfillment", "example")


class LinkIn(BaseModel):
    from_start_verse_id: int
    from_end_verse_id: int
    to: str | None = None                 # a typed reference, e.g. "Hebrews 11:1"
    to_start_verse_id: int | None = None  # ...or explicit ids
    to_end_verse_id: int | None = None
    label: str = "related"


@router.get("/links/labels")
def link_labels():
    return LINK_LABELS


@router.post("/links", status_code=201)
def create_link(body: LinkIn, conn=Depends(get_conn), refs=Depends(get_refs),
                user_id=Depends(get_user_id)):
    a = _check_range(conn, body.from_start_verse_id, body.from_end_verse_id)
    if body.to:
        ref = refs.parse(body.to)
        if not ref:
            raise HTTPException(422, "Couldn't read that reference")
        b = (ref.start_verse_id, ref.end_verse_id)
    else:
        b = _check_range(conn, body.to_start_verse_id, body.to_end_verse_id)
    if a == b:
        raise HTTPException(422, "A verse can't link to itself")
    label = body.label.strip().lower()[:40] or "related"
    with conn:
        cur = conn.execute(
            "INSERT INTO links (owner_id, a_start_verse_id, a_end_verse_id, b_start_verse_id, b_end_verse_id, label)"
            " VALUES (?, ?, ?, ?, ?, ?)", (user_id, *a, *b, label))
        conn.execute("INSERT INTO activity (actor_id, verb, object_id) VALUES (?, 'link', ?)", (user_id, cur.lastrowid))
    return {"id": cur.lastrowid, "label": label, "other": refs.describe(*b), "mine": True}


@router.delete("/links/{link_id}", status_code=204)
def delete_link(link_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    row = conn.execute("SELECT owner_id FROM links WHERE id = ?", (link_id,)).fetchone()
    if row is None or row[0] != user_id:
        raise HTTPException(404, "Link not found")
    with conn:
        conn.execute("DELETE FROM links WHERE id = ?", (link_id,))
