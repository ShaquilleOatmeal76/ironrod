"""Links and footnotes inside imported pages.

A link in a talk or lesson is one of four things:
  scripture  /study/scriptures/bofm/alma/32?id=p21-p23  -> a verse range we have
  help       /study/scriptures/bd/micah                  -> a study helps entry
  doc        /study/general-conference/2020/10/55renlund -> another talk, lesson, hymn, manual page
  web        anything else (opens the original site)
"""

import re
import sqlite3
from urllib.parse import parse_qs, unquote, urlsplit

STANDARD_WORKS = {"ot", "nt", "bofm", "dc-testament", "pgp"}
STUDY_HELPS = {"bd", "gs", "tg", "triple-index", "jst", "bible-chron", "harmony", "history-maps", "bible-maps",
               "bible-photos", "quad"}
CHURCH_HOSTS = {"", "www.churchofjesuschrist.org", "churchofjesuschrist.org"}
_CHAPTER_BOUNDS = ("SELECT MIN(v.id), MAX(v.id), MAX(v.number) FROM verses v JOIN chapters c ON c.id = v.chapter_id"
                   " JOIN books b ON b.id = c.book_id WHERE b.slug = ? AND c.number = ?")


def classify(conn: sqlite3.Connection, href: str) -> dict:
    """{kind, uri, start_verse_id, end_verse_id} for one link."""
    parts = urlsplit(href)
    path = unquote(parts.path).rstrip("/")
    church = parts.netloc.lower() in CHURCH_HOSTS and parts.scheme in ("", "http", "https")
    full = href if parts.netloc else f"https://www.churchofjesuschrist.org{parts.path}"
    if church and path.startswith("/study/"):
        rest = path[len("/study"):]   # "/scriptures/bofm/alma/32", "/general-conference/2020/10/x"
        bits = rest.strip("/").split("/")
        if bits[0] == "scriptures" and len(bits) >= 3 and bits[1] in STANDARD_WORKS:
            verses = _verses(conn, bits[2], bits[3] if len(bits) > 3 else "1", parse_qs(parts.query).get("id", [""])[0])
            if verses:
                return {"kind": "scripture", "uri": rest, "start_verse_id": verses[0], "end_verse_id": verses[1]}
            return {"kind": "web", "uri": full, "start_verse_id": None, "end_verse_id": None}
        if bits[0] == "scriptures" and len(bits) >= 2 and bits[1] in STUDY_HELPS:
            return {"kind": "help", "uri": rest, "start_verse_id": None, "end_verse_id": None}
        if bits[0] not in ("scriptures", "media", "music") and len(bits) >= 2:
            return {"kind": "doc", "uri": rest, "start_verse_id": None, "end_verse_id": None}
    return {"kind": "web", "uri": full if church else href, "start_verse_id": None, "end_verse_id": None}


def _verses(conn, book: str, chapter: str, ids: str):
    """('alma', '32', 'p21-p23,p25') -> (first verse id, last verse id)."""
    if not chapter.isdigit():
        return None
    first, last, count = conn.execute(_CHAPTER_BOUNDS, (book, int(chapter))).fetchone()
    if first is None:
        return None
    nums = [int(n) for n in re.findall(r"p(\d+)", ids or "")]
    nums = [n for n in nums if 1 <= n <= count]
    if not nums:
        return first, last           # the whole chapter
    return first + min(nums) - 1, first + max(nums) - 1


def resync(conn: sqlite3.Connection, doc_id: int, rich: list[dict]):
    """Bring a doc's paragraphs in line with a fresh parse of its page, without
    losing anyone's highlights, notes or links: paragraphs whose text is
    unchanged keep their id (and everything attached to it) and just move;
    new ones (like section scripture lines) are added; old ones nobody marked
    are removed, and marked ones are kept at the end."""
    old = conn.execute("SELECT id, text FROM doc_paras WHERE doc_id = ? ORDER BY position", (doc_id,)).fetchall()
    if [r["text"] for r in old] == [b["text"] for b in rich]:
        return
    free: dict[str, list[int]] = {}
    for r in old:
        free.setdefault(r["text"], []).append(r["id"])
    conn.execute("UPDATE doc_paras SET position = -id WHERE doc_id = ?", (doc_id,))   # out of the way of UNIQUE
    for pos, b in enumerate(rich, 1):
        ids = free.get(b["text"])
        if ids:
            conn.execute("UPDATE doc_paras SET position = ?, kind = ? WHERE id = ?", (pos, b["kind"], ids.pop(0)))
        else:
            conn.execute("INSERT INTO doc_paras (doc_id, position, kind, text) VALUES (?, ?, ?, ?)",
                         (doc_id, pos, b["kind"], b["text"]))
    pos = len(rich)
    for ids in free.values():
        for pid in ids:
            used = conn.execute(
                "SELECT 1 FROM para_highlights WHERE para_id = ? UNION SELECT 1 FROM notes WHERE para_id = ?"
                " UNION SELECT 1 FROM para_links WHERE para_id = ?", (pid, pid, pid)).fetchone()
            if used:
                pos += 1
                conn.execute("UPDATE doc_paras SET position = ? WHERE id = ?", (pos, pid))
            else:
                conn.execute("DELETE FROM doc_paras WHERE id = ?", (pid,))


def save(conn: sqlite3.Connection, doc_id: int, rich: list[dict]) -> int:
    """Store links and footnotes for a doc whose paragraphs are already saved,
    matching paragraphs by position. Returns how many links were kept."""
    paras = [r[0] for r in conn.execute("SELECT id FROM doc_paras WHERE doc_id = ? ORDER BY position", (doc_id,))]
    paras = paras[:len(rich)]   # paragraphs kept at the end by resync() have no page links
    if len(paras) != len(rich):
        conn.execute("UPDATE docs SET extras = 2 WHERE id = ?", (doc_id,))
        return 0
    kept = 0
    conn.execute("DELETE FROM doc_notes WHERE para_id IN (SELECT id FROM doc_paras WHERE doc_id = ?)", (doc_id,))
    conn.execute("DELETE FROM doc_links WHERE para_id IN (SELECT id FROM doc_paras WHERE doc_id = ?)", (doc_id,))
    for para_id, block in zip(paras, rich):
        pos = 0
        for link in block.get("links", []):
            pos += 1
            kept += _link(conn, para_id, None, pos, link)
        for i, note in enumerate(block.get("notes", []), 1):
            note_id = conn.execute("INSERT INTO doc_notes (para_id, position, marker, text) VALUES (?, ?, ?, ?)",
                                   (para_id, i, note["marker"][:8], note["text"])).lastrowid
            for link in note.get("links", []):
                pos += 1
                kept += _link(conn, para_id, note_id, pos, link)
    conn.execute("UPDATE docs SET extras = 1 WHERE id = ?", (doc_id,))
    return kept


def _link(conn, para_id, note_id, pos, link) -> int:
    c = classify(conn, link["href"])
    conn.execute("INSERT INTO doc_links (para_id, note_id, position, text, kind, uri, start_verse_id, end_verse_id)"
                 " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                 (para_id, note_id, pos, link["text"][:200], c["kind"], c["uri"], c["start_verse_id"], c["end_verse_id"]))
    return 1
