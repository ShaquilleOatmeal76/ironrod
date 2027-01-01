"""HTML -> paragraphs. Pure functions (no network), so they're easy to test.

Page structure notes (from the sites' current markup and from other
open-source importers that track it):

churchofjesuschrist.org Gospel Library pages
  The content API (/study/api/v3/language-pages/…) was retired in Dec 2026; we
  now read the page itself, GET /study/<uri>?lang=eng, and church_html() turns
  it back into the shape that API gave: {"content": {"body", "footnotes"}}.
  The page's text is the <article data-uri="<uri>">; a listing may lack one,
  then its <main> is used. Footnotes are <li data-full-marker="5."> (or older
  <li id="note5">) in the article's <footer>; the paragraph they belong to has
  the marker link <a class="note-ref" href="#note5">.
  Talk body: <header> with h1, p.author-name, p.author-role, p.kicker;
  paragraphs are <p id="p1"> (older) or <p id="p_aB3dE"> (newer);
  footnote markers are <sup class="marker">; notes live in <footer>.
  A conference page lists its talks as links to
  /study/general-conference/<year>/<month>/<slug>.
  A manual's contents page lists its pages as <a class="list-tile"> with p.title.

speeches.byu.edu
  Static HTML. Transcript in .single-speech__content (older template) or
  .individual-speech__content (2026 template).
"""

import re
from datetime import date, datetime

from bs4 import BeautifulSoup, Tag

MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]

_SKIP_CLASSES = {"author-name", "author-role", "kicker", "title", "title-number",
                 "study-summary", "intro", "figcaption", "caption", "reference",
                 "short-reference", "image-credit", "credit"}
_BLOCK_TAGS = ("h2", "h3", "p", "li", "blockquote")


def _text(el: Tag) -> str:
    for sup in el.select("sup.marker, sup.footnote, sup"):
        sup.decompose()
    t = el.get_text(" ", strip=True).replace("\xa0", " ")
    t = re.sub(r"\s+([,.;:!?”’)])", r"\1", t)   # "word ," -> "word,"
    t = re.sub(r"([“‘(])\s+", r"\1", t)
    return re.sub(r"\s{2,}", " ", t).strip()


def blocks(root: Tag) -> list[tuple[str, str]]:
    """Readable blocks in document order: [(kind, text)] with kind in
    p / h2 / h3 / li / quote. Skips headers, footers, figures and notes."""
    return [(b["kind"], b["text"]) for b in rich_blocks(root)]


def rich_blocks(root: Tag) -> list[dict]:
    """Like blocks(), plus each block's data-aid (footnotes point at it) and
    its links: [{kind, text, aid, links: [{text, href}]}].

    Come Follow Me sections start with a small header: the scriptures the
    section is about ("Micah 6:1–8") and its heading. Both are kept, heading
    first, the scripture line right under it. Videos become a line that links
    to the video, and teaching tips ("Be patient. …") are kept as quotes."""
    out: list[dict] = []
    for el in root.find_all(lambda t: t.name in _BLOCK_TAGS or (t.name == "figure" and _is_video(t))):
        if el.name == "figure":
            out.append(_video(el))
            continue
        head = el.find_parent("header")
        if head is not None:
            in_section = head.find_parent("section") is not None
            is_ref = el.name == "p" and "scripture-title" in (el.get("class") or [])
            if not in_section or not (el.name in ("h2", "h3") or is_ref):
                continue
        fig = el.find_parent("figure")
        if fig is not None and "for-teacher" not in (fig.get("class") or []):
            continue
        if el.find_parent(["footer", "nav", "aside"]):
            continue
        if set(el.get("class") or []) & _SKIP_CLASSES:
            continue
        # don't double-count: a <p> inside an <li>/<blockquote> is emitted by the parent
        if el.name == "p" and el.find_parent(["li", "blockquote"]):
            continue
        if el.name in ("li", "blockquote") and el.find_parent(["li", "blockquote"]):
            continue
        aid = el.get("data-aid") or next((d.get("data-aid") for d in el.find_all(attrs={"data-aid": True})), None)
        links = links_in(el)
        text = _text(el)
        if not text or text.startswith("©"):
            continue
        kind = "quote" if (el.name == "blockquote" or fig is not None) else el.name
        block = {"kind": kind, "text": text, "aid": aid, "links": links}
        # the scripture line goes under the heading it belongs to
        if head is not None and el.name in ("h2", "h3") and out and out[-1].get("_ref_of") is head:
            out.insert(len(out) - 1, block)
            continue
        if head is not None and el.name == "p":
            block["_ref_of"] = head
        out.append(block)
    for b in out:
        b.pop("_ref_of", None)
    return out


def _is_video(fig: Tag) -> bool:
    return "video" in (fig.get("class") or []) and fig.find("video") is not None


def _video(fig: Tag) -> dict:
    v = fig.find("video")
    title = v.get("data-video-title") or _first(fig, ".title") or "Video"
    length = v.get("data-duration-string")
    mp4s = [s for s in fig.find_all("source") if (s.get("type") or "").startswith("video/mp4")]
    best = next((s for s in mp4s if s.get("data-height") == "720"), mp4s[-1] if mp4s else None)
    text = f"Video: {title}" + (f" ({length})" if length else "")
    links = [{"text": title, "href": best["src"]}] if best and best.get("src") else []
    return {"kind": "p", "text": text, "aid": None, "links": links}


def links_in(el: Tag) -> list[dict]:
    """The links inside an element, in order: [{text, href}]. Footnote markers aren't links."""
    out = []
    for a in el.select("a[href]"):
        if "note-ref" in (a.get("class") or []):
            continue
        text = re.sub(r"\s+", " ", a.get_text(" ", strip=True).replace("\xa0", " ")).strip()
        if text:
            out.append({"text": text, "href": a["href"].replace("&amp;", "&")})
    return out


_NOTE_NUM = re.compile(r"note-?(\d+)")


def church_html(html: str, uri: str, listing: bool = False) -> dict | None:
    """A Gospel Library web page -> {"meta": {"title"}, "content": {"body", "footnotes"}},
    the same shape the retired content API gave. None if the page has no text.

    A talk is only ever read from the <article> naming it; a listing (a table of
    contents) falls back to <main>, since some listings aren't an article."""
    # the live pages drop the space between two footnoted words: "endless</a><em></em><a …>torment"
    html = re.sub(r"</a><em></em>(?=<a\b)", "</a> ", html)
    soup = BeautifulSoup(html, "html.parser")
    body = soup.find("article", attrs={"data-uri": uri})
    if body is None and listing:
        body = soup.find("main")
    if body is None:
        return None
    for svg in soup.find_all("svg"):   # an icon's <title>Close</title> can come before the page's
        svg.decompose()
    title_el = soup.find("title")
    notes: dict[str, dict] = {}
    footer = body.find("footer")
    if footer is not None:
        for li in footer.find_all("li"):
            marker = (li.get("data-full-marker") or "").strip()
            m = re.fullmatch(r"(\d+)\.?", marker) or _NOTE_NUM.fullmatch(li.get("id") or "")
            if not m:
                continue
            n = m.group(1)
            ref = body.find("a", href=re.compile(rf"#note-?{n}$"))
            para = ref.find_parent(attrs={"data-aid": True}) if ref else None
            notes[f"note{n}"] = {"marker": f"{n}.", "pid": para.get("data-aid") if para else None,
                                 "text": li.decode_contents()}
        footer.decompose()                 # notes aren't paragraphs of the page
    return {"meta": {"title": title_el.get_text(" ", strip=True) if title_el else ""},
            "content": {"body": str(body), "footnotes": notes}}


def footnotes(notes: dict | None) -> dict[str, list[dict]]:
    """The content API's footnotes ({"note1": {marker, pid, text}}) grouped by
    the paragraph they belong to: {aid: [{marker, text, links}]}."""
    out: dict[str, list[dict]] = {}
    for n in (notes or {}).values():
        if not isinstance(n, dict) or not n.get("pid"):
            continue
        soup = BeautifulSoup(n.get("text") or "", "html.parser")
        text = _text(BeautifulSoup(str(soup), "html.parser"))
        if not text:
            continue
        out.setdefault(str(n["pid"]), []).append(
            {"marker": (n.get("marker") or "").rstrip(".") or "*", "text": text, "links": links_in(soup)})
    return out


def _first(soup, selectors: str) -> str | None:
    el = soup.select_one(selectors)
    return _text(el) if el else None


# --- conference ------------------------------------------------------------------
def conference_talk_uris(body_html: str, year: int, month: str) -> list[str]:
    soup = BeautifulSoup(body_html, "html.parser")
    prefix = f"/study/general-conference/{year}/{month}/"
    seen, out = set(), []
    for a in soup.select("a[href]"):
        href = a["href"].split("?")[0].split("#")[0]
        if not href.startswith(prefix):
            continue
        slug = href[len(prefix):]
        if not slug or "/" in slug or slug == "media" or slug.endswith(("session", "meeting")):
            continue
        uri = f"/general-conference/{year}/{month}/{slug}"
        if uri not in seen:
            seen.add(uri)
            out.append(uri)
    return out


def church_page(body_html: str, notes: dict | None = None) -> dict:
    """Title, author, role and paragraphs from a content-API body.

    "rich" has each block's links and footnotes (pass the API's content.footnotes)."""
    soup = BeautifulSoup(body_html, "html.parser")
    title = _first(soup, "h1") or ""
    author = _first(soup, ".author-name")
    role = _first(soup, ".author-role")
    kicker = _first(soup, ".kicker")
    title_number = _first(soup, ".title-number")
    root = soup.select_one(".body-block") or soup
    rich = rich_blocks(root)
    by_aid = footnotes(notes)
    for b in rich:
        b["notes"] = by_aid.get(b["aid"] or "", [])
    return {"title": title, "author": _clean_author(author), "author_role": role,
            "kicker": kicker, "title_number": title_number,
            "blocks": [(b["kind"], b["text"]) for b in rich], "rich": rich}


def _clean_author(name: str | None) -> str | None:
    if not name:
        return None
    return re.sub(r"^By\s+", "", name).strip()


# --- Come Follow Me ---------------------------------------------------------------
def manual_toc(body_html: str) -> list[dict]:
    """Pages listed in a manual's table of contents.

    [{uri, title, subtitle, start, end}]. Weekly Come Follow Me lessons look like
    <li data-date-start="2026-01-05" data-date-end="2026-01-11">
      <a class="list-tile" href="/study/manual/…/02"><p class="primaryMeta">January 5–11</p>
      <p class="title">Moses 1; Abraham 3</p></a></li>
    so the dates come from the <li> when it has them.
    """
    soup = BeautifulSoup(body_html, "html.parser")
    out, seen = [], set()
    for a in soup.select("a.list-tile, a[href*='/study/manual/']"):
        m = re.search(r"/study(/manual/[^?#\"]+)", a.get("href", ""))
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        title = _first(a, _TILE_TITLE) or _text(a)
        subtitle = _first(a, _TILE_META)
        li = a.find_parent("li")
        start = _iso_date(li.get("data-date-start")) if li else None
        end = _iso_date(li.get("data-date-end")) if li else None
        out.append({"uri": m.group(1), "title": title, "subtitle": subtitle, "start": start, "end": end})
    return out


# A listing entry's title and its small line above it, in the old list-tile markup
# and in the tiles used since Dec 2026 (…-body__title / …-body__meta--primary).
_TILE_TITLE = "p.title, [class*='body__title']"
_TILE_META = "p.primaryMeta, p.primary-meta, p.subtitle, p.title-number, [class*='meta--primary']"


def _iso_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def lesson_week(entry: dict, manual_year: int, first_lesson: bool = False):
    """(start, end, reading) for a table-of-contents entry, or None if it isn't a weekly lesson."""
    if entry.get("start") and entry.get("end"):
        return entry["start"], entry["end"], (entry.get("title") or "").strip()
    sub, title = entry.get("subtitle"), entry.get("title")
    for text in ([f"{sub}: {title}"] if sub else []) + [title]:
        wk = parse_week(text, manual_year, first_lesson)
        if wk:
            return wk
    return None


_DATE_RANGE = re.compile(
    r"^\s*(?P<m1>[A-Z][a-z]+)\s+(?P<d1>\d{1,2})\s*[–—-]\s*"
    r"(?:(?P<m2>[A-Z][a-z]+)\s+)?(?P<d2>\d{1,2})(?:\s*:\s*|\s+)?(?P<rest>.*)$"
)


def parse_week(title: str, manual_year: int, first_lesson: bool = False):
    """'December 29–January 4: Genesis 1' -> (date, date, 'Genesis 1') or None."""
    m = _DATE_RANGE.match(title or "")
    if not m or m["m1"].lower() not in MONTHS:
        return None
    m1 = MONTHS.index(m["m1"].lower()) + 1
    m2 = MONTHS.index(m["m2"].lower()) + 1 if m["m2"] and m["m2"].lower() in MONTHS else m1
    y1 = manual_year - 1 if (m1 == 12 and first_lesson) else manual_year
    y2 = y1 + 1 if m2 < m1 else y1
    try:
        start, end = date(y1, m1, int(m["d1"])), date(y2, m2, int(m["d2"]))
    except ValueError:
        return None
    return start, end, (m["rest"] or "").strip()


# --- BYU speeches -----------------------------------------------------------------
_BYU_CONTENT = ".single-speech__content, .individual-speech__content"
_BYU_DATE_FORMATS = ("%B %d, %Y", "%d %b %Y", "%d %B %Y", "%b %d, %Y")


def byu_speech(html: str) -> dict | None:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(_BYU_CONTENT)
    if not content:
        return None
    text = content.get_text(" ", strip=True).lower()
    unavailable = "single-speech__unavailable-message" in (content.get("class") or []) or \
        "text for this speech is unavailable" in text or "text of this speech is being edited" in text
    raw_date = _first(soup, ".single-speech__date, .individual-speech__date")
    published = None
    for fmt in _BYU_DATE_FORMATS:
        try:
            published = datetime.strptime(raw_date or "", fmt).date()
            break
        except ValueError:
            continue
    return {
        "title": _first(soup, ".single-speech__title, .individual-speech__title") or "",
        "author": _first(soup, ".single-speech__speaker, .individual-speech__speakers"),
        "author_role": _first(soup, ".single-speech__speaker-position, .individual-speech__position"),
        "date_label": published.strftime("%B %-d, %Y") if published else raw_date,
        "published": published.isoformat() if published else None,
        "blocks": [] if unavailable else blocks(content),
    }


# --- books, study helps, hymns --------------------------------------------------------
def toc_links(body_html: str, uri: str) -> list[dict]:
    """Every page a book's table of contents lists, in order: [{uri, title, label}].
    Only pages inside the book (its uri plus a slash) count."""
    soup = BeautifulSoup(body_html, "html.parser")
    prefix = f"/study{uri.rstrip('/')}/"
    out, seen = [], set()
    # old markup: a.list-tile / nav.manifest; since Dec 2026 any link inside the book will do
    for a in soup.select("a.list-tile, nav.manifest a[href]") or soup.select("a[href]"):
        href = a.get("href", "").split("?")[0].split("#")[0]
        if not href.startswith(prefix) or href in seen:
            continue
        seen.add(href)
        out.append({"uri": href[len("/study"):], "title": _first(a, _TILE_TITLE) or _text(a),
                    "label": _first(a, _TILE_META)})
    return out


def book_title(body_html: str) -> str:
    soup = BeautifulSoup(body_html, "html.parser")
    return _first(soup, "header h1, h1") or ""


def study_help_page(body_html: str) -> dict:
    """A Guide to the Scriptures / Bible Dictionary / Topical Guide entry.
    These keep their entries in <nav class="index"> lists, which ordinary pages
    skip, and their "See also" line in a p.title."""
    soup = BeautifulSoup(body_html, "html.parser")
    title = _first(soup, "h1") or ""
    root = soup.select_one(".body-block") or soup
    rich = []
    for el in root.find_all(["p", "h2", "h3"]):
        if el.find_parent(["figure", "footer"]):
            continue
        links = links_in(el)
        text = _text(el)
        if not text:
            continue
        cls = set(el.get("class") or [])
        kind = el.name if el.name in ("h2", "h3") else ("li" if "entry" in cls else "p")
        rich.append({"kind": kind, "text": text, "aid": el.get("data-aid"), "links": links, "notes": []})
    return {"title": title, "author": None, "author_role": None, "blocks": [(b["kind"], b["text"]) for b in rich],
            "rich": rich}


def hymn_page(body_html: str) -> dict:
    """A hymn: number, title, each verse as one block (lines kept with newlines),
    the credits, and the scriptures listed under it."""
    soup = BeautifulSoup(body_html, "html.parser")
    title = _first(soup, "h1") or ""
    number = _first(soup, ".song-number")
    rich = []
    for stanza in soup.select(".poetry .stanza, .poetry .chorus, .stanza"):
        if stanza.find_parent(class_="stanza") and stanza.find_parent(class_="stanza") is not stanza:
            continue
        lines = [_text(p) for p in stanza.select("p.line, p")]
        lines = [ln for ln in lines if ln]
        if lines:
            rich.append({"kind": "quote", "text": "\n".join(lines), "aid": None, "links": [], "notes": []})
    credits = [_text(p) for p in soup.select(".citation-info p")]
    for c in credits:
        if c:
            rich.append({"kind": "h3", "text": c, "aid": None, "links": [], "notes": []})
    body = soup.select_one(".body-block") or soup
    for p in body.find_all("p", recursive=False):
        links = links_in(p)
        text = _text(p)
        if text:
            rich.append({"kind": "li", "text": text, "aid": p.get("data-aid"), "links": links, "notes": []})
    return {"title": title, "author": None, "author_role": None, "number": int(number) if number and number.isdigit() else None,
            "blocks": [(b["kind"], b["text"]) for b in rich], "rich": rich}


def chapter_summary(body_html: str) -> str | None:
    """The italic summary above a scripture chapter."""
    soup = BeautifulSoup(body_html, "html.parser")
    return _first(soup, "p.study-summary")
