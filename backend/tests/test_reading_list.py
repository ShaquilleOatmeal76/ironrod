"""Read this week: a personal list, with a Later pile and paste-a-link imports."""

from fastapi.testclient import TestClient

from app.importers import sources
from app.routers import reading_list
from tests.test_library import client  # noqa: F401

TALK_URI = "/general-conference/2000/10/come-and-see"
TALK_BODY = (f'<article data-uri="{TALK_URI}"><header><h1>“Come and See”</h1>'
             '<p class="author-name">By Elder Alexander B. Morrison</p></header>'
             '<div class="body-block"><p data-aid="1" id="p1">Come seeking to know Him.</p></div></article>')


def _doc(conn, title="A Talk"):
    cid = sources._collection(conn, "conference", "conference/2024/10", "October 2024 General Conference", "2024-10")
    return sources.save_doc(conn, cid, f"/general-conference/2024/10/{title.lower().replace(' ', '-')}",
                            "https://x", {"title": title, "author": "Someone", "date_label": "October 2024",
                                          "blocks": [("p", "Text.")]}, 1)


def test_week_later_and_done(client):
    conn = client.app.state.conn
    a, b = _doc(conn, "Talk A"), _doc(conn, "Talk B")
    mon = "2027-01-04"   # a Monday; the person's own date is sent by the app
    r = client.post("/api/reading-list", json={"doc_id": a, "today": "2027-01-06"})
    assert r.status_code == 201 and r.json()["week"] == "this" and r.json()["subtitle"] == "Someone · October 2024"
    client.post("/api/reading-list", json={"doc_id": b, "today": "2027-01-06", "later": True})
    ch = client.post("/api/reading-list", json={"href": "/read/bofm/alma/32", "today": "2027-01-06"}).json()
    assert ch["title"] == "Alma 32" and ch["href"] == "/read/bofm/alma/32"
    lst = client.get("/api/reading-list?today=2027-01-06").json()
    assert lst["week_start"] == mon
    assert [i["title"] for i in lst["this_week"]] == ["Talk A", "Alma 32"]
    assert [i["title"] for i in lst["later"]] == ["Talk B"]
    # read one
    item = lst["this_week"][0]
    assert client.patch(f"/api/reading-list/{item['id']}", json={"done": True, "today": "2027-01-06"}).json()["done"]
    assert client.get(f"/api/reading-list/doc/{a}?today=2027-01-06").json()["item"]["done"]
    lst = client.get("/api/reading-list?today=2027-01-06").json()
    assert [i["title"] for i in lst["done"]] == ["Talk A"]
    # next week starts clean: the unread chapter moves to Later, done items drop off
    nxt = client.get("/api/reading-list?today=2027-01-12").json()
    assert nxt["this_week"] == [] and nxt["done"] == []
    assert sorted(i["title"] for i in nxt["later"]) == ["Alma 32", "Talk B"]
    # pull one back into this week; adding it again doesn't duplicate
    later_b = next(i for i in nxt["later"] if i["title"] == "Talk B")
    assert client.patch(f"/api/reading-list/{later_b['id']}", json={"week": "this", "today": "2027-01-12"}).json()["week"] == "this"
    client.post("/api/reading-list", json={"doc_id": b, "today": "2027-01-12"})
    nxt = client.get("/api/reading-list?today=2027-01-12").json()
    assert [i["title"] for i in nxt["this_week"]] == ["Talk B"]
    # remove
    assert client.delete(f"/api/reading-list/{later_b['id']}").status_code == 204
    assert all(i["title"] != "Talk B" for i in client.get("/api/reading-list?today=2027-01-12").json()["later"])


def test_private_to_each_person(client):
    from app.main import app
    other = TestClient(app, headers={"x-ironrod": "1"})
    assert other.get("/api/reading-list").status_code == 401
    items = client.get("/api/reading-list?today=2027-01-06").json()["this_week"]
    if items:
        assert other.delete(f"/api/reading-list/{items[0]['id']}").status_code == 401


def test_paste_a_link_imports_it(client, monkeypatch):
    calls = []

    def fake(uri, listing=False):
        calls.append(uri)
        return {"meta": {"title": "x"}, "content": {"body": TALK_BODY, "footnotes": {}}} if uri == TALK_URI else None
    monkeypatch.setattr(sources, "_church", fake)
    link = f"https://www.churchofjesuschrist.org/study{TALK_URI}?lang=eng"
    r = client.post("/api/reading-list", json={"url": link, "today": "2027-01-06"})
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["title"] == "“Come and See”" and item["kind"] == "conference"
    doc = client.get(f"/api/docs/{item['doc_id']}").json()
    assert doc["collection"] == "October 2000 General Conference" and doc["date_label"] == "October 2000"
    # pasting it again finds the imported talk instead of fetching it again
    client.post("/api/reading-list", json={"url": link, "today": "2027-01-06"})
    assert calls == [TALK_URI]
    # bad links get a helpful message
    assert client.post("/api/reading-list", json={"url": "https://example.com/x"}).status_code == 422
    assert "Couldn't find" in client.post("/api/reading-list", json={
        "url": "https://www.churchofjesuschrist.org/study/general-conference/2000/10/nope"}).json()["detail"]
    # a limit on new links per hour
    monkeypatch.setattr(reading_list, "IMPORTS_PER_HOUR", 0)
    assert client.post("/api/reading-list", json={"url": link}).status_code == 429
