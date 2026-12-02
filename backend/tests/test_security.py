"""Sign-in hardening: two-factor, throttling, devices, headers, tunnel rules."""

import time

import pytest
from fastapi.testclient import TestClient

from app import netinfo, security, throttle
from tests.test_library import client  # noqa: F401

PW = "correct horse battery"


def fresh(app, **headers):
    return TestClient(app, headers={"x-ironrod": "1", **headers})


@pytest.fixture(autouse=True)
def _reset_throttle():
    throttle.reset_all()
    yield
    throttle.reset_all()


@pytest.fixture(scope="module")
def ellie(client):
    """A separate person for these tests, so the shared admin session isn't disturbed."""
    me = client.get("/api/me").json()
    inv = client.post("/api/invites", json={"household_id": me["household_id"]}).json()
    c = fresh(client.app)
    assert c.post(f"/api/join/{inv['token']}", json={"username": "ellie", "display_name": "Ellie",
                                                     "password": PW}).status_code == 200
    assert c.post("/api/auth/login", json={"username": "ellie", "password": PW}).json()["ok"]
    return c


def code_after(secret, step_offset=0):
    return security.totp_now(secret, time.time() + step_offset * security.TOTP_STEP)


def test_totp_matches_rfc6238():
    import base64
    secret = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
    assert security.totp_now(secret, 59) == "287082"
    assert security.totp_now(secret, 1111111109) == "081804"
    step = security.verify_totp(secret, "081804", None, at=1111111109)
    assert step is not None
    assert security.verify_totp(secret, "081804", step, at=1111111109) is None   # can't reuse a code


def test_two_factor_end_to_end(client, ellie):
    app = client.app
    assert ellie.post("/api/me/2fa/setup", json={"password": "nope nope nope"}).status_code == 403
    setup = ellie.post("/api/me/2fa/setup", json={"password": PW}).json()
    assert setup["uri"].startswith("otpauth://totp/Iron%20Rod:ellie?secret=")
    assert ellie.post("/api/me/2fa/enable", json={"code": "000000"}).status_code == 422
    done = ellie.post("/api/me/2fa/enable", json={"code": code_after(setup["secret"])}).json()
    codes = done["recovery_codes"]
    assert done["enabled"] and len(codes) == 10
    me = ellie.get("/api/me").json()
    assert me["two_factor"] == {"enabled": True, "recovery_left": 10}

    # password alone is no longer enough
    other = fresh(app)
    r = other.post("/api/auth/login", json={"username": "ellie", "password": PW}).json()
    assert r == {"ok": False, "two_factor": True, "ticket": r["ticket"]}
    assert other.get("/api/me").status_code == 401
    assert other.post("/api/auth/login/verify", json={"ticket": r["ticket"], "code": "123456"}).status_code == 401
    assert other.post("/api/auth/login/verify", json={"ticket": r["ticket"], "code": code_after(setup["secret"], 1)}).json()["ok"]
    assert other.get("/api/me").json()["username"] == "ellie"

    # a recovery code works once
    third = fresh(app)
    t = third.post("/api/auth/login", json={"username": "ellie", "password": PW}).json()["ticket"]
    assert third.post("/api/auth/login/verify", json={"ticket": t, "code": codes[0].upper()}).json()["ok"]
    fourth = fresh(app)
    t = fourth.post("/api/auth/login", json={"username": "ellie", "password": PW}).json()["ticket"]
    assert fourth.post("/api/auth/login/verify", json={"ticket": t, "code": codes[0]}).status_code == 401
    assert ellie.get("/api/me").json()["two_factor"]["recovery_left"] == 9

    # a bad ticket or a guessed one gets nowhere
    assert fresh(app).post("/api/auth/login/verify", json={"ticket": "made-up", "code": "123456"}).status_code == 401

    # devices: four sessions, end one, then all others
    devs = ellie.get("/api/me/sessions").json()
    assert sum(d["current"] for d in devs) == 1 and len(devs) >= 3
    victim = next(d for d in devs if not d["current"])
    assert ellie.delete(f"/api/me/sessions/{victim['id']}").status_code == 204
    assert ellie.post("/api/me/sessions/sign-out-others").json()["signed_out"] >= 1
    assert other.get("/api/me").status_code == 401 and third.get("/api/me").status_code == 401
    assert [d["current"] for d in ellie.get("/api/me/sessions").json()] == [True]

    # lost phone: the admin turns it off
    ids = {p["username"]: p["id"] for h in client.get("/api/people").json() for p in h["members"]}
    assert ellie.post(f"/api/admin/users/{ids['kade']}/reset-2fa").status_code == 403
    assert client.post(f"/api/admin/users/{ids['ellie']}/reset-2fa").json()["ok"]
    back = fresh(app)
    assert back.post("/api/auth/login", json={"username": "ellie", "password": PW}).json() == {"ok": True}


def test_two_factor_code_guessing_is_limited(client, ellie):
    app = client.app
    ellie = fresh(app)   # the admin reset above signed her out everywhere
    assert ellie.post("/api/auth/login", json={"username": "ellie", "password": PW}).json()["ok"]
    setup = ellie.post("/api/me/2fa/setup", json={"password": PW}).json()
    ellie.post("/api/me/2fa/enable", json={"code": code_after(setup["secret"])})
    c = fresh(app)
    t = c.post("/api/auth/login", json={"username": "ellie", "password": PW}).json()["ticket"]
    statuses = [c.post("/api/auth/login/verify", json={"ticket": t, "code": f"{i:06d}"}).status_code for i in range(5)]
    assert statuses == [401] * 5
    # the ticket is burned after 5 wrong codes, even with the right one now
    assert c.post("/api/auth/login/verify", json={"ticket": t, "code": code_after(setup["secret"], 1)}).status_code == 401
    # turn it back off for other tests
    ids = {p["username"]: p["id"] for h in client.get("/api/people").json() for p in h["members"]}
    client.post(f"/api/admin/users/{ids['ellie']}/reset-2fa")


def test_forged_forwarded_for_does_not_dodge_the_limit(client):
    app = client.app
    for i in range(5):
        r = fresh(app, **{"x-forwarded-for": f"10.0.0.{i}"}).post("/api/auth/login", json={"username": "kade", "password": "wrong guess!!"})
        assert r.status_code == 401
    # a new fake address doesn't help: the header isn't trusted without a proxy configured
    r = fresh(app, **{"x-forwarded-for": "10.9.9.9"}).post("/api/auth/login", json={"username": "kade", "password": PW})
    assert r.status_code == 429


def test_many_accounts_from_one_address_is_limited(client):
    app = client.app
    for i in range(20):
        fresh(app).post("/api/auth/login", json={"username": f"nobody{i}", "password": "wrong guess!!"})
    assert fresh(app).post("/api/auth/login", json={"username": "someone-else", "password": "x"}).status_code == 429


def test_behind_cloudflare(client, monkeypatch):
    app = client.app
    monkeypatch.setattr(netinfo, "TRUST", "cloudflare")
    # each real visitor is counted separately...
    for i in range(5):
        fresh(app, **{"cf-connecting-ip": "203.0.113.7"}).post("/api/auth/login", json={"username": "kade", "password": "bad guess!!!"})
    assert fresh(app, **{"cf-connecting-ip": "203.0.113.7"}).post(
        "/api/auth/login", json={"username": "kade", "password": PW}).status_code == 429
    ok = fresh(app, **{"cf-connecting-ip": "198.51.100.2", "x-forwarded-proto": "https"}).post(
        "/api/auth/login", json={"username": "kade", "password": PW})
    assert ok.status_code == 200
    # ...the cookie is HTTPS-only, and HSTS is on
    assert "secure" in ok.headers["set-cookie"].lower()
    assert "max-age" in ok.headers["strict-transport-security"]
    # nobody on the internet can claim a fresh install
    assert fresh(app, **{"cf-connecting-ip": "203.0.113.9"}).post(
        "/api/auth/setup", json={"username": "evil", "display_name": "x", "password": PW}).status_code == 403


def test_behind_tailscale_funnel(client, monkeypatch):
    app = client.app
    monkeypatch.setattr(netinfo, "TRUST", "tailscale")
    # a visitor can stuff in fake addresses, but tailscaled's own (right-most) one is what counts
    for i in range(5):
        fresh(app, **{"x-forwarded-for": f"1.1.1.{i}, 203.0.113.50"}).post(
            "/api/auth/login", json={"username": "kade", "password": "bad guess!!!"})
    assert fresh(app, **{"x-forwarded-for": "9.9.9.9, 203.0.113.50"}).post(
        "/api/auth/login", json={"username": "kade", "password": PW}).status_code == 429
    assert fresh(app, **{"x-forwarded-for": "198.51.100.3"}).post(
        "/api/auth/login", json={"username": "kade", "password": PW}).status_code == 200
    # Funnel visitors (no tailnet identity) can't run first-time setup; tailnet and home can reach it
    funnel = fresh(app, **{"x-forwarded-for": "203.0.113.9"})
    assert funnel.post("/api/auth/setup", json={"username": "evil", "display_name": "x", "password": PW}).status_code == 403
    tailnet = fresh(app, **{"x-forwarded-for": "100.64.0.5", "tailscale-user-login": "kade@example.com"})
    assert tailnet.post("/api/auth/setup", json={"username": "evil", "display_name": "x", "password": PW}).status_code == 409


def test_security_headers_and_hidden_docs(client):
    r = client.get("/api/health")
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    csp = r.headers["content-security-policy"]
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp and "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    # the API map isn't published (unknown paths fall through to the web app, never JSON)
    assert '"openapi"' not in client.get("/openapi.json").text
    assert "swagger" not in client.get("/docs").text.lower()
    assert "strict-transport-security" not in r.headers      # plain HTTP: no HSTS


def test_security_log(client, ellie, tmp_path, monkeypatch):
    from app import audit
    app = client.app
    # send this test's file log somewhere we can read it
    for h in list(audit._log.handlers):
        audit._log.removeHandler(h)
    monkeypatch.setenv("IRONROD_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(netinfo, "TRUST", "tailscale")

    secret_pw = "definitely-not-it-123"
    fresh(app, **{"x-forwarded-for": "203.0.113.77", "user-agent": "Mozilla/5.0 (iPhone) Safari/604.1"}).post(
        "/api/auth/login", json={"username": "kade", "password": secret_pw})
    fresh(app, **{"x-forwarded-for": "203.0.113.78"}).post("/api/auth/login", json={"username": "ghost", "password": "x"})

    log = client.get("/api/admin/security-log", params={"outcome": "problems"}).json()
    fails = [e for e in log["items"] if e["event"] == "login"]
    kade = next(e for e in fails if e["username"] == "kade")
    assert kade["outcome"] == "fail" and kade["detail"]["reason"] == "wrong password"
    assert kade["ip"] == "203.0.113.77" and kade["via"] == "internet" and kade["device"] == "Safari on iPhone"
    assert next(e for e in fails if e["username"] == "ghost")["detail"]["reason"] == "no such user"
    assert log["summary"]["failed_24h"] >= 2
    top = log["summary"]["addresses_failing_24h"]
    assert top and all(a["count"] >= 1 for a in top) and top == sorted(top, key=lambda a: -a["count"])

    # only admins see the whole log; everyone sees their own
    assert ellie.get("/api/admin/security-log").status_code in (401, 403)
    mine = client.get("/api/me/security-log").json()
    assert any(e["event"] == "login" and e["outcome"] == "fail" for e in mine)

    # the file log is JSON lines a SIEM can read, and never contains the password
    text = (tmp_path / "security.jsonl").read_text()
    lines = [__import__("json").loads(line) for line in text.splitlines()]
    assert any(line["event"] == "login" and line["outcome"] == "fail" and line["user"] == "kade" for line in lines)
    assert secret_pw not in text
    for h in list(audit._log.handlers):
        audit._log.removeHandler(h)


def test_many_requests_at_once_dont_trip_over_each_other(client):
    """Requests run on several threads; each must see the database consistently
    (a shared connection used to hand back empty rows -> random 'sign in')."""
    from concurrent.futures import ThreadPoolExecutor
    v = client.get("/api/refs/resolve", params={"q": "Alma 32:21"}).json()["start_verse_id"]
    labels = client.get("/api/highlight-labels").json()["labels"]

    def read(_):
        return client.get("/api/me").status_code

    def write(i):
        return client.put("/api/highlights", json={"start_verse_id": v, "end_verse_id": v,
                                                   "label_id": labels[i % 2]["id"]}).status_code

    with ThreadPoolExecutor(12) as ex:
        codes = list(ex.map(lambda i: read(i) if i % 3 else write(i), range(240)))
    assert set(codes) == {200}, {c: codes.count(c) for c in set(codes)}
