"""Phase 2 tests: references, highlights, notes (incl. sanitizing), links."""

import pytest

from tests.test_library import client  # noqa: F401  (shared fixture)


def vid(client, ref):
    return client.get("/api/refs/resolve", params={"q": ref}).json()["start_verse_id"]


@pytest.mark.parametrize("text,label", [
    ("alma 32:21", "Alma 32:21"),
    ("Alma 32:21-28", "Alma 32:21–28"),
    ("1 Ne. 3:7", "1 Nephi 3:7"),
    ("1ne 3:7", "1 Nephi 3:7"),
    ("D&C 4:2", "D&C 4:2"),
    ("dc 121:7-8", "D&C 121:7–8"),
    ("Heb 11:1", "Hebrews 11:1"),
    ("moroni 10", "Moroni 10"),
    ("JS-H 1:17", "Joseph Smith—History 1:17"),
])
def test_resolve(client, text, label):
    r = client.get("/api/refs/resolve", params={"q": text})
    assert r.status_code == 200, text
    assert r.json()["label"] == label


@pytest.mark.parametrize("text", ["", "alma", "alma 99:1", "alma 32:999", "nonsense 3:4"])
def test_resolve_rejects(client, text):
    assert client.get("/api/refs/resolve", params={"q": text}).status_code == 404


def test_suggest_books(client):
    titles = [b["title"] for b in client.get("/api/refs/suggest", params={"q": "mo"}).json()["books"]]
    assert "Mosiah" in titles and "Moroni" in titles


def test_highlight_toggle(client):
    labels = client.get("/api/highlight-labels").json()["labels"]
    by = {lab["name"]: lab for lab in labels}
    assert [lab["name"] for lab in labels][:4] == ["Promise", "Christ", "Doctrine", "Question"] and len(labels) == 8
    assert [lab["key"] for lab in labels] == list("12345678")
    v = vid(client, "Alma 32:21")
    assert client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v,
                                               "label_id": by["Promise"]["id"]}).status_code == 200
    ann = client.get("/api/annotations/bofm/alma/32").json()
    assert ann["21"]["highlight"] == by["Promise"]["id"]
    # older app versions still send a color name
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "color": "christ"})
    assert client.get(f"/api/verses/{v}").json()["highlight"] == by["Christ"]["id"]
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": None})
    assert client.get(f"/api/verses/{v}").json()["highlight"] is None
    assert client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "color": "red"}).status_code == 422
    assert client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": 999999}).status_code == 422


def test_highlight_ranges_trim_instead_of_wipe(client):
    labs = {lab["name"]: lab["id"] for lab in client.get("/api/highlight-labels").json()["labels"]}
    a, e = vid(client, "Alma 32:26"), vid(client, "Alma 32:30")
    client.put("/api/highlights", json={"start_verse_id": a, "end_verse_id": e, "label_id": labs["Doctrine"]})
    mid = vid(client, "Alma 32:28")
    client.put("/api/highlights", json={"start_verse_id": mid, "end_verse_id": mid, "label_id": labs["Favorite"]})
    ann = client.get("/api/annotations/bofm/alma/32").json()
    assert [ann[str(n)]["highlight"] for n in range(26, 31)] == [labs["Doctrine"]] * 2 + [labs["Favorite"]] + [labs["Doctrine"]] * 2
    client.put("/api/highlights", json={"start_verse_id": mid, "end_verse_id": mid, "label_id": None})
    ann = client.get("/api/annotations/bofm/alma/32").json()
    assert ann.get("28", {}).get("highlight") is None and ann["27"]["highlight"] == labs["Doctrine"]
    # a range detail lists the range
    assert client.get(f"/api/verses/{a}", params={"end": e}).json()["ref"]["label"] == "Alma 32:26–30"


def test_manage_labels(client):
    data = client.get("/api/highlight-labels").json()
    assert "amber" in data["palette"] and data["max"] == 9
    labs = data["labels"]
    # add a ninth, then a tenth is refused
    labs = client.post("/api/highlight-labels", json={"name": "Temple", "color": "brown"}).json()["labels"]
    assert labs[-1]["name"] == "Temple" and labs[-1]["key"] == "9"
    assert client.post("/api/highlight-labels", json={"name": "Too many", "color": "lime"}).status_code == 422
    assert client.post("/api/highlight-labels", json={"name": "x", "color": "neon"}).status_code == 422
    # rename + recolor keeps highlights pointing at it
    temple = labs[-1]["id"]
    v = vid(client, "D&C 109:1")
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": temple})
    labs = client.patch(f"/api/highlight-labels/{temple}", json={"name": "House of the Lord", "color": "lime"}).json()["labels"]
    t = next(lab for lab in labs if lab["id"] == temple)
    assert t["name"] == "House of the Lord" and t["color"] == "lime" and t["count"] == 1
    # reorder: keys follow the new order
    order = [temple] + [lab["id"] for lab in labs if lab["id"] != temple]
    labs = client.put("/api/highlight-labels/order", json={"ids": order}).json()["labels"]
    assert labs[0]["id"] == temple and labs[0]["key"] == "1"
    assert client.put("/api/highlight-labels/order", json={"ids": order[:3]}).status_code == 422
    # delete, moving its highlights to another label
    fav = next(lab["id"] for lab in labs if lab["name"] == "Favorite")
    labs = client.delete(f"/api/highlight-labels/{temple}", params={"move_to": fav}).json()["labels"]
    assert temple not in [lab["id"] for lab in labs] and len(labs) == 8
    assert client.get(f"/api/verses/{v}").json()["highlight"] == fav
    # delete without moving: its highlights go too
    labs = client.delete(f"/api/highlight-labels/{fav}").json()["labels"]
    assert client.get(f"/api/verses/{v}").json()["highlight"] is None
    assert [lab["key"] for lab in labs] == list("1234567")


def test_note_with_refs_and_tags(client):
    v = vid(client, "Alma 32:21")
    heb = client.get("/api/refs/resolve", params={"q": "Hebrews 11:1"}).json()
    html = (f'<p>Faith is hope in things <strong>not seen</strong>. Compare '
            f'<span data-type="verseRef" data-start="{heb["start_verse_id"]}" data-end="{heb["end_verse_id"]}" '
            f'data-label="Hebrews 11:1">Hebrews 11:1</span> '
            f'<span data-type="tag" data-id="Faith" data-label="faith">#faith</span></p>')
    r = client.post("/api/notes", json={"body_html": html, "start_verse_id": v, "end_verse_id": v})
    assert r.status_code == 201
    note = r.json()
    assert note["tags"] == ["faith"]
    assert note["mentions"][0]["label"] == "Hebrews 11:1"
    assert note["anchor"]["label"] == "Alma 32:21"

    # shows on its own verse, and as "mentions" on Hebrews 11:1
    assert any(n["id"] == note["id"] for n in client.get(f"/api/verses/{v}").json()["notes"])
    on_heb = client.get(f"/api/verses/{heb['start_verse_id']}").json()["notes"]
    assert [n["relation"] for n in on_heb if n["id"] == note["id"]] == ["mentions"]

    # searchable and filterable
    assert client.get("/api/notes", params={"q": "faith hope"}).json()[0]["id"] == note["id"]
    assert client.get("/api/notes", params={"tag": "faith"}).json()[0]["id"] == note["id"]
    assert {"name": "faith", "count": 1} in client.get("/api/tags").json()

    # edit, then delete
    r = client.patch(f"/api/notes/{note['id']}", json={"body_html": "<p>Edited</p>"})
    assert r.json()["text"] == "Edited" and r.json()["tags"] == []
    assert client.delete(f"/api/notes/{note['id']}").status_code == 204
    assert client.get("/api/notes", params={"q": "Edited"}).json() == []


def test_note_html_is_sanitized(client):
    evil = '<p>hi<script>alert(1)</script><img src=x onerror="alert(2)"><span data-type="tag" data-id="ok" onclick="x()">#ok</span></p>'
    note = client.post("/api/notes", json={"body_html": evil}).json()
    assert "<script" not in note["html"] and "onerror" not in note["html"]
    assert "<img" not in note["html"] and "onclick" not in note["html"]
    assert note["tags"] == ["ok"]
    client.delete(f"/api/notes/{note['id']}")


def test_empty_note_rejected(client):
    assert client.post("/api/notes", json={"body_html": "<p>  </p>"}).status_code == 422


def test_links_both_directions(client):
    v = vid(client, "Alma 32:21")
    r = client.post("/api/links", json={"from_start_verse_id": v, "from_end_verse_id": v,
                                        "to": "Ether 12:6", "label": "expands on"})
    assert r.status_code == 201
    link = r.json()
    assert link["other"]["label"] == "Ether 12:6"
    ether = link["other"]["start_verse_id"]
    back = client.get(f"/api/verses/{ether}").json()["links"]
    assert back[0]["other"]["label"] == "Alma 32:21" and back[0]["label"] == "expands on"
    assert client.get("/api/annotations/bofm/alma/32").json()["21"]["links"] == 1
    assert client.delete(f"/api/links/{link['id']}").status_code == 204
    assert client.post("/api/links", json={"from_start_verse_id": v, "from_end_verse_id": v,
                                           "to": "not a ref"}).status_code == 422


def test_highlights_page(client):
    labs = {lab["name"]: lab["id"] for lab in client.get("/api/highlight-labels").json()["labels"]}
    put = lambda ref, lab: client.put("/api/highlights", json={  # noqa: E731
        "start_verse_id": vid(client, ref), "end_verse_id": vid(client, ref), "label_id": labs[lab]})
    put("Moroni 10:32", "Christ")
    put("1 Nephi 3:7", "Promise")
    put("Moroni 10:4", "Promise")
    put("Genesis 1:1", "Doctrine")

    r = client.get("/api/highlights", params={"label_id": labs["Promise"]}).json()
    refs_ = [i["ref"]["label"] for i in r["items"]]
    assert "1 Nephi 3:7" in refs_ and "Moroni 10:4" in refs_ and "Moroni 10:32" not in refs_
    assert refs_.index("1 Nephi 3:7") < refs_.index("Moroni 10:4")          # scripture order
    vols = {v["slug"]: v["count"] for v in r["facets"]["volumes"]}
    assert vols.get("bofm", 0) >= 2 and "ot" not in vols or vols.get("ot", 0) == 0

    bom = client.get("/api/highlights", params={"volume": "bofm", "book": "moro"}).json()
    assert {i["ref"]["label"] for i in bom["items"]} >= {"Moroni 10:4", "Moroni 10:32"}
    assert all(i["book_title"] == "Moroni" for i in bom["items"])

    words = client.get("/api/highlights", params={"q": "beginning"}).json()
    assert [i["ref"]["label"] for i in words["items"]] == ["Genesis 1:1"]

    recent = client.get("/api/highlights", params={"sort": "recent", "limit": 1}).json()
    assert recent["items"][0]["ref"]["label"] == "Genesis 1:1" and recent["next"] == 1
    talks = client.get("/api/highlights", params={"source": "talks"}).json()
    assert all(i["kind"] == "para" for i in talks["items"])


def test_passage_for_peek(client):
    a = client.get("/api/refs/resolve", params={"q": "Alma 32:21"}).json()["start_verse_id"]
    labels = client.get("/api/highlight-labels").json()["labels"]
    client.put("/api/highlights", json={"start_verse_id": a + 1, "end_verse_id": a + 1, "label_id": labels[1]["id"]})
    p = client.get("/api/passage", params={"start": a, "end": a + 2}).json()
    assert [v["number"] for v in p["verses"]] == [21, 22, 23] and p["ref"]["label"] == "Alma 32:21–23"
    assert [v["highlight"] for v in p["verses"]] == [None, labels[1]["id"], None]
    assert "faith is not to have a perfect knowledge" in p["verses"][0]["text"] and not p["truncated"]
    one = client.get("/api/passage", params={"start": a}).json()
    assert len(one["verses"]) == 1
    long = client.get("/api/passage", params={"start": 1, "end": 1000}).json()
    assert len(long["verses"]) == 200 and long["truncated"]
    assert client.get("/api/passage", params={"start": a + 5, "end": a}).status_code in (400, 422)


def test_word_highlights(client):
    v = client.get("/api/refs/resolve", params={"q": "Alma 32:21"}).json()["start_verse_id"]
    text = client.get("/api/passage", params={"start": v}).json()["verses"][0]["text"]
    labels = client.get("/api/highlight-labels").json()["labels"]
    a, b = labels[0]["id"], labels[2]["id"]
    i = text.index("faith is not")
    phrase = "faith is not to have a perfect knowledge of things"
    ok = client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": a,
                                             "start_offset": i, "end_offset": i + len(phrase)})
    assert ok.status_code == 200
    ann = client.get("/api/annotations/bofm/alma/32").json()["21"]
    assert ann["highlight"] is None and ann["marks"] == [{"id": ann["marks"][0]["id"], "label_id": a, "from": i, "to": i + len(phrase)}]
    # the highlights page shows the words
    item = next(x for x in client.get("/api/highlights").json()["items"] if x["kind"] == "verse" and x["words"])
    assert item["words"] == phrase and item["ref"]["label"] == "Alma 32:21"
    # an overlapping word highlight replaces it; a separate one sits beside it
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": b, "start_offset": i + 6, "end_offset": i + 12})
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": a, "start_offset": 0, "end_offset": 3})
    marks = client.get("/api/annotations/bofm/alma/32").json()["21"]["marks"]
    assert sorted((m["from"], m["label_id"]) for m in marks) == [(0, a), (i + 6, b)]
    # across two verses: cut per verse
    client.put("/api/highlights", json={"start_verse_id": v + 1, "end_verse_id": v + 2, "label_id": a, "start_offset": 10, "end_offset": 5})
    ann = client.get("/api/annotations/bofm/alma/32").json()
    assert ann["22"]["marks"][0]["from"] <= 10 and ann["23"]["marks"][0]["from"] == 0 and ann["23"]["marks"][0]["to"] >= 5
    # a selection ending at the very start of the next verse stops at the end of this one
    client.put("/api/highlights", json={"start_verse_id": v + 5, "end_verse_id": v + 6, "label_id": a, "start_offset": 4, "end_offset": 0})
    ann = client.get("/api/annotations/bofm/alma/32").json()
    assert "marks" in ann["26"] and "marks" not in ann.get("27", {})
    # selecting a whole verse exactly is an ordinary whole-verse highlight
    whole = client.get("/api/passage", params={"start": v + 10}).json()["verses"][0]["text"]
    client.put("/api/highlights", json={"start_verse_id": v + 10, "end_verse_id": v + 10, "label_id": b, "start_offset": 0, "end_offset": len(whole)})
    assert client.get("/api/annotations/bofm/alma/32").json()["31"]["highlight"] == b
    # a selection that starts and ends mid-word takes the whole words
    client.put("/api/highlights", json={"start_verse_id": v + 3, "end_verse_id": v + 3, "label_id": a, "start_offset": 6, "end_offset": 9})
    t24 = client.get("/api/passage", params={"start": v + 3}).json()["verses"][0]["text"]
    m = client.get("/api/annotations/bofm/alma/32").json()["24"]["marks"][0]
    assert t24[m["from"]:m["to"]] == "now, "     # offsets 6–9 were "w, " -> the whole word "now"

    # bad positions
    assert client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": a, "start_offset": 5, "end_offset": 5}).status_code == 422
    assert client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": a, "start_offset": 0, "end_offset": 9999}).status_code == 422
    # whole-verse highlighting (or clearing) a verse replaces its word highlights
    client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "label_id": b})
    ann = client.get("/api/annotations/bofm/alma/32").json()["21"]
    assert ann["highlight"] == b and "marks" not in ann
    # clearing just the words in a verse leaves a whole-verse highlight alone
    client.put("/api/highlights", json={"start_verse_id": v + 1, "end_verse_id": v + 1, "label_id": b})
    client.put("/api/highlights", json={"start_verse_id": v + 2, "end_verse_id": v + 2, "label_id": b})
    assert client.delete("/api/highlights/words", params={"start": v + 1, "end": v + 2}).json()["removed"] == 0
    client.put("/api/highlights", json={"start_verse_id": v + 5, "end_verse_id": v + 5, "label_id": a, "start_offset": 1, "end_offset": 4})
    assert client.delete("/api/highlights/words", params={"start": v + 5}).json()["removed"] == 2   # this one + the earlier one in verse 26
    assert "marks" not in client.get("/api/annotations/bofm/alma/32").json().get("26", {})
