"""Personal highlight labels, and putting highlights on verses and paragraphs.

Each person has up to 9 labels (name + color), in their own order; the first
nine get number keys 1-9. A highlight points at one of your labels.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.deps import get_conn, get_refs, get_user_id

router = APIRouter(prefix="/api", tags=["highlights"])

MAX_LABELS = 9
# Colors chosen to stay readable as a tint on the dark reading background.
PALETTE = ("amber", "teal", "blue", "purple", "red", "green", "pink", "sky", "lime", "orange", "slate", "brown")
DEFAULTS = [("Promise", "amber", "promise"), ("Christ", "teal", "christ"), ("Doctrine", "blue", "doctrine"),
            ("Question", "purple", "question"), ("Commandment", "red", None), ("Prophecy", "green", None),
            ("Covenant", "sky", None), ("Favorite", "pink", None)]


def ensure_labels(conn, user_id: int):
    """New people get the default set the first time it's needed."""
    if conn.execute("SELECT 1 FROM highlight_labels WHERE owner_id = ? LIMIT 1", (user_id,)).fetchone():
        return
    with conn:
        conn.executemany("INSERT INTO highlight_labels (owner_id, position, name, color, legacy) VALUES (?, ?, ?, ?, ?)",
                         [(user_id, i, n, c, lg) for i, (n, c, lg) in enumerate(DEFAULTS)])


def labels(conn, user_id: int) -> list[dict]:
    ensure_labels(conn, user_id)
    counts = {r[0]: r[1] for r in conn.execute(
        "SELECT label_id, COUNT(*) FROM (SELECT label_id FROM highlights WHERE owner_id = ?"
        " UNION ALL SELECT label_id FROM para_highlights WHERE owner_id = ?) GROUP BY label_id", (user_id, user_id))}
    rows = conn.execute("SELECT * FROM highlight_labels WHERE owner_id = ? ORDER BY position, id", (user_id,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "color": r["color"], "key": str(i + 1) if i < 9 else None,
             "count": counts.get(r["id"], 0)} for i, r in enumerate(rows)]


def own_label(conn, user_id: int, label_id: int):
    row = conn.execute("SELECT * FROM highlight_labels WHERE id = ? AND owner_id = ?", (label_id, user_id)).fetchone()
    if not row:
        raise HTTPException(422, "That highlight label isn't yours")
    return row


def resolve_label(conn, user_id: int, label_id: int | None, color: str | None) -> int | None:
    """The label to use. `color` is the old format ('promise', ...) from older app versions."""
    if label_id is not None:
        return own_label(conn, user_id, label_id)["id"]
    if color:
        ensure_labels(conn, user_id)
        row = conn.execute("SELECT id FROM highlight_labels WHERE owner_id = ? AND legacy = ?", (user_id, color)).fetchone()
        if not row:
            raise HTTPException(422, "Unknown highlight color")
        return row[0]
    return None


WHOLE = "start_offset IS NULL"


def set_verse_range(conn, user_id: int, start: int, end: int, label_id: int | None):
    """Highlight start..end with a label (or clear it). Overlapping highlights are
    trimmed, not wiped: highlighting verse 5 inside a 3-7 highlight leaves 3-4 and 6-7.
    Word highlights inside those verses give way to the whole-verse one (or the clear)."""
    with conn:
        for h in conn.execute(f"SELECT * FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ?"
                              f" AND {WHOLE}", (user_id, end, start)).fetchall():
            conn.execute("DELETE FROM highlights WHERE id = ?", (h["id"],))
            if h["start_verse_id"] < start:
                conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id) VALUES (?, ?, ?, ?)",
                             (user_id, h["start_verse_id"], start - 1, h["label_id"]))
            if h["end_verse_id"] > end:
                conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id) VALUES (?, ?, ?, ?)",
                             (user_id, end + 1, h["end_verse_id"], h["label_id"]))
        conn.execute(f"DELETE FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ? AND NOT ({WHOLE})",
                     (user_id, end, start))
        if label_id:
            conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id) VALUES (?, ?, ?, ?)",
                         (user_id, start, end, label_id))


def set_words(conn, user_id: int, start: int, start_off: int, end: int, end_off: int, label_id: int | None):
    """Highlight some words: from character start_off of verse `start` to
    character end_off of verse `end`. Word highlights it overlaps are replaced.
    Selecting whole verses exactly makes an ordinary whole-verse highlight."""
    texts = {r[0]: r[1] for r in conn.execute("SELECT id, text FROM verses WHERE id IN (?, ?)", (start, end))}
    if start not in texts or end not in texts:
        raise HTTPException(404, "No such verse")
    # selections often end at the very start of the next verse: pull back to the end of the one before
    if end_off == 0 and end > start:
        end -= 1
        end_off = len(conn.execute("SELECT text FROM verses WHERE id = ?", (end,)).fetchone()[0])
        texts[end] = conn.execute("SELECT text FROM verses WHERE id = ?", (end,)).fetchone()[0]
    if not (0 <= start_off <= len(texts[start]) and 0 <= end_off <= len(texts[end])):
        raise HTTPException(422, "Those words aren't in the verse")
    if (start, start_off) >= (end, end_off):
        raise HTTPException(422, "Select at least one word")
    # a drag that starts or stops mid-word takes the whole word
    word = lambda ch: ch.isalnum() or ch in "’'-"
    st, et = texts[start], texts[end]
    while 0 < start_off < len(st) and word(st[start_off - 1]) and word(st[start_off]):
        start_off -= 1
    while 0 < end_off < len(et) and word(et[end_off - 1]) and word(et[end_off]):
        end_off += 1
    if (start, start_off) >= (end, end_off):
        raise HTTPException(422, "Select at least one word")
    if start_off == 0 and end_off >= len(texts[end]):
        return set_verse_range(conn, user_id, start, end, label_id)
    with conn:
        for h in conn.execute(f"SELECT * FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ?"
                              f" AND NOT ({WHOLE})", (user_id, end, start)).fetchall():
            # overlap, comparing (verse, character) positions
            if (h["start_verse_id"], h["start_offset"]) < (end, end_off) and (start, start_off) < (h["end_verse_id"], h["end_offset"]):
                conn.execute("DELETE FROM highlights WHERE id = ?", (h["id"],))
        if label_id:
            conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id, start_offset, end_offset)"
                         " VALUES (?, ?, ?, ?, ?, ?)", (user_id, start, end, label_id, start_off, end_off))


def word_marks(conn, user_id: int, first: int, last: int) -> dict[int, list[dict]]:
    """Word highlights touching verses first..last, cut per verse:
    {verse_id: [{id, label_id, from, to}]} with character positions in that verse."""
    out: dict[int, list[dict]] = {}
    rows = conn.execute(f"SELECT * FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ?"
                        f" AND NOT ({WHOLE}) ORDER BY id", (user_id, last, first)).fetchall()
    if not rows:
        return out
    lengths = {r[0]: r[1] for r in conn.execute("SELECT id, length(text) FROM verses WHERE id BETWEEN ? AND ?",
                                                (min(first, *[h["start_verse_id"] for h in rows]),
                                                 max(last, *[h["end_verse_id"] for h in rows])))}
    for h in rows:
        for vid in range(max(h["start_verse_id"], first), min(h["end_verse_id"], last) + 1):
            frm = h["start_offset"] if vid == h["start_verse_id"] else 0
            to = h["end_offset"] if vid == h["end_verse_id"] else lengths.get(vid, 0)
            if to > frm:
                out.setdefault(vid, []).append({"id": h["id"], "label_id": h["label_id"], "from": frm, "to": to})
    return out


def excerpt(conn, h) -> str | None:
    """The highlighted words of a word highlight (None for whole verses)."""
    if h["start_offset"] is None:
        return None
    rows = conn.execute("SELECT id, text FROM verses WHERE id BETWEEN ? AND ? ORDER BY id",
                        (h["start_verse_id"], h["end_verse_id"])).fetchall()
    parts = []
    for r in rows:
        t = r["text"]
        a = h["start_offset"] if r["id"] == h["start_verse_id"] else 0
        b = h["end_offset"] if r["id"] == h["end_verse_id"] else len(t)
        parts.append(t[a:b])
    return " ".join(p.strip() for p in parts)


# --- managing your labels ------------------------------------------------------------
class LabelIn(BaseModel):
    name: str = Field(min_length=1, max_length=24)
    color: str


class LabelPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=24)
    color: str | None = None


class OrderIn(BaseModel):
    ids: list[int] = Field(max_length=MAX_LABELS)


def _check_color(color):
    if color not in PALETTE:
        raise HTTPException(422, f"color must be one of {', '.join(PALETTE)}")


@router.get("/highlight-labels")
def list_labels(conn=Depends(get_conn), user_id=Depends(get_user_id)):
    return {"labels": labels(conn, user_id), "palette": PALETTE, "max": MAX_LABELS}


@router.post("/highlight-labels", status_code=201)
def add_label(body: LabelIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    _check_color(body.color)
    current = labels(conn, user_id)
    if len(current) >= MAX_LABELS:
        raise HTTPException(422, f"You can have up to {MAX_LABELS} labels. Delete or rename one first.")
    with conn:
        conn.execute("INSERT INTO highlight_labels (owner_id, position, name, color) VALUES (?, ?, ?, ?)",
                     (user_id, len(current), body.name.strip(), body.color))
    return list_labels(conn, user_id)


@router.patch("/highlight-labels/{label_id}")
def edit_label(label_id: int, body: LabelPatch, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    own_label(conn, user_id, label_id)
    with conn:
        if body.name is not None:
            conn.execute("UPDATE highlight_labels SET name = ? WHERE id = ?", (body.name.strip(), label_id))
        if body.color is not None:
            _check_color(body.color)
            conn.execute("UPDATE highlight_labels SET color = ? WHERE id = ?", (body.color, label_id))
    return list_labels(conn, user_id)


@router.put("/highlight-labels/order")
def reorder_labels(body: OrderIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    mine = [lab["id"] for lab in labels(conn, user_id)]
    if sorted(body.ids) != sorted(mine):
        raise HTTPException(422, "Send every one of your labels, in the new order")
    with conn:
        conn.executemany("UPDATE highlight_labels SET position = ? WHERE id = ?", [(i, lid) for i, lid in enumerate(body.ids)])
    return list_labels(conn, user_id)


@router.delete("/highlight-labels/{label_id}")
def delete_label(label_id: int, move_to: int | None = None, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    """Delete a label. With ?move_to=<label id>, its highlights move there first;
    without it, they're removed."""
    own_label(conn, user_id, label_id)
    if move_to is not None:
        if move_to == label_id:
            raise HTTPException(422, "Pick a different label to move them to")
        own_label(conn, user_id, move_to)
    with conn:
        if move_to is not None:
            conn.execute("UPDATE highlights SET label_id = ? WHERE label_id = ?", (move_to, label_id))
            conn.execute("UPDATE para_highlights SET label_id = ? WHERE label_id = ?", (move_to, label_id))
        conn.execute("DELETE FROM highlight_labels WHERE id = ?", (label_id,))
        rest = [r[0] for r in conn.execute("SELECT id FROM highlight_labels WHERE owner_id = ? ORDER BY position, id",
                                           (user_id,))]
        conn.executemany("UPDATE highlight_labels SET position = ? WHERE id = ?", [(i, lid) for i, lid in enumerate(rest)])
    return list_labels(conn, user_id)


# --- the Highlights page ------------------------------------------------------------------
@router.get("/highlights")
def list_highlights(label_id: int | None = None, volume: str | None = None, book: str | None = None,
                    source: str = Query("all", pattern="^(all|scripture|talks)$"),
                    sort: str = Query("canon", pattern="^(canon|recent)$"),
                    q: str | None = Query(None, max_length=100), limit: int = Query(100, ge=1, le=500),
                    offset: int = Query(0, ge=0), conn=Depends(get_conn), refs=Depends(get_refs),
                    user_id=Depends(get_user_id)):
    """Everything you've highlighted, filtered by label / volume / book / words, in
    scripture order (talks after) or newest first. Includes counts for the filters."""
    from app.routers.docs import para_ref   # avoid a circular import at load time

    like = f"%{q.strip()}%" if q and q.strip() else None
    v_where, v_args = ["h.owner_id = ?"], [user_id]
    if label_id is not None:
        v_where.append("h.label_id = ?")
        v_args.append(label_id)
    if like:
        v_where.append("EXISTS (SELECT 1 FROM verses x WHERE x.id BETWEEN h.start_verse_id AND h.end_verse_id AND x.text LIKE ?)")
        v_args.append(like)
    base = ("FROM highlights h JOIN verses vs ON vs.id = h.start_verse_id JOIN chapters c ON c.id = vs.chapter_id"
            " JOIN books b ON b.id = c.book_id JOIN volumes v ON v.id = b.volume_id")

    # facets: volumes and books, under the label/word filter (not the volume/book filter itself)
    facet_where = " AND ".join(v_where)
    volumes = [{"slug": r[0], "title": r[1], "count": r[2]} for r in conn.execute(
        f"SELECT v.slug, v.title, COUNT(*) {base} WHERE {facet_where} GROUP BY v.id ORDER BY v.position", v_args)]
    books = [{"volume": r[0], "slug": r[1], "title": r[2], "count": r[3]} for r in conn.execute(
        f"SELECT v.slug, b.slug, b.title, COUNT(*) {base} WHERE {facet_where}"
        + (" AND v.slug = ?" if volume else "") + " GROUP BY b.id ORDER BY b.position",
        [*v_args, *([volume] if volume else [])])]

    if volume:
        v_where.append("v.slug = ?")
        v_args.append(volume)
    if book:
        v_where.append("b.slug = ?")
        v_args.append(book)
    rows = []
    if source in ("all", "scripture"):
        for r in conn.execute(f"SELECT h.*, b.title AS book_title, v.title AS volume_title {base}"
                              f" WHERE {' AND '.join(v_where)}", v_args):
            rows.append(("verse", r))

    p_where, p_args = ["p.owner_id = ?"], [user_id]
    if label_id is not None:
        p_where.append("p.label_id = ?")
        p_args.append(label_id)
    if like:
        p_where.append("dp.text LIKE ?")
        p_args.append(like)
    talks_count = conn.execute(f"SELECT COUNT(*) FROM para_highlights p JOIN doc_paras dp ON dp.id = p.para_id"
                               f" WHERE {' AND '.join(p_where)}", p_args).fetchone()[0]
    if source in ("all", "talks") and not volume and not book:
        for r in conn.execute(f"SELECT p.*, dp.doc_id, dp.position FROM para_highlights p JOIN doc_paras dp ON dp.id = p.para_id"
                              f" WHERE {' AND '.join(p_where)}", p_args):
            rows.append(("para", r))

    if sort == "recent":
        # newest first; ties (same second) broken by creation order
        rows.sort(key=lambda kr: (kr[1]["created_at"], kr[1]["id"] if kr[0] == "verse" else kr[1]["para_id"]), reverse=True)
    else:   # scripture in canon order (verse ids follow the canon), then talks by talk and paragraph
        rows.sort(key=lambda kr: (0, kr[1]["start_verse_id"], 0) if kr[0] == "verse" else (1, kr[1]["doc_id"], kr[1]["position"]))

    page = rows[offset:offset + limit]
    items = []
    for kind, r in page:
        if kind == "verse":
            items.append({"kind": "verse", "key": f"v{r['id']}", "label_id": r["label_id"], "created_at": r["created_at"],
                          "ref": refs.describe(r["start_verse_id"], r["end_verse_id"]), "words": excerpt(conn, r),
                          "start_offset": r["start_offset"], "end_offset": r["end_offset"],
                          "book_title": r["book_title"], "volume_title": r["volume_title"]})
        else:
            items.append({"kind": "para", "key": f"p{r['para_id']}", "label_id": r["label_id"],
                          "created_at": r["created_at"], "para": para_ref(conn, r["para_id"])})
    return {"items": items, "total": len(rows), "next": offset + limit if offset + limit < len(rows) else None,
            "facets": {"volumes": volumes, "books": books, "talks": talks_count}}
