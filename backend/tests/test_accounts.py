"""Accounts, sharing rules, feed, comments, reactions and the encrypted journal.

Three people:
  kade  - admin, household "Bigelows" (made by the shared fixture)
  sarah - joins the Bigelows by invite
  grandma - joins a second household, "Grandparents"
"""

import pytest
from fastapi.testclient import TestClient

from tests.test_library import client  # noqa: F401

PW = "correct horse battery"


def new_client(app):
    return TestClient(app, headers={"x-ironrod": "1"})


@pytest.fixture(scope="module")
def family(client):
    app = client.app
    me = client.get("/api/me").json()
    assert me["role"] == "admin" and me["household"] == "Bigelows"

    inv = client.post("/api/invites", json={"household_id": me["household_id"]}).json()
    sarah = new_client(app)
    assert sarah.get(f"/api/join/{inv['token']}").json()["household"] == "Bigelows"
    assert sarah.post(f"/api/join/{inv['token']}", json={"username": "sarah", "display_name": "Sarah Bigelow",
                                                         "password": PW}).status_code == 200

    gp = client.post("/api/households", json={"name": "Grandparents"}).json()
    inv2 = client.post("/api/invites", json={"household_id": gp["id"], "max_uses": 1}).json()
    grandma = new_client(app)
    assert grandma.post(f"/api/join/{inv2['token']}", json={"username": "grandma", "display_name": "Grandma B",
                                                            "password": PW}).status_code == 200
    # single-use invite is now spent
    assert new_client(app).get(f"/api/join/{inv2['token']}").status_code == 404
    ids = {p["username"]: p["id"] for h in client.get("/api/people").json() for p in h["members"]}
    return {"kade": client, "sarah": sarah, "grandma": grandma, "ids": ids}


def vid(c, ref):
    return c.get("/api/refs/resolve", params={"q": ref}).json()["start_verse_id"]


def test_must_sign_in(client):
    anon = new_client(client.app)
    assert anon.get("/api/volumes").status_code == 401
    assert anon.get("/api/notes").status_code == 401
    assert anon.get("/api/health").status_code == 200
    assert anon.get("/api/auth/status").json() == {"setup_needed": False, "signed_in": False, "me": None}
    # setup can't be run twice
    assert anon.post("/api/auth/setup", json={"username": "evil", "display_name": "x", "password": PW}).status_code == 409


def test_csrf_header_required(client):
    raw = TestClient(client.app)
    raw.cookies.update(client.cookies)
    assert raw.post("/api/notes", json={"body_html": "<p>x</p>"}).status_code == 403
    assert raw.get("/api/notes").status_code == 200   # reads are fine


def test_login_logout_and_throttle(family):
    c = new_client(family["kade"].app)
    assert c.post("/api/auth/login", json={"username": "sarah", "password": "nope nope nope"}).status_code == 401
    assert c.post("/api/auth/login", json={"username": "SARAH", "password": PW}).status_code == 200
    assert c.get("/api/me").json()["name"] == "Sarah Bigelow"
    c.post("/api/auth/logout")
    assert c.get("/api/me").status_code == 401
    t = new_client(family["kade"].app)
    for _ in range(5):
        t.post("/api/auth/login", json={"username": "ghost", "password": "wrong wrong wrong"})
    assert t.post("/api/auth/login", json={"username": "ghost", "password": "wrong wrong wrong"}).status_code == 429


def test_weak_password_and_taken_username(family):
    inv = family["kade"].post("/api/invites", json={"household_id": 1}).json()
    c = new_client(family["kade"].app)
    assert c.post(f"/api/join/{inv['token']}", json={"username": "kid", "display_name": "Kid", "password": "short"}).status_code == 422
    assert c.post(f"/api/join/{inv['token']}", json={"username": "sarah", "display_name": "x", "password": PW}).status_code == 409


def test_note_visibility_rules(family):
    k, s, g = family["kade"], family["sarah"], family["grandma"]
    v = vid(k, "Moroni 10:4")
    priv = k.post("/api/notes", json={"body_html": "<p>secret private thought</p>", "start_verse_id": v,
                                      "end_verse_id": v, "visibility": "private"}).json()
    house = k.post("/api/notes", json={"body_html": "<p>household seed thought</p>", "start_verse_id": v,
                                       "end_verse_id": v}).json()
    assert house["visibility"] == "household" and house["author"]["name"] == "Kade Bigelow"

    grp = k.post("/api/groups", json={"name": "Bigelow family", "member_ids": [family["ids"]["grandma"]]}).json()
    shared = k.post("/api/notes", json={"body_html": "<p>for grandma too</p>", "start_verse_id": v,
                                        "end_verse_id": v, "visibility": "selected", "group_ids": [grp["id"]]}).json()

    def seen(c):
        return {n["id"] for n in c.get(f"/api/verses/{v}").json()["notes"]}

    assert seen(k) >= {priv["id"], house["id"], shared["id"]}
    assert seen(s) >= {house["id"]} and priv["id"] not in seen(s) and shared["id"] not in seen(s)
    assert seen(g) == {shared["id"]}

    # the same rules hold for search, the notes list, tags and the graph
    assert not s.get("/api/search", params={"q": "secret private"}).json()["notes"]["items"]
    assert not g.get("/api/notes", params={"q": "household seed"}).json()
    assert {n["id"] for n in g.get("/api/notes").json()} == {shared["id"]}
    assert f"n:{priv['id']}" not in {n["id"] for n in s.get("/api/graph").json()["nodes"]}
    assert s.get("/api/annotations/bofm/moro/10").json()["4"]["notes"] == 1

    # can't share with a group you're not in; others can't edit your note
    assert s.post("/api/notes", json={"body_html": "<p>x</p>", "visibility": "selected",
                                      "group_ids": [grp["id"]]}).status_code == 422
    assert s.patch(f"/api/notes/{house['id']}", json={"body_html": "<p>hijack</p>"}).status_code == 404
    assert g.delete(f"/api/notes/{shared['id']}").status_code == 404

    # changing visibility later takes effect everywhere
    k.patch(f"/api/notes/{house['id']}", json={"visibility": "private"})
    assert house["id"] not in seen(s)
    # deleting the group drops its notes back to private, never wider
    assert k.delete(f"/api/groups/{grp['id']}").status_code == 204
    assert shared["id"] not in seen(g)
    assert k.get(f"/api/verses/{v}").json()["notes"][0]["visibility"] == "private"


def test_links_are_household_only(family):
    k, s, g = family["kade"], family["sarah"], family["grandma"]
    v = vid(k, "Ether 12:27")
    link = k.post("/api/links", json={"from_start_verse_id": v, "from_end_verse_id": v, "to": "2 Cor 12:9"}).json()
    assert [l["id"] for l in s.get(f"/api/verses/{v}").json()["links"]] == [link["id"]]
    assert g.get(f"/api/verses/{v}").json()["links"] == []
    assert s.delete(f"/api/links/{link['id']}").status_code == 404   # only the author can remove it


def test_highlights_and_plans_are_personal(family):
    k, s = family["kade"], family["sarah"]
    v = vid(k, "Alma 37:6")
    k.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v, "color": "promise"})
    assert s.get(f"/api/verses/{v}").json()["highlight"] is None
    s.post("/api/read-log", json={"volume": "bofm", "book": "alma", "chapter": 37, "today": "2026-12-01"})
    assert k.get("/api/read-log/bofm/alma/37", params={"today": "2026-12-01"}).json()["read_today"] is False


def test_feed_comments_reactions(family):
    k, s, g = family["kade"], family["sarah"], family["grandma"]
    v = vid(k, "Mosiah 2:17")
    note = s.post("/api/notes", json={"body_html": "<p>service is serving God</p>", "start_verse_id": v,
                                      "end_verse_id": v}).json()
    feed = k.get("/api/feed").json()["items"]
    assert any(i["verb"] == "note" and i["note"]["id"] == note["id"] for i in feed)
    assert not any(i.get("note", {}).get("id") == note["id"] for i in g.get("/api/feed").json()["items"])

    c = k.post(f"/api/notes/{note['id']}/comments", json={"body": "Love this one"}).json()
    assert s.get(f"/api/notes/{note['id']}/comments").json()[0]["body"] == "Love this one"
    assert g.post(f"/api/notes/{note['id']}/comments", json={"body": "can't see it"}).status_code == 404
    heart = "❤️"
    r = k.post(f"/api/notes/{note['id']}/reactions", json={"emoji": heart}).json()
    assert next(x for x in r if x["emoji"] == heart) == {"emoji": heart, "count": 1, "mine": True}
    r = k.post(f"/api/notes/{note['id']}/reactions", json={"emoji": heart}).json()
    assert next(x for x in r if x["emoji"] == heart)["count"] == 0
    assert any(i["verb"] == "comment" for i in s.get("/api/feed").json()["items"])
    # a note's author can remove comments on it
    assert s.delete(f"/api/comments/{c['id']}").status_code == 204


def test_milestone_in_feed(family):
    s, k = family["sarah"], family["kade"]
    for ch in range(1, 6):   # Abraham has 5 chapters
        s.post("/api/read-log", json={"volume": "pgp", "book": "abr", "chapter": ch, "today": "2026-12-02"})
    items = k.get("/api/feed").json()["items"]
    assert any(i["verb"] == "milestone" and "Abraham" in i["milestone"]["label"] for i in items)


def test_journal_is_encrypted_and_private(family):
    k = family["kade"]
    app = k.app
    assert k.get("/api/journal/2026-12-01").status_code == 423          # not set up -> locked
    assert k.post("/api/journal/setup", json={"password": "wrong password!"}).status_code == 403
    rec = k.post("/api/journal/setup", json={"password": PW}).json()["recovery_key"]
    assert len(rec.replace("-", "")) == 30

    body = '<p>Today I felt <strong>grateful</strong> for <span data-type="verseRef" data-start="1" data-end="1" data-label="Genesis 1:1">Genesis 1:1</span></p>'
    assert k.put("/api/journal/2026-12-01", json={"html": body}).json()["saved"] is True
    assert "grateful" in k.get("/api/journal/2026-12-01").json()["html"]
    assert k.get("/api/journal/days").json()["days"] == ["2026-12-01"]
    assert k.get("/api/journal/search", params={"q": "grateful"}).json()[0]["day"] == "2026-12-01"

    # on disk it's ciphertext, and it never reaches notes, search or the feed
    raw = app.state.conn.execute("SELECT ciphertext FROM journal_entries").fetchone()[0]
    assert b"grateful" not in raw
    assert not k.get("/api/search", params={"q": "grateful"}).json()["notes"]["items"]
    assert not any("grateful" in str(i) for i in k.get("/api/feed").json()["items"])
    # nobody else can read it
    assert family["sarah"].get("/api/journal/days").json()["days"] == []

    # a restart (or signing out) locks it; the password unlocks it again
    app.state.journal_keys.clear()
    assert k.get("/api/journal/2026-12-01").status_code == 423
    assert k.post("/api/journal/unlock", json={"password": PW}).status_code == 200
    assert "grateful" in k.get("/api/journal/2026-12-01").json()["html"]

    # changing the password keeps the journal readable
    assert k.post("/api/me/password", json={"current": PW, "new": "a brand new passphrase"}).status_code == 200
    app.state.journal_keys.clear()
    assert k.post("/api/journal/unlock", json={"password": "a brand new passphrase"}).status_code == 200
    k.post("/api/me/password", json={"current": "a brand new passphrase", "new": PW})

    # empty entry deletes the day
    assert k.put("/api/journal/2026-12-01", json={"html": "<p> </p>"}).json()["saved"] is False


def test_admin_reset_needs_recovery_key_for_journal(family):
    k, s = family["kade"], family["sarah"]
    rec = s.post("/api/journal/setup", json={"password": PW}).json()["recovery_key"]
    s.put("/api/journal/2026-12-03", json={"html": "<p>sarah private</p>"})
    temp = k.post(f"/api/admin/users/{family['ids']['sarah']}/reset-password").json()["temporary_password"]
    assert s.get("/api/me").status_code == 401                      # reset signs them out
    s2 = new_client(k.app)
    assert s2.post("/api/auth/login", json={"username": "sarah", "password": temp}).status_code == 200
    assert s2.get("/api/journal/2026-12-03").status_code == 423
    assert s2.post("/api/journal/unlock", json={"password": temp}).status_code == 409
    assert s2.post("/api/journal/unlock", json={"password": temp, "recovery_key": "AAAAA-AAAAA"}).status_code == 403
    assert s2.post("/api/journal/unlock", json={"password": temp, "recovery_key": rec.lower()}).status_code == 200
    assert "sarah private" in s2.get("/api/journal/2026-12-03").json()["html"]
    # the admin still can't read it
    assert k.get("/api/journal/days").json()["days"] == []


def test_only_admin_imports_and_manages(family):
    s = family["grandma"]
    assert s.post("/api/import", json={"kind": "cfm", "year": 2026}).status_code == 403
    assert s.post("/api/invites", json={"household_id": 1}).status_code == 403
    assert s.post("/api/households", json={"name": "x"}).status_code == 403


def test_guide_seen_flag(client):
    me = client.get("/api/me").json()
    client.post("/api/me/guide-seen")
    assert client.get("/api/me").json()["guide_seen"] is True
    assert "guide_seen" in me


def test_multi_audience_sharing_and_defaults(family):
    k = family["kade"]
    me = k.get("/api/me").json()
    inv0 = k.post("/api/invites", json={"household_id": me["household_id"]}).json()
    s = new_client(k.app)   # a fresh household member (earlier tests sign Sarah out)
    assert s.post(f"/api/join/{inv0['token']}", json={"username": "jenna", "display_name": "Jenna B",
                                                      "password": PW}).status_code == 200
    # someone in another household, signed in fresh for this test
    hh = k.post("/api/households", json={"name": "Cousins"}).json()
    inv = k.post("/api/invites", json={"household_id": hh["id"]}).json()
    g = new_client(k.app)
    assert g.post(f"/api/join/{inv['token']}", json={"username": "cousin", "display_name": "Cousin Al",
                                                     "password": PW}).status_code == 200
    ids = {p["username"]: p["id"] for h in k.get("/api/people").json() for p in h["members"]}
    v = vid(k, "Moroni 10:4")
    grp = k.post("/api/groups", json={"name": "Kade+Cousin", "member_ids": [ids["kade"], ids["cousin"]]}).json()

    def sees(c, note_id):
        r = c.get("/api/notes", params={"limit": 200})
        assert r.status_code == 200, r.text
        return any(n["id"] == note_id for n in r.json())

    # household + a group: Sarah (household) and Grandma (group) both see it
    both = k.post("/api/notes", json={"body_html": "<p>both audiences</p>", "start_verse_id": v, "end_verse_id": v,
                                      "share": {"household": True, "group_ids": [grp["id"]]}}).json()
    assert both["visibility"] == "mixed" and both["share"]["household"] and both["share"]["groups"][0]["id"] == grp["id"]
    assert sees(s, both["id"]) and sees(g, both["id"])

    # everyone: crosses households with no group needed
    ev = s.post("/api/notes", json={"body_html": "<p>for everyone</p>", "share": {"everyone": True, "household": True}}).json()
    assert ev["visibility"] == "everyone" and ev["share"] == {"everyone": True, "household": False, "groups": []}
    assert sees(g, ev["id"]) and sees(k, ev["id"])

    # nothing ticked = private
    priv = k.post("/api/notes", json={"body_html": "<p>mine</p>", "share": {}}).json()
    assert priv["visibility"] == "private" and not sees(s, priv["id"]) and not sees(g, priv["id"])

    # can't share with a group you're not in
    assert s.post("/api/notes", json={"body_html": "<p>x</p>", "share": {"group_ids": [grp["id"]]}}).status_code == 422

    # narrowing later takes effect right away
    k.patch(f"/api/notes/{both['id']}", json={"share": {"group_ids": [grp["id"]]}})
    assert not sees(s, both["id"]) and sees(g, both["id"])

    # defaults: new notes without a choice follow your default
    assert k.get("/api/me").json()["default_share"] == {"everyone": False, "household": True, "group_ids": []}
    me = k.patch("/api/me", json={"default_share": {"household": True, "group_ids": [grp["id"]]}}).json()
    assert me["default_share"] == {"everyone": False, "household": True, "group_ids": [grp["id"]]}
    d = k.post("/api/notes", json={"body_html": "<p>default applied</p>"}).json()
    assert d["share"]["household"] and [x["id"] for x in d["share"]["groups"]] == [grp["id"]]
    assert s.patch("/api/me", json={"default_share": {"group_ids": [grp["id"]]}}).status_code == 422

    # deleting the group: household+group note stays household; group-only notes go private, never wider
    k.delete(f"/api/groups/{grp['id']}")
    after = {n["id"]: n for n in k.get("/api/notes", params={"author": "me", "limit": 200}).json()}
    assert after[d["id"]]["visibility"] == "household"
    assert after[both["id"]]["visibility"] == "private" and not sees(g, both["id"])
    # and a group you've left drops out of your default
    assert k.get("/api/me").json()["default_share"]["group_ids"] == []
    k.patch("/api/me", json={"default_share": {"household": True}})

    # the feed follows the same rules
    feed_g = [i["note"]["id"] for i in g.get("/api/feed").json()["items"] if i["verb"] == "note"]
    assert ev["id"] in feed_g and priv["id"] not in feed_g


def test_personal_prefs(family):
    k = family["kade"]
    assert k.get("/api/me").json()["prefs"] == {}
    r = k.patch("/api/me/prefs", json={"reading": {"size": 22, "leading": 1.9, "width": 800}}).json()
    assert r["prefs"]["reading"] == {"size": 22, "leading": 1.9, "width": 800}
    assert k.patch("/api/me/prefs", json={"reading": {"size": 99}}).status_code == 422
    r = k.patch("/api/me/prefs", json={"sidebar": {"order": ["h:mine", "notes", "h:study", "plans", "evil"],
                                                    "hidden": ["graph", "h:mine", "nope"], "volumes": ["bofm", "ot"]}}).json()
    assert r["prefs"]["sidebar"]["order"] == ["h:mine", "notes", "h:study", "plans"]
    assert r["prefs"]["sidebar"]["hidden"] == ["graph"]
    me = k.get("/api/me").json()["prefs"]
    assert me["reading"]["size"] == 22 and me["sidebar"]["volumes"] == ["bofm", "ot"]


def test_admin_households_create_move_delete(client):
    from fastapi.testclient import TestClient
    PW = "correct horse battery"
    me = client.get("/api/me").json()
    home = me["household_id"]
    # create, with duplicate names refused
    h = client.post("/api/households", json={"name": "Hh Test Family"})
    assert h.status_code == 201
    hid = h.json()["id"]
    assert client.post("/api/households", json={"name": "hh test family"}).status_code == 409
    assert client.patch(f"/api/households/{hid}", json={"name": "Hh Renamed"}).status_code == 200
    # someone joins at home, writes a household note, then gets moved
    inv = client.post("/api/invites", json={"household_id": home}).json()
    mover = TestClient(client.app, headers={"x-ironrod": "1"})
    assert mover.post(f"/api/join/{inv['token']}", json={"username": "mover", "display_name": "Mo", "password": PW}).status_code == 200
    mid = mover.get("/api/me").json()["id"]
    v = client.get("/api/refs/resolve", params={"q": "Moroni 10:4"}).json()["start_verse_id"]
    nid = mover.post("/api/notes", json={"body_html": "<p>household thought</p>", "start_verse_id": v, "end_verse_id": v,
                                         "share": {"household": True}}).json()["id"]
    seen = lambda: nid in [n["id"] for n in client.get("/api/notes", params={"limit": 200}).json()]
    assert seen()                                                     # same household: visible
    assert client.patch(f"/api/admin/users/{mid}", json={"household_id": 99999}).status_code == 404
    assert client.patch(f"/api/admin/users/{mid}", json={"household_id": hid}).status_code == 200
    assert mover.get("/api/me").json()["household_id"] == hid          # still signed in, new household
    assert not seen()                                                 # no longer my household
    people = {p["id"]: p for p in client.get("/api/people").json()}
    assert [m["username"] for m in people[hid]["members"]] == ["mover"] and not people[hid]["empty"]
    log = client.get("/api/admin/security-log").json()["items"]
    moved = next(i for i in log if i["event"] == "admin_update_user")
    assert moved["detail"]["moved_to"] == "Hh Renamed" and moved["username"] == "mover"
    assert {"household_created", "household_renamed"} <= {i["event"] for i in log}
    # can't delete while someone's in it; members can't touch households
    assert client.delete(f"/api/households/{hid}").status_code == 409
    assert mover.post("/api/households", json={"name": "Mine"}).status_code == 403
    assert mover.delete(f"/api/households/{hid}").status_code == 403
    # move back, then the empty household can go (and its unused invite links with it)
    client.patch(f"/api/admin/users/{mid}", json={"household_id": home})
    stale = client.post("/api/invites", json={"household_id": hid}).json()
    assert client.get("/api/people").json()[-1]["empty"] is True
    assert client.delete(f"/api/households/{hid}").status_code == 204
    assert hid not in {p["id"] for p in client.get("/api/people").json()}
    assert client.get(f"/api/join/{stale['token']}").status_code == 404
    assert client.delete(f"/api/households/{hid}").status_code == 404
    # an admin can move themselves too
    h2 = client.post("/api/households", json={"name": "Temp"}).json()["id"]
    assert client.patch(f"/api/admin/users/{me['id']}", json={"household_id": h2}).status_code == 200
    client.patch(f"/api/admin/users/{me['id']}", json={"household_id": home})
    client.delete(f"/api/households/{h2}")
