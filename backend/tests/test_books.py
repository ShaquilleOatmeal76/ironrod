"""Books, study helps, hymns and chapter summaries (network faked with real page shapes)."""

import pytest

from app.importers import fetch, sources
from tests.test_library import client  # noqa: F401

GS_TOC = """<header><h1 class="title">Guide to the Scriptures</h1></header><nav class="manifest"><ul class="doc-map">
<li><a href="/study/scriptures/gs/abinadi?lang=eng" class="list-tile"><p class="title">Abinadi</p></a></li>
<li><a href="/study/scriptures/gs/faith?lang=eng" class="list-tile"><p class="title">Faith</p></a></li>
<li><a href="/study/manual/something-else?lang=eng" class="list-tile"><p class="title">Not part of it</p></a></li>
</ul></nav>"""
GS_ABINADI = """<header><h1><strong>Abinadi</strong></h1></header><div class="body-block">
<nav class="index"><ul class="reference"><li><p class="title"><em>See also</em> <a class="scripture-ref" href="/study/scriptures/gs/faith?lang=eng">Faith</a></p></li></ul></nav>
<p data-aid="1">A Nephite prophet in the Book of Mormon.</p>
<nav class="index"><ul><li><p class="entry" data-aid="2">Was burned to death by King Noah, <a class="scripture-ref" href="/study/scriptures/bofm/mosiah/17?lang=eng&amp;id=p20#p20">Mosiah 17:20</a>.</p></li></ul></nav></div>"""
GS_FAITH = """<header><h1><strong>Faith</strong></h1></header><div class="body-block"><nav class="index"><ul>
<li><p class="entry"><span class="key-word">faith</span> is not to have a perfect knowledge, <a class="scripture-ref" href="/study/scriptures/bofm/alma/32?lang=eng&amp;id=p21#p21">Alma 32:21</a>.</p></li>
</ul></nav></div>"""
HYMNS_TOC = """<header><h1 class="title">Hymns</h1></header><nav class="manifest"><ul class="doc-map">
<li><a href="/study/manual/hymns/lead-kindly-light?lang=eng" class="list-tile"><p class="title">Lead, Kindly Light</p></a></li></ul></nav>"""
HYMN = """<header><p class="song-number">97</p><h1>Lead, Kindly Light</h1></header><div class="body-block">
<figure class="music"><p class="label">Prayerfully</p><div class="poetry">
<div class="stanza"><p class="line"><span class="verse-number">1. </span>Lead, kindly Light, amid th’encircling gloom;</p><p class="line">Lead thou me on!</p></div>
<div class="stanza"><p class="line"><span class="verse-number">2. </span>I was not ever thus, nor pray’d that thou</p></div></div>
<div class="citation-info"><p><em>Text:</em> John Henry Newman, 1801–1890</p></div></figure>
<p data-aid="9"><a class="scripture-ref" href="/study/scriptures/bofm/alma/32?lang=eng&amp;id=p21#p21">Alma 32:21</a></p></div>"""
PMG_TOC = """<header><h1 class="title">Preach My Gospel: A Guide to Sharing the Gospel of Jesus Christ</h1></header>
<nav class="manifest"><ul class="doc-map"><li><a href="/study/manual/preach-my-gospel-2023/03-chapter-1?lang=eng" class="list-tile"><p class="primaryMeta">Chapter 1</p><p class="title">Fulfill Your Missionary Purpose</p></a></li>
<li><h2 class="label"><p class="title">Chapter 3</p></h2><ul class="doc-map"><li><a href="/study/manual/preach-my-gospel-2023/04-chapter-3/08-chapter-3-lesson-1?lang=eng" class="list-tile"><p class="primaryMeta">Lesson 1</p><p class="title">The Message of the Restoration</p></a></li></ul></li></ul></nav>"""
PMG_CH1 = """<header><h1>Fulfill Your Missionary Purpose</h1></header><div class="body-block"><p data-aid="1">Your purpose is to invite others to come unto Christ.<a class="note-ref" href="#note1"><sup class="marker"></sup></a></p></div>"""
PMG_L1 = """<header><h1>The Message of the Restoration of the Gospel of Jesus Christ</h1></header><div class="body-block"><p>God is our loving Heavenly Father.</p></div>"""
CHAPTER = """<header><p class="title-number">Chapter 32</p><p class="study-summary">Alma teaches the poor whose afflictions had humbled them—Faith is a hope in that which is not seen.</p></header><div class="body-block"><p class="verse">1 …</p></div>"""

PAGES = {
    "/scriptures/gs": (GS_TOC, {}), "/scriptures/gs/abinadi": (GS_ABINADI, {}), "/scriptures/gs/faith": (GS_FAITH, {}),
    "/manual/hymns": (HYMNS_TOC, {}), "/manual/hymns/lead-kindly-light": (HYMN, {}),
    "/manual/preach-my-gospel-2023": (PMG_TOC, {}),
    "/manual/preach-my-gospel-2023/03-chapter-1": (PMG_CH1, {"note1": {"marker": "1.", "pid": "1", "text":
        '<p>See <a class="scripture-ref" href="/study/scriptures/bofm/moro/10?lang=eng&amp;id=p32#p32">Moroni 10:32</a>.</p>'}}),
    "/manual/preach-my-gospel-2023/04-chapter-3/08-chapter-3-lesson-1": (PMG_L1, {}),
    "/scriptures/bofm/alma/32": (CHAPTER, {}),
}


@pytest.fixture(scope="module")
def books(client):
    mp = pytest.MonkeyPatch()

    def fake_church(uri, listing=False):   # the page, already in the shape _church returns
        if uri not in PAGES:
            return None
        body, notes = PAGES[uri]
        return {"meta": {"title": "x"}, "content": {"body": body, "footnotes": notes}}
    mp.setattr(sources, "_church", fake_church)
    conn = client.app.state.conn
    assert sources.book(conn, "/scriptures/gs") == 2
    assert sources.book(conn, "/manual/hymns") == 1
    assert sources.book(conn, "/manual/preach-my-gospel-2023") == 2
    assert sources.book(conn, "/manual/preach-my-gospel-2023") == 0   # re-running is safe
    yield client
    mp.undo()


def lib(c):
    return {g["kind"]: g for g in c.get("/api/library").json()}


def test_study_helps(books):
    gs = lib(books)["help"]["collections"][0]
    assert gs["title"] == "Guide to the Scriptures" and gs["docs"] == 2
    docs = books.get(f"/api/collections/{gs['id']}").json()["docs"]
    assert [d["title"] for d in docs] == ["Abinadi", "Faith"]           # alphabetical
    ab = books.get(f"/api/docs/{docs[0]['id']}").json()
    texts = [(p["kind"], p["text"]) for p in ab["paras"]]
    assert texts == [("p", "See also Faith"), ("p", "A Nephite prophet in the Book of Mormon."),
                     ("li", "Was burned to death by King Noah, Mosiah 17:20.")]
    see_also = ab["paras"][0]["refs"][0]
    assert see_also["kind"] == "help" and see_also["doc_id"] == docs[1]["id"]   # links between entries work
    assert ab["paras"][2]["refs"][0]["label"] == "Mosiah 17:20"


def test_hymns(books):
    h = lib(books)["hymns"]["collections"][0]
    doc = books.get(f"/api/collections/{h['id']}").json()["docs"][0]
    d = books.get(f"/api/docs/{doc['id']}").json()
    assert d["title"] == "Lead, Kindly Light" and d["date_label"] == "No. 97" and d["kind"] == "hymns"
    assert d["paras"][0]["text"] == "1. Lead, kindly Light, amid th’encircling gloom;\nLead thou me on!"
    assert d["paras"][2]["kind"] == "h3" and d["paras"][3]["refs"][0]["label"] == "Alma 32:21"


def test_books_and_cited_by(books):
    pmg = lib(books)["book"]["collections"][0]
    assert pmg["title"].startswith("Preach My Gospel") and pmg["docs"] == 2
    docs = books.get(f"/api/collections/{pmg['id']}").json()["docs"]
    assert [d["date_label"] for d in docs] == ["Chapter 1", "Lesson 1"]
    ch1 = books.get(f"/api/docs/{docs[0]['id']}").json()
    assert ch1["paras"][0]["footnotes"][0]["links"][0]["label"] == "Moroni 10:32"
    # the verse panel lists what points at a verse: study helps first
    v = books.get("/api/refs/resolve", params={"q": "Alma 32:21"}).json()["start_verse_id"]
    cited = books.get(f"/api/verses/{v}").json()["cited_by"]
    assert [c["kind"] for c in cited] == ["help", "hymns"]
    assert cited[0]["title"] == "Faith" and "perfect knowledge" in cited[0]["text"]


def test_import_from_a_pasted_link(books):
    assert books.post("/api/import", json={"kind": "book", "url": "https://example.com/x"}).status_code == 422
    assert books.post("/api/import", json={"kind": "book", "url": "https://www.churchofjesuschrist.org/study/scriptures/bofm/alma/32"}).status_code == 422
    from app.importers.sources import uri_from
    assert uri_from("https://www.churchofjesuschrist.org/study/liahona/2026/12/15-x?lang=eng") == "/liahona/2026/12"


def test_chapter_summaries(books):
    conn = books.app.state.conn
    with conn:
        conn.execute("UPDATE chapters SET summary = '' WHERE summary IS NULL AND id NOT IN"
                     " (SELECT c.id FROM chapters c JOIN books b ON b.id = c.book_id WHERE b.slug = 'alma' AND c.number = 32)")
    assert books.get("/api/library/status").json()["missing_summaries"] == 1
    assert sources.chapter_summaries(conn) == 1
    ch = books.get("/api/read/bofm/alma/32").json()
    assert ch["summary"].startswith("Alma teaches the poor")
    assert books.get("/api/read/bofm/alma/31").json()["summary"] is None


def test_upgrade_keeps_existing_talks(tmp_path, monkeypatch):
    """Migration 013 rebuilds the collections table; talks, paragraphs and
    highlights on them must come through untouched."""
    from app import db
    path = tmp_path / "old.db"
    conn = db.connect(path)
    files = sorted(db.MIGRATIONS_DIR.glob("*.sql"))
    monkeypatch.setattr(db, "MIGRATIONS_DIR", tmp_path / "m")
    (tmp_path / "m").mkdir()
    for f in files:
        if f.name < "013":
            (tmp_path / "m" / f.name).write_text(f.read_text())
    db.migrate(conn)
    with conn:
        conn.execute("INSERT INTO collections (id, kind, slug, title, sort_key) VALUES (7, 'conference', 'c', 'Conf', 'k')")
        conn.execute("INSERT INTO docs (id, collection_id, source_uri, source_url, title) VALUES (3, 7, '/x', 'u', 'Talk')")
        conn.execute("INSERT INTO doc_paras (doc_id, position, text) VALUES (3, 1, 'hello')")
    for f in files:
        (tmp_path / "m" / f.name).write_text(f.read_text())
    assert "013_more_content.sql" in db.migrate(conn)
    assert conn.execute("SELECT title FROM docs WHERE id = 3").fetchone()[0] == "Talk"
    assert conn.execute("SELECT COUNT(*) FROM doc_paras WHERE doc_id = 3").fetchone()[0] == 1
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with conn:
        conn.execute("INSERT INTO collections (kind, slug, title, sort_key) VALUES ('hymns', 'h', 'Hymns', 'h')")
    conn.close()


def test_find_in_library(books):
    got = lambda q: [d["title"] for d in books.get("/api/library/find", params={"q": q}).json()]
    assert got("faith")[0] == "Faith"                      # exact title first
    assert got("97") == ["Lead, Kindly Light"]            # hymn by number
    assert got("lead kindly") == ["Lead, Kindly Light"]   # every word must match
    assert "Fulfill Your Missionary Purpose" in got("missionary")
    assert got("zzzz") == []
    assert books.get("/api/library/find", params={"q": ""}).status_code == 422
