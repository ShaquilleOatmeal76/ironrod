"""Phase 4 tests: parsing, importing (with the network faked), doc reading,
paragraph markup, verse<->paragraph links, search, graph."""

from datetime import date

import pytest

from app.importers import fetch, parse, sources
from tests.test_library import client  # noqa: F401

TALK_HTML = """
<header><p class="kicker">Faith is a principle of action.</p>
<h1 id="title1">The Seed of Faith</h1>
<p class="author-name">By Elder Example Speaker</p>
<p class="author-role">Of the Quorum of the Twelve Apostles</p></header>
<div class="body-block">
<p id="p1">Alma taught that faith is not a perfect knowledge.<sup class="marker" data-value="1">1</sup></p>
<h2 id="title2">Planting the Word</h2>
<p id="p_aB3dE">We compare the word unto a seed , and it begins to swell .</p>
<figure><p class="figcaption">A photo caption</p></figure>
<blockquote><p>A quoted line of scripture.</p></blockquote>
<ul><li><p>First point</p></li><li>Second point</li></ul>
</div>
<footer class="notes"><p id="note1">1. Alma 32:21.</p></footer>
"""

CONF_TOC = """
<a href="/study/general-conference/2024/10/saturday-morning-session?lang=eng">Saturday Morning</a>
<a href="/study/general-conference/2024/10/11example?lang=eng">Talk one</a>
<a href="/study/general-conference/2024/10/12other?lang=eng#p1">Talk two</a>
<a href="/study/general-conference/2024/10/11example?lang=eng">dupe</a>
<a href="/study/general-conference/2024/10/media">media</a>
<a href="/study/scriptures/bofm/alma/32">not a talk</a>
"""

# Shapes copied (trimmed) from the real content API, December 2026.
M = "/study/manual/come-follow-me-for-home-and-church-old-testament-2026"
CFM_TOC = f"""
<header><h1 class="title">Come, Follow Me—For Home and Church: Old Testament 2026</h1></header>
<nav class="manifest"><ul class="doc-map">
<li><h2 class="label"><p class="title">Introductory Materials</p></h2><ul class="doc-map">
<li data-content-type="chapter"><a href="{M}/001-conversion?lang=eng" class="list-tile"><p class="title">Conversion Is Our Goal</p><img class="thumbnail" alt="x"/></a></li>
</ul></li>
<li><h2 class="label"><p class="title">January</p></h2><ul class="doc-map">
<li data-content-type="chapter"><a href="{M}/01-thoughts?lang=eng" class="list-tile"><p class="primaryMeta">Thoughts to Keep in Mind</p><p class="title">Reading the Old Testament</p></a></li>
<li data-content-type="chapter" data-date-end="2026-01-04" data-date-start="2025-12-29"><a href="{M}/01?lang=eng" class="list-tile"><p class="primaryMeta">December 29–January 4</p><p class="title">Introduction to the Old Testament</p></a></li>
<li data-content-type="chapter" data-date-end="2026-01-11" data-date-start="2026-01-05"><a href="{M}/02?lang=eng" class="list-tile"><p class="primaryMeta">January 5–11</p><p class="title">Moses 1; Abraham 3</p></a></li>
<li data-content-type="chapter" data-date-end="2026-01-18" data-date-start="2026-01-12"><a href="{M}/03?lang=eng" class="list-tile"><p class="primaryMeta">January 12–18</p><p class="title">Genesis 1–2; Moses 2–3; Abraham 4–5</p></a></li>
</ul></li>
<li><h2 class="label"><p class="title">Appendixes</p></h2><ul class="doc-map">
<li data-content-type="chapter"><a href="{M}/53-appendix-a?lang=eng" class="list-tile"><p class="title">Appendix A: For Parents</p></a></li>
</ul></li></ul></nav>"""


def lesson_page(dates, theme, reading_html, body):
    return f"""<p class="reference">“{dates}. ‘{theme}’”</p><header>
<p class="title-number">{dates}: “{theme}”</p><h1>{reading_html}</h1></header>
<div class="body-block"><p id="p1">{body}</p><section><header><h2>Ideas for Learning at Home and at Church</h2></header>
<p id="p2">Read and ponder.</p></section></div>"""


LESSON_HTML = lesson_page(
    "January 12–18", "In the Beginning God Created the Heaven and the Earth",
    '<a class="scripture-ref" href="/study/scriptures/ot/gen/1">Genesis 1–2</a>; Moses 2–3; Abraham 4–5',
    "The Creation testifies of God.")

BYU_HTML = """<html><body>
<h1 class="single-speech__title">Learning by Faith</h1>
<p class="single-speech__speaker">Example Person</p>
<p class="single-speech__speaker-position">Professor of Things</p>
<p class="single-speech__date">September 22, 2026</p>
<div class="single-speech__content"><p>First paragraph of the speech.</p><p>Second paragraph.</p>
<p>© by Intellectual Reserve, Inc. All rights reserved.</p></div></body></html>"""


def test_church_page_parsing():
    page = parse.church_page(TALK_HTML)
    assert page["title"] == "The Seed of Faith"
    assert page["author"] == "Elder Example Speaker"
    assert page["author_role"].startswith("Of the Quorum")
    assert page["blocks"] == [
        ("p", "Alma taught that faith is not a perfect knowledge."),
        ("h2", "Planting the Word"),
        ("p", "We compare the word unto a seed, and it begins to swell."),
        ("quote", "A quoted line of scripture."),
        ("li", "First point"),
        ("li", "Second point"),
    ]


def test_conference_toc():
    assert parse.conference_talk_uris(CONF_TOC, 2024, "10") == [
        "/general-conference/2024/10/11example", "/general-conference/2024/10/12other"]


@pytest.mark.parametrize("title,first,expected", [
    ("January 5–11: Moses 1; Abraham 3", False, (date(2026, 1, 5), date(2026, 1, 11), "Moses 1; Abraham 3")),
    ("December 29–January 4: Introduction", True, (date(2025, 12, 29), date(2026, 1, 4), "Introduction")),
    ("March 30–April 5: Easter", False, (date(2026, 3, 30), date(2026, 4, 5), "Easter")),
    ("Title Page", False, None),
])
def test_parse_week(title, first, expected):
    assert parse.parse_week(title, 2026, first_lesson=first) == expected


def test_manual_toc_reads_real_layout():
    toc = parse.manual_toc(CFM_TOC)
    weeks = [(e["uri"].rsplit("/", 1)[1], parse.lesson_week(e, 2026)) for e in toc]
    lessons = [(slug, wk) for slug, wk in weeks if wk]
    assert [slug for slug, _ in lessons] == ["01", "02", "03"]       # intro, "thoughts" and appendix skipped
    assert lessons[0][1] == (date(2025, 12, 29), date(2026, 1, 4), "Introduction to the Old Testament")
    assert lessons[1][1][2] == "Moses 1; Abraham 3"


def test_lesson_week_without_date_attributes():
    # older manuals: dates only in the text, split across two elements
    e = {"title": "Moses 1; Abraham 3", "subtitle": "January 5–11", "start": None, "end": None}
    assert parse.lesson_week(e, 2026) == (date(2026, 1, 5), date(2026, 1, 11), "Moses 1; Abraham 3")


def test_byu_parsing():
    s = parse.byu_speech(BYU_HTML)
    assert s["title"] == "Learning by Faith" and s["author"] == "Example Person"
    assert s["published"] == "2026-09-22"
    assert [t for _, t in s["blocks"]] == ["First paragraph of the speech.", "Second paragraph."]


@pytest.fixture(scope="module")
def imported(client, monkeypatch_module):
    """Run the real importers against canned pages."""
    pages = {
        "/general-conference/2024/10": CONF_TOC,
        "/general-conference/2024/10/11example": TALK_HTML,
        "/general-conference/2024/10/12other": TALK_HTML.replace("The Seed of Faith", "Second Talk"),
        sources.cfm_manual_uri(2026): CFM_TOC,
        sources.cfm_manual_uri(2026) + "/01": lesson_page("December 29–January 4", "The Old Testament Testifies of Christ",
                                                          "Introduction to the Old Testament", "Welcome."),
        sources.cfm_manual_uri(2026) + "/02": lesson_page("January 5–11", "This Is My Work and My Glory",
                                                          "Moses 1; Abraham 3", "Moses saw God."),
        sources.cfm_manual_uri(2026) + "/03": LESSON_HTML,
    }

    def fake_json(url):
        uri = url.split("uri=", 1)[1]
        return {"content": {"body": pages[uri]}} if uri in pages else None

    monkeypatch_module.setattr(fetch, "get_json", fake_json)
    monkeypatch_module.setattr(fetch, "get", lambda url, **kw: BYU_HTML)
    conn = client.app.state.conn
    refs = client.app.state.refs
    assert sources.conference(conn, 2024, 10) == 2
    assert sources.conference(conn, 2024, 10) == 0          # re-running is safe
    assert sources.come_follow_me(conn, refs, 2026) == 3
    assert sources.byu_speeches(conn, ["https://speeches.byu.edu/talks/example-person/learning-by-faith"]) == 1
    return client


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def test_library_and_doc(imported):
    lib = {g["kind"]: g for g in imported.get("/api/library").json()}
    conf = lib["conference"]["collections"][0]
    assert conf["title"] == "October 2024 General Conference" and conf["docs"] == 2
    docs = imported.get(f"/api/collections/{conf['id']}").json()["docs"]
    d = imported.get(f"/api/docs/{docs[0]['id']}").json()
    assert d["title"] == "The Seed of Faith" and d["author"] == "Elder Example Speaker"
    assert [p["kind"] for p in d["paras"]][:2] == ["p", "h2"]
    assert d["next_id"] == docs[1]["id"] and d["prev_id"] is None


def test_cfm_week_and_readings(imported):
    wk = imported.get("/api/cfm/week", params={"on": "2026-01-14"}).json()
    assert wk["title"] == "In the Beginning God Created the Heaven and the Earth"
    assert wk["reading"] == "Genesis 1–2; Moses 2–3; Abraham 4–5"
    assert wk["date_label"] == "Jan 12–18" and wk["week_start"] == "2026-01-12"
    assert [r["label"] for r in wk["readings"]] == ["Genesis 1–2", "Moses 2–3", "Abraham 4–5"]
    # the first lesson starts in the previous calendar year
    first = imported.get("/api/cfm/week", params={"on": "2025-12-30"}).json()
    assert first["title"] == "The Old Testament Testifies of Christ" and first["week_start"] == "2025-12-29"
    assert first["date_label"] == "Dec 29–Jan 4"
    assert imported.get("/api/cfm/week", params={"on": "2030-01-01"}).json() is None


def test_para_markup_links_and_search(imported):
    lib = {g["kind"]: g for g in imported.get("/api/library").json()}
    cid = lib["conference"]["collections"][0]["id"]
    doc = imported.get(f"/api/docs/{imported.get(f'/api/collections/{cid}').json()['docs'][0]['id']}").json()
    para = doc["paras"][0]["id"]

    assert imported.put("/api/para-highlights", json={"para_id": para, "color": "doctrine"}).status_code == 200
    note = imported.post("/api/notes", json={"body_html": "<p>Good talk paragraph</p>", "para_id": para}).json()
    assert note["para"]["doc_title"] == "The Seed of Faith"
    link = imported.post("/api/para-links", json={"para_id": para, "to": "Alma 32:21", "label": "quotes"}).json()
    assert link["verse"]["label"] == "Alma 32:21"

    d = imported.get(f"/api/paras/{para}").json()
    doctrine = next(lab["id"] for lab in imported.get("/api/highlight-labels").json()["labels"] if lab["name"] == "Doctrine")
    assert d["highlight"] == doctrine and len(d["notes"]) == 1 and d["links"][0]["other"]["label"] == "Alma 32:21"
    doc2 = imported.get(f"/api/docs/{doc['id']}").json()
    assert doc2["paras"][0]["links"] == 1 and doc2["paras"][0]["notes"] == 1

    # visible from the verse side too
    v = link["verse"]["start_verse_id"]
    talk_links = [l for l in imported.get(f"/api/verses/{v}").json()["links"] if l["kind"] == "para"]
    assert talk_links[0]["other"]["doc_title"] == "The Seed of Faith"
    assert imported.get("/api/annotations/bofm/alma/32").json()["21"]["links"] >= 1

    # search finds talk paragraphs
    hits = imported.get("/api/search", params={"q": "perfect knowledge"}).json()["talks"]["items"]
    assert hits and hits[0]["title"] in ("The Seed of Faith", "Second Talk")

    # graph around the verse includes the paragraph and the note
    g = imported.get("/api/graph", params={"verse_id": v}).json()
    kinds = {n["kind"] for n in g["nodes"]}
    assert {"verse", "talk", "note"} <= kinds and g["edges"]

    assert imported.delete(f"/api/para-links/{link['id']}").status_code == 204
    imported.delete(f"/api/notes/{note['id']}")


def test_import_validation(client):
    assert client.post("/api/import", json={"kind": "conference", "year": 2024, "month": 5}).status_code == 422
    assert client.post("/api/import", json={"kind": "byu"}).status_code == 422
    assert client.post("/api/import", json={"kind": "nope"}).status_code == 422
