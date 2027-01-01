"""Importers: fetch a source, parse it, save it.

Each importer takes a `report(done, total, message)` callback so the web app
can show progress, and skips anything already imported (re-running is safe).
"""

import calendar
import re
import sqlite3
from typing import Callable

from app.importers import extras, fetch, parse
from app.refs import RefIndex, parse_many

CHURCH = "https://www.churchofjesuschrist.org"
BYU = "https://speeches.byu.edu"

# Come Follow Me rotates through the standard works every four years.
CFM_CYCLE = {0: "old-testament", 1: "new-testament", 2: "book-of-mormon", 3: "doctrine-and-covenants"}

Report = Callable[[int, int, str], None]


def _noop(done, total, msg):
    pass


def _church(uri: str, listing: bool = False) -> dict | None:
    """A Gospel Library page, read from its web page (the content API it used to
    come from was retired in Dec 2026). Same shape as that API: {"content": {…}}.
    listing=True for tables of contents, which may not be an <article>."""
    html = fetch.get(f"{CHURCH}/study{uri}?lang=eng", accept="text/html")
    return parse.church_html(html, uri, listing) if html else None


def _collection(conn, kind, slug, title, sort_key) -> int:
    conn.execute(
        "INSERT INTO collections (kind, slug, title, sort_key) VALUES (?, ?, ?, ?)"
        " ON CONFLICT(slug) DO UPDATE SET title = excluded.title, sort_key = excluded.sort_key",
        (kind, slug, title, sort_key))
    return conn.execute("SELECT id FROM collections WHERE slug = ?", (slug,)).fetchone()[0]


def _exists(conn, source_uri) -> bool:
    return conn.execute("SELECT 1 FROM docs WHERE source_uri = ?", (source_uri,)).fetchone() is not None


def save_doc(conn: sqlite3.Connection, collection_id: int, source_uri: str, source_url: str,
             page: dict, position: int, **extra) -> int:
    cols = {"collection_id": collection_id, "source_uri": source_uri, "source_url": source_url,
            "title": page.get("title") or "Untitled", "author": page.get("author"),
            "author_role": page.get("author_role"), "date_label": page.get("date_label"),
            "published": page.get("published"), "position": position, **extra}
    with conn:
        cur = conn.execute(
            f"INSERT INTO docs ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
            list(cols.values()))
        doc_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO doc_paras (doc_id, position, kind, text) VALUES (?, ?, ?, ?)",
            [(doc_id, i + 1, k, t) for i, (k, t) in enumerate(page["blocks"])])
        if "rich" in page:
            extras.save(conn, doc_id, page["rich"])
        else:
            conn.execute("UPDATE docs SET extras = 1 WHERE id = ?", (doc_id,))
    return doc_id


def church_content(data: dict) -> dict:
    """A content-API reply -> parsed page, with its footnotes."""
    content = data.get("content") or {}
    return parse.church_page(content.get("body") or "", content.get("footnotes"))


# --- General Conference -------------------------------------------------------------
def conference(conn, year: int, month: int, report: Report = _noop) -> int:
    mm = f"{month:02d}"
    toc = _church(f"/general-conference/{year}/{mm}", listing=True)
    if not toc:
        raise fetch.FetchError(f"No {calendar.month_name[month]} {year} conference found")
    uris = parse.conference_talk_uris(toc["content"]["body"], year, mm)
    if not uris:
        raise fetch.FetchError("Couldn't find any talks on the conference page")
    label = f"{calendar.month_name[month]} {year}"
    cid = _collection(conn, "conference", f"conference/{year}/{mm}", f"{label} General Conference", f"{year}-{mm}")
    added = 0
    for i, uri in enumerate(uris):
        report(i, len(uris), uri.rsplit("/", 1)[-1].replace("-", " "))
        if _exists(conn, uri):
            continue
        data = _church(uri)
        if not data:
            continue
        page = church_content(data)
        if not page["blocks"]:
            continue
        page["date_label"] = label
        page["published"] = f"{year}-{mm}-01"
        save_doc(conn, cid, uri, f"{CHURCH}/study{uri}?lang=eng", page, i + 1)
        added += 1
    report(len(uris), len(uris), f"{added} new talks")
    return added


# --- Come Follow Me -----------------------------------------------------------------
def cfm_manual_uri(year: int) -> str:
    return f"/manual/come-follow-me-for-home-and-church-{CFM_CYCLE[(year - 2022) % 4]}-{year}"


def come_follow_me(conn, refs: RefIndex, year: int, report: Report = _noop) -> int:
    manual = cfm_manual_uri(year)
    toc = _church(manual, listing=True)
    if not toc:
        raise fetch.FetchError(f"No Come Follow Me manual found for {year}")
    entries = [e for e in parse.manual_toc(toc["content"]["body"]) if e["uri"].startswith(manual + "/")]
    lessons = []
    for e in entries:
        wk = parse.lesson_week(e, year, first_lesson=not lessons)
        if wk:
            lessons.append((e, wk))
    if not lessons:
        raise fetch.FetchError("Couldn't find the weekly lessons in the manual")
    book = CFM_CYCLE[(year - 2022) % 4].replace("-", " ").title()
    cid = _collection(conn, "cfm", f"cfm/{year}", f"Come Follow Me {year} — {book}", f"{year}")
    added = 0
    for i, (e, (start, end, rest)) in enumerate(lessons):
        report(i, len(lessons), e["title"][:60])
        if _exists(conn, e["uri"]):
            continue
        data = _church(e["uri"])
        if not data:
            continue
        page = church_content(data)
        reading, ranges = _reading(refs, [rest, page["title"], e.get("subtitle"), page.get("kicker"),
                                          *[t for _, t in page["blocks"][:4]]])
        page["title"] = _lesson_title(page.get("title_number"), page["title"], e["title"])
        page["date_label"] = (f"{start:%b} {start.day}–{end.day}" if start.month == end.month
                              else f"{start:%b} {start.day}–{end:%b} {end.day}")
        page["published"] = start.isoformat()
        doc_id = save_doc(conn, cid, e["uri"], f"{CHURCH}/study{e['uri']}?lang=eng", page, i + 1,
                          week_start=start.isoformat(), week_end=end.isoformat(), reading=reading)
        with conn:
            conn.executemany("INSERT OR IGNORE INTO doc_readings VALUES (?, ?, ?)",
                             [(doc_id, a, b) for a, b in ranges])
        added += 1
    report(len(lessons), len(lessons), f"{added} new lessons")
    return added


_WEEK_PREFIX = re.compile(r"^[A-Z][a-z]+ \d{1,2}\s*[\u2013\u2014-]\s*(?:[A-Z][a-z]+ )?\d{1,2}\s*:\s*")


def _reading(refs, candidates):
    """The first short line that reads entirely as scripture references."""
    for c in candidates:
        c = _WEEK_PREFIX.sub("", c or "").strip()
        if c and len(c) < 160:
            ranges = parse_many(refs, c)
            if ranges:
                return c, ranges
    return None, []


_QUOTES = "\"'“”‘’ "


def _lesson_title(title_number: str | None, page_title: str, toc_title: str) -> str:
    """The lesson's theme ("He Delighteth in Mercy") when it has one, else its heading.

    Lesson pages carry 'November 30–December 6: “He Delighteth in Mercy”' in
    .title-number and the reading ("Micah; Nahum; …") in the <h1>.
    """
    if title_number:
        theme = _WEEK_PREFIX.sub("", title_number).strip().strip(_QUOTES)
        if theme and not _DATE_ONLY.match(theme):
            return theme
    return _WEEK_PREFIX.sub("", page_title or toc_title).strip() or toc_title


_DATE_ONLY = re.compile(r"^[A-Z][a-z]+ \d{1,2}\s*[\u2013\u2014-]")


# --- BYU Speeches -------------------------------------------------------------------
_BYU_PATH = re.compile(r"^https://speeches\.byu\.edu/talks/[^/]+/[^/]+/?$")


def byu_speeches(conn, urls: list[str], report: Report = _noop) -> int:
    cid = _collection(conn, "byu", "byu", "BYU Speeches", "0000")
    clean = []
    for u in urls:
        u = u.strip().split("?")[0].split("#")[0]
        if u and not u.endswith("/"):
            u += "/"
        if _BYU_PATH.match(u):
            clean.append(u)
    if not clean:
        raise fetch.FetchError("Paste links like https://speeches.byu.edu/talks/<speaker>/<title>/")
    added = 0
    for i, url in enumerate(clean):
        report(i, len(clean), url.rstrip("/").rsplit("/", 1)[-1].replace("-", " "))
        if _exists(conn, url):
            continue
        html = fetch.get(url, accept="text/html")
        page = parse.byu_speech(html) if html else None
        if not page or not page["blocks"]:
            continue
        save_doc(conn, cid, url, url, page, 0)
        added += 1
    report(len(clean), len(clean), f"{added} new speeches")
    return added


# --- one page, from a pasted link (the reading list) -----------------------------------
def _doc_id(conn, source_uri: str) -> int | None:
    row = conn.execute("SELECT id FROM docs WHERE source_uri = ?", (source_uri,)).fetchone()
    return row[0] if row else None


def single(conn, url: str) -> int:
    """Import one talk, speech or page from its link (or find it if it's already here).
    Returns the doc id. Raises FetchError with a message for the person."""
    url = (url or "").strip()
    if "speeches.byu.edu" in url:
        clean = url.split("?")[0].split("#")[0]
        clean = clean if clean.endswith("/") else clean + "/"
        if not _BYU_PATH.match(clean):
            raise fetch.FetchError("That BYU link isn't a speech. Open the speech and copy its link.")
        if (found := _doc_id(conn, clean)) is None:
            byu_speeches(conn, [clean])
            found = _doc_id(conn, clean)
        if found is None:
            raise fetch.FetchError("Couldn't read that speech (it may have no transcript).")
        return found
    m = re.match(r"^(?:https?://(?:www\.)?churchofjesuschrist\.org)?/study(/[a-z0-9][\w\-/]*)", url)
    if not m:
        raise fetch.FetchError("Paste a Gospel Library link (churchofjesuschrist.org/study/…) or a BYU speech link.")
    uri = m.group(1).rstrip("/")
    if uri.startswith("/scriptures/") and not re.match(r"^/scriptures/(gs|bd|tg)/", uri):
        raise fetch.FetchError("Scripture chapters are already in Iron Rod. Add the chapter from its page.")
    if (found := _doc_id(conn, uri)) is not None:
        return found
    data = _church(uri)
    if not data:
        raise fetch.FetchError("Couldn't find that page in the Gospel Library. Check the link.")
    kind = kind_for(uri)
    body = (data.get("content") or {}).get("body") or ""
    if kind == "help":
        page = parse.study_help_page(body)
    elif kind == "hymns":
        page = parse.hymn_page(body)
    else:
        page = church_content(data)
    if not page["blocks"]:
        raise fetch.FetchError("That page has no text to read (it may be a table of contents).")
    page["title"] = page.get("title") or (data.get("meta") or {}).get("title") or "Untitled"
    conf = re.match(r"^/general-conference/(\d{4})/(\d{2})/", uri)
    if conf:
        year, mm = conf.groups()
        label = f"{calendar.month_name[int(mm)]} {year}"
        cid = _collection(conn, "conference", f"conference/{year}/{mm}", f"{label} General Conference", f"{year}-{mm}")
        page["date_label"], page["published"] = label, f"{year}-{mm}-01"
    elif kind == "hymns":
        # into the hymnbook's own collection if it was imported, without renaming it
        slug = "/".join(uri.strip("/").split("/")[:2])
        row = conn.execute("SELECT id FROM collections WHERE slug = ?", (slug,)).fetchone()
        cid = row[0] if row else _collection(conn, "hymns", slug, "Hymns", "hymns")
        if page.get("number"):
            page["date_label"] = f"No. {page['number']}"
    else:
        cid = _collection(conn, kind, "saved", "Saved from links", "zz saved")
    position = conn.execute("SELECT COALESCE(MAX(position), 0) + 1 FROM docs WHERE collection_id = ?", (cid,)).fetchone()[0]
    return save_doc(conn, cid, uri, f"{CHURCH}/study{uri}?lang=eng", page, position)


# --- links & footnotes for pages imported before they were kept -----------------------
def _fill_reading(conn, doc_id: int, page: dict):
    """Lessons whose reading is whole books ("Micah; Nahum") got no chapters
    before Iron Rod understood those; work them out again."""
    if conn.execute("SELECT 1 FROM doc_readings WHERE doc_id = ?", (doc_id,)).fetchone():
        return
    if not conn.execute("SELECT 1 FROM docs d JOIN collections c ON c.id = d.collection_id"
                        " WHERE d.id = ? AND c.kind = 'cfm'", (doc_id,)).fetchone():
        return
    reading, ranges = _reading(RefIndex(conn), [page["title"], page.get("title_number"),
                                                *[t for _, t in page["blocks"][:4]]])
    if ranges:
        conn.execute("UPDATE docs SET reading = ? WHERE id = ?", (reading, doc_id))
        conn.executemany("INSERT OR IGNORE INTO doc_readings VALUES (?, ?, ?)", [(doc_id, a, b) for a, b in ranges])



def refresh_extras(conn, report: Report = _noop) -> int:
    """Fetch Church pages imported before links and footnotes were kept, and add them.
    Paragraph text, highlights and notes are left exactly as they are."""
    todo = conn.execute("SELECT id, source_uri FROM docs WHERE extras = 0 AND source_uri LIKE '/%'"
                        " ORDER BY id").fetchall()
    done = 0
    for i, (doc_id, uri) in enumerate(todo):
        report(i, len(todo), uri.rsplit("/", 1)[-1].replace("-", " "))
        data = _church(uri)
        if not data:
            continue
        page = church_content(data)
        if not page["rich"]:
            continue
        with conn:
            extras.resync(conn, doc_id, page["rich"])
            extras.save(conn, doc_id, page["rich"])
            _fill_reading(conn, doc_id, page)
        done += 1
    with conn:   # BYU speeches and anything else without links
        conn.execute("UPDATE docs SET extras = 1 WHERE extras = 0 AND source_uri NOT LIKE '/%'")
    report(len(todo), len(todo), f"{done} pages updated")
    return done


# --- books, study helps, hymns -------------------------------------------------------------
BOOK_KINDS = ("help", "hymns", "book")


def kind_for(uri: str) -> str:
    if re.match(r"^/scriptures/(gs|bd|tg)(/|$)", uri):
        return "help"
    if uri.startswith("/manual/hymns"):
        return "hymns"
    return "book"


def uri_from(text: str) -> str | None:
    """A Gospel Library link (or a bare /manual/... path) -> its content uri.
    "https://www.churchofjesuschrist.org/study/manual/preach-my-gospel-2023/03-chapter-1?lang=eng"
    -> "/manual/preach-my-gospel-2023" (the whole book, not one chapter)."""
    text = (text or "").strip()
    m = re.match(r"^(?:https?://(?:www\.)?churchofjesuschrist\.org)?(?:/study)?(/[a-z0-9][\w\-/]*)", text)
    if not m:
        return None
    path = m.group(1).rstrip("/")
    parts = path.strip("/").split("/")
    if parts[0] == "scriptures" and len(parts) >= 2 and parts[1] in ("gs", "bd", "tg"):
        return f"/scriptures/{parts[1]}"
    if parts[0] in ("scriptures", "general-conference"):
        return None   # scriptures are built in; conference has its own importer
    if len(parts) < 2:
        return None
    if parts[0] in MAGAZINES and len(parts) >= 3:
        return "/" + "/".join(parts[:3])   # one issue: /liahona/2026/12
    return "/" + "/".join(parts[:2])


MAGAZINES = {"liahona", "ensign", "friend", "for-the-strength-of-youth", "new-era", "magazines"}


def book(conn, uri: str, report: Report = _noop) -> int:
    """Import a whole book: every page its table of contents lists."""
    toc = _church(uri, listing=True)
    if not toc:
        raise fetch.FetchError(f"Couldn't find {uri} in the Gospel Library")
    body = (toc.get("content") or {}).get("body") or ""
    entries = parse.toc_links(body, uri)
    if not entries:
        raise fetch.FetchError("That page has no table of contents. Paste the link to the book itself.")
    kind = kind_for(uri)
    title = parse.book_title(body) or (toc.get("meta") or {}).get("title") or uri.rsplit("/", 1)[-1]
    cid = _collection(conn, kind, uri.lstrip("/"), title, title.lower())
    added = 0
    for i, e in enumerate(entries):
        report(i, len(entries), e["title"][:60])
        if _exists(conn, e["uri"]):
            continue
        data = _church(e["uri"])
        if not data:
            continue
        content = data.get("content") or {}
        html = content.get("body") or ""
        if kind == "help":
            page = parse.study_help_page(html)
        elif kind == "hymns":
            page = parse.hymn_page(html)
        else:
            page = parse.church_page(html, content.get("footnotes"))
        if not page["blocks"]:
            continue
        page["title"] = page.get("title") or e["title"]
        if e.get("label") and kind == "book":
            page["date_label"] = e["label"]          # "Chapter 3", "Lesson 1"
        position = page.get("number") or (i + 1)
        if kind == "hymns" and page.get("number"):
            page["date_label"] = f"No. {page['number']}"
        save_doc(conn, cid, e["uri"], f"{CHURCH}/study{e['uri']}?lang=eng", page, position)
        added += 1
    report(len(entries), len(entries), f"{added} new pages")
    return added


def chapter_summaries(conn, report: Report = _noop) -> int:
    """The summary above every scripture chapter, for chapters that don't have one yet."""
    todo = conn.execute(
        "SELECT c.id, c.number, b.slug, v.slug FROM chapters c JOIN books b ON b.id = c.book_id"
        " JOIN volumes v ON v.id = b.volume_id WHERE c.summary IS NULL ORDER BY c.id").fetchall()
    done = 0
    for i, (cid, number, book_slug, vol) in enumerate(todo):
        report(i, len(todo), f"{book_slug} {number}")
        data = _church(f"/scriptures/{vol}/{book_slug}/{number}")
        if not data:
            continue
        summary = parse.chapter_summary((data.get("content") or {}).get("body") or "")
        with conn:
            conn.execute("UPDATE chapters SET summary = ? WHERE id = ?", (summary or "", cid))
        done += 1
    report(len(todo), len(todo), f"{done} chapters")
    return done
