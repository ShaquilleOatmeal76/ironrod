"""Reading Gospel Library web pages, since the content API was retired (Dec 2026)."""

from app.importers import fetch, parse, sources

TALK = "/general-conference/2025/04/47oaks"
TALK_HTML = (
    '<html><body><svg role="img"><title>Close</title></svg><title>Divine Helps for Mortality</title>'
    '<main><nav><a href="/study/general-conference/2025/04?lang=eng">April 2025</a></nav>'
    f'<article class="global-template-mobile_lesson" data-uri="{TALK}" lang="en"><header>'
    '<h1 data-aid="0" id="title1">Divine Helps for Mortality</h1>'
    '<p class="author-name" data-aid="1" id="p_a">By President Dallin H. Oaks</p>'
    '<p class="author-role" id="p_b">First Counselor in the First Presidency</p>'
    '<p class="kicker" data-aid="2" id="p_c">Helps guide us through mortality.</p></header>'
    '<div class="body-block"><section>'
    '<p data-aid="3" id="p_d">We existed as spirit children of God.<a class="note-ref" href="#note1">'
    '<sup class="marker" data-value="1"></sup></a> We chose <a href="/study/scriptures/bofm/2-ne/2?lang=eng&amp;id=p27#p27">'
    'liberty</a></a><em></em><a class="note-ref" href="#note2"><sup class="marker"></sup></a>and eternal life.</p>'
    '<ol><li data-full-marker="1."><p data-aid="5" id="p_e">A numbered point of the talk.</p></li></ol>'
    '</section></div>'
    '<footer class="inlineFootnotes"><ul><li data-full-marker="1."><p data-aid="4" id="p_f">See '
    '<a class="scripture-ref" href="/study/scriptures/pgp/abr/3?lang=eng&amp;id=p22#p22">Abraham 3:22</a>.</p></li>'
    '<li id="note2"><p>2 Nephi 2:27.</p></li></ul></footer>'
    '</article><article class="tile"><p id="p_rel">Related reading</p></article></main></body></html>'
)


def test_talk_page_becomes_api_shape():
    data = parse.church_html(TALK_HTML, TALK)
    assert data["meta"]["title"] == "Divine Helps for Mortality"     # not the icon's "Close"
    assert "Related reading" not in data["content"]["body"]          # only the talk's own article
    notes = data["content"]["footnotes"]
    assert notes["note1"]["pid"] == "3" and "Abraham 3:22" in notes["note1"]["text"]
    assert notes["note2"]["pid"] == "3" and notes["note2"]["marker"] == "2."
    page = sources.church_content(data)
    assert page["title"] == "Divine Helps for Mortality" and page["author"] == "President Dallin H. Oaks"
    texts = [t for _, t in page["blocks"]]
    assert texts[0] == "We existed as spirit children of God. We chose liberty and eternal life."
    assert "A numbered point of the talk." in texts                  # a list in the talk stays text
    assert not any("Abraham 3:22" in t for t in texts)               # footnotes aren't paragraphs
    first = page["rich"][0]
    assert [n["marker"] for n in first["notes"]] == ["1", "2"]
    assert first["notes"][0]["links"][0]["text"] == "Abraham 3:22"


def test_a_talk_is_never_read_from_main():
    moved = '<html><main><nav>Menu</nav><article data-uri="/other"><p id="p1">Related</p></article></main></html>'
    assert parse.church_html(moved, "/moved") is None
    assert parse.church_html(moved, "/moved", listing=True)["content"]["body"].startswith("<main>")


def test_conference_contents_2000(monkeypatch):
    toc = "/general-conference/2000/10"
    tile = lambda slug, name, title: (
        '<article class="eden-horizontal-tiles list-tile"><div class="eden-horizontal-tiles__children">'
        f'<a href="/study{toc}/{slug}?lang=eng"><div class="eden-horizontal-tiles-body">'
        f'<span class="eden-horizontal-tiles-body__meta--primary">{name}</span>'
        f'<span class="eden-horizontal-tiles-body__title">{title}</span></div></a></div></article>')
    html = (f'<html><title>October 2000</title><main><article data-uri="{toc}"><nav><a href="/study/general-conference?lang=eng">'
            'General Conference</a></nav><h1>October 2000</h1><nav><ul>'
            + tile("saturday-morning-session", "", "Saturday Morning Session")
            + tile("come-and-see", "Alexander B. Morrison", "“Come and See”")
            + tile("testimony", "Loren C. Dunn", "Testimony") + "</ul></nav></article></main></html>")
    urls = []
    monkeypatch.setattr(fetch, "get", lambda url, **kw: urls.append(url) or (html if url.endswith(f"{toc}?lang=eng") else None))
    data = sources._church(toc, listing=True)
    assert urls == [f"https://www.churchofjesuschrist.org/study{toc}?lang=eng"]
    assert parse.conference_talk_uris(data["content"]["body"], 2000, "10") == [f"{toc}/come-and-see", f"{toc}/testimony"]


def test_new_tiles_in_contents():
    manual = "/manual/come-follow-me-for-home-and-church-new-testament-2027"
    li = lambda n, when, title, attrs="": (
        f'<li{attrs}><article class="eden-horizontal-tiles list-tile"><a href="/study{manual}/{n:02d}?lang=eng">'
        f'<span class="eden-horizontal-tiles-body__meta--primary">{when}</span>'
        f'<span class="eden-horizontal-tiles-body__title">{title}</span></a></article></li>')
    body = (f'<main><a href="/study/manual?lang=eng">Manuals</a><ul>' + li(1, "", "Introduction")
            + li(2, "December 29–January 4", "Matthew 1; Luke 1") + li(3, "January 5–11", "Matthew 2; Luke 2")
            + "</ul></main>")
    entries = parse.manual_toc(body)
    assert [e["title"] for e in entries] == ["Introduction", "Matthew 1; Luke 1", "Matthew 2; Luke 2"]
    assert entries[1]["subtitle"] == "December 29–January 4"
    wk = parse.lesson_week(entries[1], 2027, first_lesson=True)
    assert wk and wk[0].isoformat() == "2026-12-29" and wk[2] == "Matthew 1; Luke 1"
    links = parse.toc_links(body, manual)
    assert [l["uri"] for l in links] == [f"{manual}/01", f"{manual}/02", f"{manual}/03"]
    assert links[2]["title"] == "Matthew 2; Luke 2" and links[2]["label"] == "January 5–11"
