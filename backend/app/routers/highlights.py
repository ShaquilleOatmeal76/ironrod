"""Personal highlight labels, and putting highlights on verses and paragraphs.

Each person has up to 9 labels (name + color), in their own order; the first
nine get number keys 1-9. A highlight points at one of your labels.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.deps import get_conn, get_user_id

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


def set_verse_range(conn, user_id: int, start: int, end: int, label_id: int | None):
    """Highlight start..end with a label (or clear it). Overlapping highlights are
    trimmed, not wiped: highlighting verse 5 inside a 3-7 highlight leaves 3-4 and 6-7."""
    with conn:
        for h in conn.execute("SELECT * FROM highlights WHERE owner_id = ? AND start_verse_id <= ? AND end_verse_id >= ?",
                              (user_id, end, start)).fetchall():
            conn.execute("DELETE FROM highlights WHERE id = ?", (h["id"],))
            if h["start_verse_id"] < start:
                conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id) VALUES (?, ?, ?, ?)",
                             (user_id, h["start_verse_id"], start - 1, h["label_id"]))
            if h["end_verse_id"] > end:
                conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id) VALUES (?, ?, ?, ?)",
                             (user_id, end + 1, h["end_verse_id"], h["label_id"]))
        if label_id:
            conn.execute("INSERT INTO highlights (owner_id, start_verse_id, end_verse_id, label_id) VALUES (?, ?, ?, ?)",
                         (user_id, start, end, label_id))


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
