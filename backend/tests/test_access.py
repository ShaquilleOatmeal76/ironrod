"""Access requests from the public landing page."""

from fastapi.testclient import TestClient

from app import turnstile
from app.routers import access
from tests.test_library import client  # noqa: F401

SITE = "https://theironrodproject.com"


def anon(client):
    from app.main import app
    return TestClient(app, headers={"x-ironrod": "1", "origin": SITE})


def test_request_approve_and_join(client, monkeypatch):
    c = anon(client)
    pre = c.options("/api/access-requests", headers={"access-control-request-method": "POST"})
    assert pre.status_code == 204 and pre.headers["access-control-allow-origin"] == SITE
    r = c.post("/api/access-requests", json={"name": "  Sam   Smith ", "contact": "sam@example.com",
                                              "relation": "cousin", "message": "Hi!"})
    assert r.status_code == 202 and r.headers["access-control-allow-origin"] == SITE
    # same person again: no duplicate
    c.post("/api/access-requests", json={"name": "Sam", "contact": "SAM@example.com"})
    # not signed in: can't list
    assert c.get("/api/access-requests").status_code == 401
    pending = client.get("/api/access-requests").json()
    assert [p["name"] for p in pending] == ["Sam Smith"]
    assert client.get("/api/access-requests/count").json() == {"pending": 1}
    rid = pending[0]["id"]
    hid = client.get("/api/people").json()[0]["id"]
    a = client.post(f"/api/access-requests/{rid}/approve", json={"household_id": hid})
    assert a.status_code == 200 and a.json()["path"].startswith("/join/")
    assert client.post(f"/api/access-requests/{rid}/approve", json={"household_id": hid}).status_code == 409
    info = c.get(f"/api/join/{a.json()['path'].split('/')[-1]}")
    assert info.status_code == 200
    assert client.get("/api/access-requests/count").json() == {"pending": 0}
    assert [p["id"] for p in client.get("/api/access-requests?status=approved").json()] == [rid]
    assert client.delete(f"/api/access-requests/{rid}").status_code == 204
    assert client.get("/api/access-requests?status=approved").json() == []


def test_request_guards(client, monkeypatch):
    c = anon(client)
    # other websites get no CORS permission
    r = TestClient(c.app, headers={"x-ironrod": "1", "origin": "https://evil.example"}).post(
        "/api/access-requests", json={"name": "X", "contact": "x@example.com"})
    assert "access-control-allow-origin" not in r.headers
    # honeypot: pretends to work, saves nothing
    before = client.get("/api/access-requests").json()
    assert c.post("/api/access-requests", json={"name": "Bot", "contact": "b@b.bb", "website": "spam"}).status_code == 202
    assert client.get("/api/access-requests").json() == before
    # Turnstile on: a bad token is refused, and the error is readable by the site
    monkeypatch.setattr(turnstile, "SECRET", "x")
    monkeypatch.setattr(turnstile, "verify", lambda t, ip: t == "good")
    r = c.post("/api/access-requests", json={"name": "Ann", "contact": "ann@example.com"})
    assert r.status_code == 400 and r.headers["access-control-allow-origin"] == SITE
    # per-address limit
    for i in range(5):
        r = c.post("/api/access-requests", json={"name": f"P{i}", "contact": f"p{i}@example.com", "turnstile": "good"})
    assert r.status_code == 429
    # decline
    rid = client.get("/api/access-requests").json()[0]["id"]
    assert client.post(f"/api/access-requests/{rid}/decline").status_code == 200
    assert rid in [p["id"] for p in client.get("/api/access-requests?status=declined").json()]
