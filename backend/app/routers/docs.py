"""Talks, speeches and lessons: browse, read, mark up, link, import."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.deps import get_conn, get_refs, get_user_id, require_admin
from app.routers.highlights import resolve_label
from app.visibility import household_owned, note_visible, person
from app.importers import jobs

router = APIRouter(prefix="/api", tags=["docs"])

KIND_TITLES = {"conference": "General Conference", "cfm": "Come Follow Me", "help": "Study helps",
               "hymns": "Hymns", "book": "Books & manuals", "byu": "BYU Speeches"}


def doc_summary(row) -> dict:
    return {"id": row["id"], "title": row["title"], "author": row["author"],
            "author_role": row["author_role"], "date_label": row["date_label"],
            "kind": row["kind"], "collection": row["collection_title"],
            "reading": row["reading"], "week_start": row["week_start"], "week_end": row["week_end"]}


DOC_SELECT = ("SELECT d.*, c.kind, c.title AS collection_title FROM docs d"
              " JOIN collections c ON c.id = d.collection_id")


def para_ref(conn, para_id: int) -> dict | None:
    """Everything the UI needs to show and open a talk paragraph."""
    row = conn.execute(
        "SELECT p.id, p.position, p.text, d.id AS doc_id, d.title, d.author, c.kind"
        " FROM doc_paras p JOIN docs d ON d.id = p.doc_id JOIN collections c ON c.id = d.collection_id"
        " WHERE p.id = ?", (para_id,)).fetchone()
    if not row:
        return None
    text = row["text"] if len(row["text"]) <= 240 else row["text"][:237].rsplit(" ", 1)[0] + "…"
    who = f" — {row['author']}" if row["author"] else ""
    return {"para_id": row["id"], "doc_id": row["doc_id"], "position": row["position"],
            "kind": row["kind"], "doc_title": row["title"], "author": row["author"],
            "label": f"{row['title']}{who} ¶{row['position']}", "text": text}


def para_extras(conn, refs, para_ids: list[int]) -> dict[int, dict]:
    """Links and footnotes for these paragraphs: {para_id: {links, notes}}.
    A link to another page says which of our docs it is, if it's imported."""
    out: dict[int, dict] = {}
    if not para_ids:
        return out
    lo, hi = min(para_ids), max(para_ids)
    notes: dict[int, dict] = {}
    for n in conn.execute("SELECT id, para_id, marker, text FROM doc_notes WHERE para_id BETWEEN ? AND ?"
                          " ORDER BY para_id, position", (lo, hi)):
        notes[n["id"]] = {"marker": n["marker"], "text": n["text"], "links": []}
        out.setdefault(n["para_id"], {"links": [], "notes": []})["notes"].append(notes[n["id"]])
    targets: dict[str, int] = {}
    rows = conn.execute("SELECT * FROM doc_links WHERE para_id BETWEEN ? AND ? ORDER BY para_id, position",
                        (lo, hi)).fetchall()
    uris = {r["uri"] for r in rows if r["kind"] in ("doc", "help") and r["uri"]}
    if uris:
        q = ",".join("?" * len(uris))
        targets = {r[0]: r[1] for r in conn.execute(f"SELECT source_uri, id FROM docs WHERE source_uri IN ({q})", list(uris))}
    for r in rows:
        link = {"text": r["text"], "kind": r["kind"], "uri": r["uri"],
                "start_verse_id": r["start_verse_id"], "end_verse_id": r["end_verse_id"],
                "doc_id": targets.get(r["uri"])}
        if r["kind"] == "scripture":
            link["label"] = refs.label(r["start_verse_id"], r["end_verse_id"])
        if r["note_id"] and r["note_id"] in notes:
            notes[r["note_id"]]["links"].append(link)
        else:
            out.setdefault(r["para_id"], {"links": [], "notes": []})["links"].append(link)
    return out


# --- browse ---------------------------------------------------------------------
@router.get("/library")
def library(conn=Depends(get_conn)):
    groups = {k: {"kind": k, "title": t, "collections": []} for k, t in KIND_TITLES.items()}
    for c in conn.execute(
            "SELECT c.id, c.kind, c.slug, c.title, COUNT(d.id) AS docs FROM collections c"
            " LEFT JOIN docs d ON d.collection_id = c.id GROUP BY c.id ORDER BY c.sort_key DESC"):
        groups[c["kind"]]["collections"].append(dict(c))
    return list(groups.values())


@router.get("/library/find")
def library_find(q: str = Query(..., min_length=1, max_length=100), limit: int = Query(40, ge=1, le=100),
                 conn=Depends(get_conn)):
    """Pages whose title or speaker matches: "faith", "bednar", "97", "lead kindly".
    Hymn numbers match exactly; conference first, then lessons, study helps, hymns, books."""
    words = [w for w in q.lower().split() if w]
    where, args = [], []
    for w in words:
        where.append("(lower(d.title) LIKE ? OR lower(coalesce(d.author, '')) LIKE ? OR lower(coalesce(d.date_label, '')) = ?)")
        args += [f"%{w}%", f"%{w}%", f"no. {w}"]
    rank = ("CASE c.kind WHEN 'cfm' THEN 0 WHEN 'conference' THEN 1 WHEN 'help' THEN 2 WHEN 'hymns' THEN 3"
            " WHEN 'book' THEN 4 ELSE 5 END")
    rows = conn.execute(f"{DOC_SELECT} WHERE {' AND '.join(where)}"
                        f" ORDER BY lower(d.title) = ? DESC, {rank}, d.published DESC, d.title LIMIT ?",
                        (*args, q.lower().strip(), limit)).fetchall()
    return [doc_summary(r) for r in rows]


@router.get("/library/status")
def library_status(conn=Depends(get_conn)):
    """How many pages were imported before links and footnotes were kept."""
    return {"missing_extras": conn.execute(
        "SELECT COUNT(*) FROM docs WHERE extras = 0 AND source_uri LIKE '/%'").fetchone()[0],
        "missing_summaries": conn.execute("SELECT COUNT(*) FROM chapters WHERE summary IS NULL").fetchone()[0]}


@router.get("/collections/{collection_id}")
def collection(collection_id: int, conn=Depends(get_conn)):
    c = conn.execute("SELECT * FROM collections WHERE id = ?", (collection_id,)).fetchone()
    if not c:
        raise HTTPException(404, "Collection not found")
    order = {"byu": "d.published DESC, d.title", "help": "d.title COLLATE NOCASE"}.get(c["kind"], "d.position")
    docs = [doc_summary(r) for r in conn.execute(
        f"{DOC_SELECT} WHERE d.collection_id = ? ORDER BY {order}", (collection_id,))]
    return {"id": c["id"], "kind": c["kind"], "title": c["title"], "docs": docs}


@router.get("/docs/{doc_id}")
def read_doc(doc_id: int, conn=Depends(get_conn), refs=Depends(get_refs), user_id=Depends(get_user_id)):
    d = conn.execute(f"{DOC_SELECT} WHERE d.id = ?", (doc_id,)).fetchone()
    if not d:
        raise HTTPException(404, "Not found")
    paras = [dict(p) for p in conn.execute(
        "SELECT id, position, kind, text FROM doc_paras WHERE doc_id = ? ORDER BY position", (doc_id,))]
    ids = [p["id"] for p in paras]
    ann: dict[int, dict] = {}
    if ids:
        lo, hi = min(ids), max(ids)
        for pid, color in conn.execute(
                "SELECT para_id, label_id FROM para_highlights WHERE owner_id = ? AND para_id BETWEEN ? AND ?",
                (user_id, lo, hi)):
            ann.setdefault(pid, {"highlight": None, "notes": 0, "links": 0})["highlight"] = color
        vis, vargs = note_visible("n", user_id)
        hh, hargs = household_owned("l", user_id)
        for pid, n in conn.execute(
                f"SELECT para_id, COUNT(*) FROM notes n WHERE para_id BETWEEN ? AND ? AND {vis} GROUP BY para_id",
                (lo, hi, *vargs)):
            ann.setdefault(pid, {"highlight": None, "notes": 0, "links": 0})["notes"] = n
        for pid, n in conn.execute(
                f"SELECT para_id, COUNT(*) FROM para_links l WHERE para_id BETWEEN ? AND ? AND {hh} GROUP BY para_id",
                (lo, hi, *hargs)):
            ann.setdefault(pid, {"highlight": None, "notes": 0, "links": 0})["links"] = n
    extra = para_extras(conn, refs, ids)
    for p in paras:
        p.update(ann.get(p["id"], {"highlight": None, "notes": 0, "links": 0}))
        own = extra.get(p["id"], {"links": [], "notes": []})
        p["refs"] = own["links"]          # links in the page itself
        p["footnotes"] = own["notes"]     # its footnotes (each with its own links)
    readings = [refs.describe(a, b) for a, b in conn.execute(
        "SELECT start_verse_id, end_verse_id FROM doc_readings WHERE doc_id = ? ORDER BY start_verse_id", (doc_id,))]
    sib = conn.execute(
        "SELECT (SELECT id FROM docs WHERE collection_id = ? AND position < ? AND ? > 0 ORDER BY position DESC LIMIT 1),"
        "       (SELECT id FROM docs WHERE collection_id = ? AND position > ? AND ? > 0 ORDER BY position LIMIT 1)",
        (d["collection_id"], d["position"], d["position"], d["collection_id"], d["position"], d["position"])).fetchone()
    return {**doc_summary(d), "collection_id": d["collection_id"], "source_url": d["source_url"],
            "paras": paras, "readings": readings, "prev_id": sib[0], "next_id": sib[1]}


@router.get("/paras/{para_id}")
def para_details(para_id: int, conn=Depends(get_conn), refs=Depends(get_refs), user_id=Depends(get_user_id)):
    from app.routers.markup import note_dict
    ref = para_ref(conn, para_id)
    if not ref:
        raise HTTPException(404, "Not found")
    hl = conn.execute("SELECT label_id FROM para_highlights WHERE owner_id = ? AND para_id = ?",
                      (user_id, para_id)).fetchone()
    vis, vargs = note_visible("n", user_id)
    hh, hargs = household_owned("l", user_id)
    notes = [note_dict(conn, refs, n, me=user_id) for n in conn.execute(
        f"SELECT * FROM notes n WHERE para_id = ? AND {vis} ORDER BY created_at DESC", (para_id, *vargs))]
    links = [{"id": l["id"], "label": l["label"], "kind": "verse", "mine": l["owner_id"] == user_id,
              "author": person(conn, l["owner_id"]),
              "other": refs.describe(l["start_verse_id"], l["end_verse_id"])}
             for l in conn.execute(f"SELECT * FROM para_links l WHERE para_id = ? AND {hh} ORDER BY created_at DESC",
                                   (para_id, *hargs))]
    return {"ref": ref, "highlight": hl[0] if hl else None, "notes": notes, "links": links}


# --- markup on paragraphs ---------------------------------------------------------------
class ParaHighlightIn(BaseModel):
    para_id: int
    label_id: int | None = None
    color: str | None = None      # older app versions


@router.put("/para-highlights")
def set_para_highlight(body: ParaHighlightIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    if not conn.execute("SELECT 1 FROM doc_paras WHERE id = ?", (body.para_id,)).fetchone():
        raise HTTPException(422, "Unknown paragraph")
    label = resolve_label(conn, user_id, body.label_id, body.color)
    with conn:
        conn.execute("DELETE FROM para_highlights WHERE owner_id = ? AND para_id = ?", (user_id, body.para_id))
        if label:
            conn.execute("INSERT INTO para_highlights (owner_id, para_id, label_id) VALUES (?, ?, ?)",
                         (user_id, body.para_id, label))
    return {"label_id": label}


class ParaLinkIn(BaseModel):
    para_id: int
    to: str | None = None
    start_verse_id: int | None = None
    end_verse_id: int | None = None
    label: str = Field("related", max_length=40)


@router.post("/para-links", status_code=201)
def create_para_link(body: ParaLinkIn, conn=Depends(get_conn), refs=Depends(get_refs),
                     user_id=Depends(get_user_id)):
    if not conn.execute("SELECT 1 FROM doc_paras WHERE id = ?", (body.para_id,)).fetchone():
        raise HTTPException(422, "Unknown paragraph")
    if body.to:
        r = refs.parse(body.to)
        if not r:
            raise HTTPException(422, "Couldn't read that reference")
        a, b = r.start_verse_id, r.end_verse_id
    else:
        a, b = body.start_verse_id, body.end_verse_id
        if a is None or b is None or b < a or conn.execute(
                "SELECT COUNT(*) FROM verses WHERE id IN (?, ?)", (a, b)).fetchone()[0] != (1 if a == b else 2):
            raise HTTPException(422, "Invalid verse range")
    label = body.label.strip().lower() or "related"
    with conn:
        cur = conn.execute(
            "INSERT INTO para_links (owner_id, para_id, start_verse_id, end_verse_id, label) VALUES (?, ?, ?, ?, ?)",
            (user_id, body.para_id, a, b, label))
        conn.execute("INSERT INTO activity (actor_id, verb, object_id) VALUES (?, 'para_link', ?)", (user_id, cur.lastrowid))
    return {"id": cur.lastrowid, "label": label, "verse": refs.describe(a, b), "para": para_ref(conn, body.para_id)}


@router.delete("/para-links/{link_id}", status_code=204)
def delete_para_link(link_id: int, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    row = conn.execute("SELECT owner_id FROM para_links WHERE id = ?", (link_id,)).fetchone()
    if not row or row[0] != user_id:
        raise HTTPException(404, "Link not found")
    with conn:
        conn.execute("DELETE FROM para_links WHERE id = ?", (link_id,))


# --- Come Follow Me: this week ---------------------------------------------------
@router.get("/cfm/week")
def cfm_week(on: str | None = None, conn=Depends(get_conn), refs=Depends(get_refs)):
    day = on or date.today().isoformat()
    row = conn.execute(f"{DOC_SELECT} WHERE c.kind = 'cfm' AND d.week_start <= ? AND d.week_end >= ?"
                       " ORDER BY d.week_start DESC LIMIT 1", (day, day)).fetchone()
    if not row:
        return None
    readings = [refs.describe(a, b) for a, b in conn.execute(
        "SELECT start_verse_id, end_verse_id FROM doc_readings WHERE doc_id = ? ORDER BY start_verse_id", (row["id"],))]
    return {**doc_summary(row), "readings": readings}


# --- importing ---------------------------------------------------------------------------
class ImportIn(BaseModel):
    kind: str = Field(pattern="^(conference|cfm|byu|extras|book|summaries)$")
    url: str | None = Field(None, max_length=400)
    year: int | None = Field(None, ge=1971, le=2100)
    month: int | None = Field(None, ge=1, le=12)
    urls: list[str] = Field(default_factory=list, max_length=200)


@router.post("/import", status_code=202)
def start_import(body: ImportIn, _admin=Depends(require_admin)):
    if body.kind in jobs.running_kinds():
        raise HTTPException(409, "That kind of import is already running")
    # one at a time per site keeps it polite; the waiting is in fetch.py
    if body.kind == "conference":
        if not body.year or body.month not in (4, 10):
            raise HTTPException(422, "Pick a year and April or October")
        params = {"year": body.year, "month": body.month}
    elif body.kind == "cfm":
        if not body.year or body.year < 2022:
            raise HTTPException(422, "Pick a year from 2022 on")
        params = {"year": body.year}
    elif body.kind in ("extras", "summaries"):
        params = {}
    elif body.kind == "book":
        from app.importers.sources import uri_from
        uri = uri_from(body.url or "")
        if not uri:
            raise HTTPException(422, "Paste a Gospel Library link, like https://www.churchofjesuschrist.org/study/manual/preach-my-gospel-2023")
        if any(j["kind"] == "book" and j["state"] == "running" for j in jobs.all_jobs()):
            raise HTTPException(409, "A book is already importing; wait for it to finish")
        params = {"uri": uri}
    else:
        if not body.urls:
            raise HTTPException(422, "Paste at least one speech link")
        params = {"urls": body.urls}
    return jobs.start(body.kind, params)


@router.get("/import/jobs")
def import_jobs():
    return jobs.all_jobs()


@router.delete("/docs/{doc_id}", status_code=204)
def delete_doc(doc_id: int, conn=Depends(get_conn), _admin=Depends(require_admin)):
    with conn:
        conn.execute("DELETE FROM docs WHERE id = ?", (doc_id,))
        conn.execute("DELETE FROM collections WHERE id NOT IN (SELECT collection_id FROM docs)")
