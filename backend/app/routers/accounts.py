"""Accounts: first-run setup, sign in/out, invites, households, groups, admin."""

import json
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import audit, netinfo, security, throttle
from app.deps import SESSION_COOKIE, current_session, get_conn, get_user_id, require_admin
from app.visibility import default_share, my_group_ids, person

router = APIRouter(prefix="/api", tags=["accounts"])

SESSION_DAYS = 60
INVITE_DAYS = 7
USERNAME = r"^[a-z0-9][a-z0-9._-]{1,31}$"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _ts(d: datetime) -> str:
    return d.strftime("%Y-%m-%d %H:%M:%S")


TICKET_SECONDS = 300
# Signed in with the right password, waiting for the two-factor code.
# ticket hash -> {user_id, expires, tries, journal_key}
_pending: dict[str, dict] = {}


# --- sessions --------------------------------------------------------------------
def _start_session(request: Request, response: Response, conn, user_id: int, password: str | None = None,
                   journal_key: bytes | None = None):
    token = security.new_token()
    th = security.token_hash(token)
    with conn:
        conn.execute("INSERT INTO sessions (token_hash, user_id, expires_at, user_agent, ip, last_seen)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     (th, user_id, _ts(_now() + timedelta(days=SESSION_DAYS)),
                      (request.headers.get("user-agent") or "")[:200], netinfo.client_ip(request), _ts(_now())))
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (_ts(_now()),))
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True,
                        samesite="lax", secure=netinfo.is_https(request), path="/")
    if journal_key:
        request.app.state.journal_keys[th] = journal_key
    elif password:
        _unlock_journal(request, conn, user_id, th, password)


def _unlock_journal(request: Request, conn, user_id: int, th: str, password: str):
    row = conn.execute("SELECT journal_salt, journal_key_pw FROM users WHERE id = ?", (user_id,)).fetchone()
    if row and row["journal_key_pw"]:
        key = security.unwrap_with_password(password, row["journal_salt"], row["journal_key_pw"])
        if key:
            request.app.state.journal_keys[th] = key


def _me(conn, user_id: int, request: Request, th: str | None = None) -> dict:
    u = conn.execute("SELECT u.*, h.name AS household FROM users u LEFT JOIN households h ON h.id = u.household_id"
                     " WHERE u.id = ?", (user_id,)).fetchone()
    groups = [dict(g) for g in conn.execute(
        "SELECT g.id, g.name FROM groups g JOIN group_members m ON m.group_id = g.id WHERE m.user_id = ? ORDER BY g.name",
        (user_id,))]
    return {**person(conn, user_id), "role": u["role"], "household_id": u["household_id"],
            "household": u["household"], "groups": groups, "guide_seen": bool(u["guide_seen"]),
            "default_share": default_share(conn, user_id),
            "prefs": _prefs(u["prefs"]),
            "two_factor": {"enabled": bool(u["totp_enabled"]),
                           "recovery_left": len(json.loads(u["totp_recovery"] or "[]")) if u["totp_enabled"] else 0},
            "journal": {"set_up": bool(u["journal_key_pw"]),
                        "unlocked": bool(th and th in request.app.state.journal_keys)}}


# --- status & first-run setup ------------------------------------------------------
@router.get("/auth/status")
def auth_status(request: Request, conn=Depends(get_conn)):
    setup_needed = conn.execute("SELECT COUNT(*) FROM users WHERE password_hash IS NOT NULL").fetchone()[0] == 0
    try:
        s = current_session(request, conn)
        return {"setup_needed": False, "signed_in": True, "me": _me(conn, s["user_id"], request, s["token_hash"])}
    except HTTPException:
        return {"setup_needed": setup_needed, "signed_in": False, "me": None}


class SetupIn(BaseModel):
    username: str = Field(pattern=USERNAME)
    display_name: str = Field(min_length=1, max_length=60)
    password: str
    household: str = Field("My household", min_length=1, max_length=60)


@router.post("/auth/setup")
def setup(body: SetupIn, request: Request, response: Response, conn=Depends(get_conn)):
    """First run only: make the existing user 1 (and all its data) the admin."""
    if netinfo.via_tunnel(request):
        # never let a stranger on the internet claim a fresh install
        audit.record(conn, request, "setup", "blocked", username=body.username)
        raise HTTPException(403, "Finish setting up Iron Rod from your home network or Tailscale first.")
    if conn.execute("SELECT COUNT(*) FROM users WHERE password_hash IS NOT NULL").fetchone()[0]:
        raise HTTPException(409, "Iron Rod is already set up. Sign in instead.")
    if problem := security.password_problem(body.password):
        raise HTTPException(422, problem)
    with conn:
        conn.execute("UPDATE households SET name = ? WHERE id = 1", (body.household.strip(),))
        conn.execute("UPDATE users SET username = ?, display_name = ?, password_hash = ?, role = 'admin',"
                     " household_id = 1, active = 1 WHERE id = 1",
                     (body.username.lower(), body.display_name.strip(), security.hash_password(body.password)))
    _start_session(request, response, conn, 1, body.password)
    audit.record(conn, request, "setup", user_id=1, username=body.username)
    return {"ok": True}


# --- sign in / out ---------------------------------------------------------------
class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, conn=Depends(get_conn)):
    ip = netinfo.client_ip(request)
    try:
        throttle.check_login(ip, body.username)
    except HTTPException:
        audit.record(conn, request, "login", "blocked", username=body.username, reason="too many tries")
        raise
    row = conn.execute("SELECT id, password_hash, active, totp_enabled, journal_salt, journal_key_pw"
                       " FROM users WHERE username = ?", (body.username.strip().lower(),)).fetchone()
    # verify_password still does the slow hash when the user doesn't exist, so
    # timing doesn't reveal which usernames are real
    if not security.verify_password(body.password, row["password_hash"] if row else None) or not row["active"]:
        throttle.fail_login(ip, body.username)
        reason = "no such user" if not row else ("wrong password" if row["active"] else "account deactivated")
        audit.record(conn, request, "login", "fail", user_id=row["id"] if row else None, username=body.username,
                     reason=reason)
        raise HTTPException(401, "Wrong username or password")
    throttle.clear_login(ip, body.username)
    if row["totp_enabled"]:
        key = None
        if row["journal_key_pw"]:
            key = security.unwrap_with_password(body.password, row["journal_salt"], row["journal_key_pw"])
        ticket = security.new_token()
        _expire_pending()
        _pending[security.token_hash(ticket)] = {"user_id": row["id"], "expires": time.time() + TICKET_SECONDS,
                                                 "tries": 0, "journal_key": key}
        audit.record(conn, request, "login", "ok", user_id=row["id"], username=body.username, step="password, waiting for code")
        return {"ok": False, "two_factor": True, "ticket": ticket}
    _start_session(request, response, conn, row["id"], body.password)
    audit.record(conn, request, "login", "ok", user_id=row["id"], username=body.username, two_factor=False)
    return {"ok": True}


def _expire_pending():
    now = time.time()
    for k in [k for k, v in _pending.items() if v["expires"] < now]:
        _pending.pop(k, None)


class SecondStepIn(BaseModel):
    ticket: str = Field(max_length=128)
    code: str = Field(max_length=32)


@router.post("/auth/login/verify")
def login_second_step(body: SecondStepIn, request: Request, response: Response, conn=Depends(get_conn)):
    """Step two: the 6-digit code from the authenticator app, or a recovery code."""
    _expire_pending()
    th = security.token_hash(body.ticket)
    p = _pending.get(th)
    if not p:
        audit.record(conn, request, "login_code", "fail", reason="expired or unknown ticket")
        raise HTTPException(401, "That took too long. Sign in again.")
    who = [("code", str(p["user_id"]))]
    try:
        throttle.check(who)
    except HTTPException:
        audit.record(conn, request, "login_code", "blocked", user_id=p["user_id"], reason="too many tries")
        raise
    method = check_second_factor(conn, p["user_id"], body.code)
    if not method:
        throttle.fail(who)
        p["tries"] += 1
        audit.record(conn, request, "login_code", "fail", user_id=p["user_id"], attempt=p["tries"])
        if p["tries"] >= 5:
            _pending.pop(th, None)
            raise HTTPException(401, "Too many wrong codes. Sign in again.")
        raise HTTPException(401, "That code didn't work. Check your authenticator app and try again.")
    _pending.pop(th, None)
    throttle.clear(who)
    _start_session(request, response, conn, p["user_id"], journal_key=p["journal_key"])
    audit.record(conn, request, "login_code", "ok", user_id=p["user_id"], method=method)
    return {"ok": True}


def check_second_factor(conn, user_id: int, code: str) -> str | None:
    """'app' for a current authenticator code (used once), 'recovery code' for an
    unused recovery code (used up), or None."""
    u = conn.execute("SELECT totp_secret, totp_last_step, totp_recovery FROM users WHERE id = ? AND totp_enabled = 1",
                     (user_id,)).fetchone()
    if not u:
        return None
    step = security.verify_totp(u["totp_secret"], code, u["totp_last_step"])
    if step is not None:
        with conn:
            conn.execute("UPDATE users SET totp_last_step = ? WHERE id = ?", (step, user_id))
        return "app"
    hashes = json.loads(u["totp_recovery"] or "[]")
    h = security.recovery_hash(code)
    if h in hashes:
        hashes.remove(h)
        with conn:
            conn.execute("UPDATE users SET totp_recovery = ? WHERE id = ?", (json.dumps(hashes), user_id))
        return "recovery code"
    return None


@router.post("/auth/logout")
def logout(request: Request, response: Response, conn=Depends(get_conn)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        th = security.token_hash(token)
        request.app.state.journal_keys.pop(th, None)
        row = conn.execute("SELECT user_id FROM sessions WHERE token_hash = ?", (th,)).fetchone()
        if row:
            audit.record(conn, request, "logout", user_id=row[0])
        with conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    return _me(conn, s["user_id"], request, s["token_hash"])


# --- personal settings (follow you to every device) ---------------------------------------
SIDEBAR_ITEMS = {"h:study", "h:mine", "h:family", "plans", "scriptures", "library", "split", "notes", "highlights", "journal",
                 "graph", "feed", "search", "guide", "security"}


class ReadingPrefs(BaseModel):
    size: int = Field(19, ge=14, le=30)              # px, scripture text
    leading: float = Field(1.7, ge=1.3, le=2.2)      # line spacing
    width: int = Field(720, ge=520, le=1100)          # px, reading column


class SidebarPrefs(BaseModel):
    order: list[str] = Field(default_factory=list, max_length=40)
    hidden: list[str] = Field(default_factory=list, max_length=40)
    volumes: list[str] = Field(default_factory=list, max_length=20)          # scripture volume slugs, in order
    hidden_volumes: list[str] = Field(default_factory=list, max_length=20)


class PrefsIn(BaseModel):
    reading: ReadingPrefs | None = None
    sidebar: SidebarPrefs | None = None


def _prefs(raw: str | None) -> dict:
    try:
        d = json.loads(raw) if raw else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


@router.patch("/me/prefs")
def update_prefs(body: PrefsIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    row = conn.execute("SELECT prefs FROM users WHERE id = ?", (s["user_id"],)).fetchone()
    prefs = _prefs(row["prefs"])
    if body.reading is not None:
        prefs["reading"] = body.reading.model_dump()
    if body.sidebar is not None:
        sb = body.sidebar
        prefs["sidebar"] = {"order": [i for i in sb.order if i in SIDEBAR_ITEMS],
                            "hidden": [i for i in sb.hidden if i in SIDEBAR_ITEMS and not i.startswith("h:")],
                            "volumes": [v[:40] for v in sb.volumes], "hidden_volumes": [v[:40] for v in sb.hidden_volumes]}
    with conn:
        conn.execute("UPDATE users SET prefs = ? WHERE id = ?", (json.dumps(prefs), s["user_id"]))
    return {"prefs": prefs}


class DefaultShareIn(BaseModel):
    everyone: bool = False
    household: bool = False
    group_ids: list[int] = Field(default_factory=list, max_length=50)


class ProfileIn(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=60)
    default_share: DefaultShareIn | None = None    # starting choice for new notes


@router.patch("/me")
def update_profile(body: ProfileIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    with conn:
        if body.display_name is not None:
            conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (body.display_name.strip(), s["user_id"]))
        if body.default_share is not None:
            d = body.default_share
            ids = sorted(set(d.group_ids))
            if ids and not set(ids) <= my_group_ids(conn, s["user_id"]):
                raise HTTPException(422, "You can only share with groups you're in")
            value = {"everyone": True, "household": False, "group_ids": []} if d.everyone else \
                {"everyone": False, "household": d.household, "group_ids": ids}
            conn.execute("UPDATE users SET default_share = ? WHERE id = ?", (json.dumps(value), s["user_id"]))
    return _me(conn, s["user_id"], request, s["token_hash"])


@router.post("/me/guide-seen")
def guide_seen(conn=Depends(get_conn), s=Depends(current_session)):
    with conn:
        conn.execute("UPDATE users SET guide_seen = 1 WHERE id = ?", (s["user_id"],))
    return {"ok": True}


class PasswordIn(BaseModel):
    current: str
    new: str


@router.post("/me/password")
def change_password(body: PasswordIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    u = conn.execute("SELECT password_hash, journal_salt, journal_key_pw FROM users WHERE id = ?", (s["user_id"],)).fetchone()
    if not security.verify_password(body.current, u["password_hash"]):
        audit.record(conn, request, "password_change", "fail", user_id=s["user_id"], username=s["username"],
                     reason="wrong current password")
        raise HTTPException(403, "Your current password is wrong")
    if problem := security.password_problem(body.new):
        raise HTTPException(422, problem)
    with conn:
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (security.hash_password(body.new), s["user_id"]))
        if u["journal_key_pw"]:
            key = security.unwrap_with_password(body.current, u["journal_salt"], u["journal_key_pw"])
            if key:
                conn.execute("UPDATE users SET journal_key_pw = ? WHERE id = ?",
                             (security.rewrap_for_password(body.new, u["journal_salt"], key), s["user_id"]))
        # sign out every other device
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (s["user_id"], s["token_hash"]))
    audit.record(conn, request, "password_change", user_id=s["user_id"], username=s["username"])
    return {"ok": True}


# --- people & households -------------------------------------------------------------
@router.get("/people")
def people(conn=Depends(get_conn), _=Depends(current_session)):
    """Everyone on this Iron Rod, grouped by household (for sharing groups)."""
    out = []
    for h in conn.execute("SELECT id, name FROM households ORDER BY id"):
        members = [{**person(conn, u["id"]), "role": u["role"], "active": bool(u["active"]),
                    "two_factor": bool(u["totp_enabled"])}
                   for u in conn.execute("SELECT id, role, active, totp_enabled FROM users WHERE household_id = ? AND password_hash IS NOT NULL"
                                         " ORDER BY role = 'admin' DESC, display_name", (h["id"],))]
        out.append({"id": h["id"], "name": h["name"], "members": members,
                    "empty": not conn.execute("SELECT 1 FROM users WHERE household_id = ?", (h["id"],)).fetchone()})
    return out


class HouseholdIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


def _household_name_taken(conn, name: str, except_id: int | None = None) -> bool:
    return conn.execute("SELECT 1 FROM households WHERE lower(name) = lower(?) AND id IS NOT ?",
                        (name, except_id)).fetchone() is not None


@router.post("/households", status_code=201)
def create_household(body: HouseholdIn, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    name = body.name.strip()
    if _household_name_taken(conn, name):
        raise HTTPException(409, "There's already a household with that name")
    with conn:
        cur = conn.execute("INSERT INTO households (name) VALUES (?)", (name,))
    audit.record(conn, request, "household_created", actor_id=admin["user_id"], username=admin["username"],
                 household_id=cur.lastrowid, name=name)
    return {"id": cur.lastrowid, "name": name}


@router.patch("/households/{hid}")
def rename_household(hid: int, body: HouseholdIn, request: Request, conn=Depends(get_conn),
                     admin=Depends(require_admin)):
    name = body.name.strip()
    if _household_name_taken(conn, name, hid):
        raise HTTPException(409, "There's already a household with that name")
    with conn:
        n = conn.execute("UPDATE households SET name = ? WHERE id = ?", (name, hid)).rowcount
    if not n:
        raise HTTPException(404, "Household not found")
    audit.record(conn, request, "household_renamed", actor_id=admin["user_id"], username=admin["username"],
                 household_id=hid, name=name)
    return {"id": hid, "name": name}


@router.delete("/households/{hid}", status_code=204)
def delete_household(hid: int, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    """Only an empty household can go: move everyone out first, so nobody's
    notes or sign-in are ever lost by accident."""
    h = conn.execute("SELECT name FROM households WHERE id = ?", (hid,)).fetchone()
    if not h:
        raise HTTPException(404, "Household not found")
    if conn.execute("SELECT 1 FROM users WHERE household_id = ?", (hid,)).fetchone():
        raise HTTPException(409, "Move everyone out of this household first (deactivated people count too)")
    with conn:
        conn.execute("DELETE FROM invites WHERE household_id = ?", (hid,))   # unused links for it stop working
        conn.execute("DELETE FROM households WHERE id = ?", (hid,))
    audit.record(conn, request, "household_deleted", actor_id=admin["user_id"], username=admin["username"],
                 household_id=hid, name=h["name"])


# --- invites -------------------------------------------------------------------------
class InviteIn(BaseModel):
    household_id: int
    max_uses: int = Field(5, ge=1, le=50)
    note: str | None = Field(None, max_length=80)


@router.post("/invites", status_code=201)
def create_invite(body: InviteIn, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    if not conn.execute("SELECT 1 FROM households WHERE id = ?", (body.household_id,)).fetchone():
        raise HTTPException(404, "Household not found")
    token = security.new_token()
    expires = _now() + timedelta(days=INVITE_DAYS)
    with conn:
        conn.execute("INSERT INTO invites (token_hash, household_id, created_by, expires_at, max_uses, note)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     (security.token_hash(token), body.household_id, admin["user_id"], _ts(expires), body.max_uses, body.note))
    audit.record(conn, request, "invite_created", actor_id=admin["user_id"], username=admin["username"],
                 household_id=body.household_id, max_uses=body.max_uses)
    # the token is only ever shown here, once
    return {"token": token, "path": f"/join/{token}", "expires_at": _ts(expires), "max_uses": body.max_uses}


@router.get("/invites")
def list_invites(conn=Depends(get_conn), _=Depends(require_admin)):
    return [dict(r) for r in conn.execute(
        "SELECT substr(i.token_hash, 1, 10) AS id, h.name AS household, i.expires_at, i.max_uses, i.uses, i.note"
        " FROM invites i JOIN households h ON h.id = i.household_id WHERE i.expires_at > ? AND i.uses < i.max_uses"
        " ORDER BY i.created_at DESC", (_ts(_now()),))]


@router.delete("/invites/{short_id}", status_code=204)
def revoke_invite(short_id: str, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    with conn:
        conn.execute("DELETE FROM invites WHERE substr(token_hash, 1, 10) = ?", (short_id,))
    audit.record(conn, request, "invite_revoked", actor_id=admin["user_id"], username=admin["username"])


def _valid_invite(conn, token: str):
    row = conn.execute("SELECT i.*, h.name AS household FROM invites i JOIN households h ON h.id = i.household_id"
                       " WHERE token_hash = ?", (security.token_hash(token),)).fetchone()
    if not row or row["expires_at"] < _ts(_now()) or row["uses"] >= row["max_uses"]:
        raise HTTPException(404, "This invite link has expired or was already used. Ask for a new one.")
    return row


@router.get("/join/{token}")
def invite_info(token: str, conn=Depends(get_conn)):
    row = _valid_invite(conn, token)
    return {"household": row["household"], "invited_by": person(conn, row["created_by"])["name"]}


class JoinIn(BaseModel):
    username: str = Field(pattern=USERNAME)
    display_name: str = Field(min_length=1, max_length=60)
    password: str


@router.post("/join/{token}")
def accept_invite(token: str, body: JoinIn, request: Request, response: Response, conn=Depends(get_conn)):
    row = _valid_invite(conn, token)
    if problem := security.password_problem(body.password):
        raise HTTPException(422, problem)
    if conn.execute("SELECT 1 FROM users WHERE username = ?", (body.username.lower(),)).fetchone():
        raise HTTPException(409, "That username is taken")
    with conn:
        cur = conn.execute(
            "INSERT INTO users (username, display_name, password_hash, household_id, role) VALUES (?, ?, ?, ?, 'member')",
            (body.username.lower(), body.display_name.strip(), security.hash_password(body.password), row["household_id"]))
        conn.execute("UPDATE invites SET uses = uses + 1 WHERE token_hash = ?", (row["token_hash"],))
    _start_session(request, response, conn, cur.lastrowid, body.password)
    audit.record(conn, request, "account_created", user_id=cur.lastrowid, username=body.username,
                 household_id=row["household_id"], invited_by=row["created_by"])
    return {"ok": True}


# --- admin: manage people ---------------------------------------------------------------
class AdminUserPatch(BaseModel):
    role: str | None = Field(None, pattern="^(admin|member)$")
    active: bool | None = None
    household_id: int | None = None


@router.patch("/admin/users/{uid}")
def admin_update_user(uid: int, body: AdminUserPatch, request: Request, conn=Depends(get_conn),
                      admin=Depends(require_admin)):
    if uid == admin["user_id"] and (body.role == "member" or body.active is False):
        raise HTTPException(422, "You can't remove your own admin access")
    before = conn.execute("SELECT u.username, h.name AS household FROM users u LEFT JOIN households h"
                          " ON h.id = u.household_id WHERE u.id = ?", (uid,)).fetchone()
    if not before:
        raise HTTPException(404, "Person not found")
    target = None
    if body.household_id:
        target = conn.execute("SELECT name FROM households WHERE id = ?", (body.household_id,)).fetchone()
        if not target:
            raise HTTPException(404, "Household not found")
    with conn:
        if body.role:
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (body.role, uid))
        if body.active is not None:
            conn.execute("UPDATE users SET active = ? WHERE id = ?", (int(body.active), uid))
            if not body.active:
                conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        if body.household_id:
            conn.execute("UPDATE users SET household_id = ? WHERE id = ?", (body.household_id, uid))
    detail = {k: v for k, v in body.model_dump().items() if v is not None}
    if body.household_id:
        detail["moved_from"] = before["household"]
        detail["moved_to"] = target["name"]
    audit.record(conn, request, "admin_update_user", user_id=uid, username=before["username"],
                 actor_id=admin["user_id"], **detail)
    return {"ok": True}


@router.post("/admin/users/{uid}/reset-password")
def admin_reset_password(uid: int, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    """Sets a one-time temporary password. Their private journal stays locked
    until they unlock it with their recovery key."""
    if uid == admin["user_id"]:
        raise HTTPException(422, "Change your own password from your account page")
    temp = security.new_recovery_key()[:17]
    with conn:
        n = conn.execute("UPDATE users SET password_hash = ?, journal_key_pw = NULL WHERE id = ?",
                         (security.hash_password(temp), uid)).rowcount
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    if not n:
        raise HTTPException(404, "Person not found")
    audit.record(conn, request, "admin_reset_password", user_id=uid, actor_id=admin["user_id"])
    return {"temporary_password": temp}


@router.post("/admin/users/{uid}/reset-2fa")
def admin_reset_two_factor(uid: int, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    """For a lost phone: turns two-factor off so they can sign in with just their password."""
    if uid == admin["user_id"]:
        raise HTTPException(422, "Turn off your own two-factor from your account page")
    with conn:
        n = conn.execute("UPDATE users SET totp_enabled = 0, totp_secret = NULL, totp_last_step = NULL,"
                         " totp_recovery = NULL WHERE id = ?", (uid,)).rowcount
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    if not n:
        raise HTTPException(404, "Person not found")
    audit.record(conn, request, "admin_reset_2fa", user_id=uid, actor_id=admin["user_id"])
    return {"ok": True}


# --- groups ---------------------------------------------------------------------------
class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    member_ids: list[int] = Field(default_factory=list, max_length=100)


def _group(conn, gid):
    g = conn.execute("SELECT * FROM groups WHERE id = ?", (gid,)).fetchone()
    if not g:
        raise HTTPException(404, "Group not found")
    members = [person(conn, r[0]) for r in conn.execute(
        "SELECT user_id FROM group_members WHERE group_id = ?", (gid,))]
    return {"id": g["id"], "name": g["name"], "created_by": g["created_by"], "members": members}


@router.get("/groups")
def my_groups(conn=Depends(get_conn), user_id=Depends(get_user_id)):
    return [_group(conn, r[0]) for r in conn.execute(
        "SELECT g.id FROM groups g JOIN group_members m ON m.group_id = g.id WHERE m.user_id = ? ORDER BY g.name",
        (user_id,))]


def _valid_members(conn, ids):
    ids = sorted(set(ids))
    if not ids:
        return []
    q = ",".join("?" * len(ids))
    found = {r[0] for r in conn.execute(f"SELECT id FROM users WHERE id IN ({q}) AND password_hash IS NOT NULL", ids)}
    if found != set(ids):
        raise HTTPException(422, "Unknown person in the group")
    return ids


@router.post("/groups", status_code=201)
def create_group(body: GroupIn, conn=Depends(get_conn), user_id=Depends(get_user_id)):
    members = set(_valid_members(conn, body.member_ids)) | {user_id}
    with conn:
        cur = conn.execute("INSERT INTO groups (name, created_by) VALUES (?, ?)", (body.name.strip(), user_id))
        conn.executemany("INSERT INTO group_members VALUES (?, ?)", [(cur.lastrowid, m) for m in members])
    return _group(conn, cur.lastrowid)


@router.put("/groups/{gid}")
def update_group(gid: int, body: GroupIn, conn=Depends(get_conn), s=Depends(current_session)):
    g = _group(conn, gid)
    if g["created_by"] != s["user_id"] and s["role"] != "admin":
        raise HTTPException(403, "Only the person who made this group can change it")
    members = set(_valid_members(conn, body.member_ids)) | {g["created_by"]}
    with conn:
        conn.execute("UPDATE groups SET name = ? WHERE id = ?", (body.name.strip(), gid))
        conn.execute("DELETE FROM group_members WHERE group_id = ?", (gid,))
        conn.executemany("INSERT INTO group_members VALUES (?, ?)", [(gid, m) for m in members])
    return _group(conn, gid)


@router.delete("/groups/{gid}", status_code=204)
def delete_group(gid: int, conn=Depends(get_conn), s=Depends(current_session)):
    g = _group(conn, gid)
    if g["created_by"] != s["user_id"] and s["role"] != "admin":
        raise HTTPException(403, "Only the person who made this group can delete it")
    with conn:
        # notes shared only with this group fall back to private, never to wider sharing
        affected = [r[0] for r in conn.execute("SELECT note_id FROM note_shares WHERE group_id = ?", (gid,))]
        conn.execute("DELETE FROM groups WHERE id = ?", (gid,))   # its note_shares go with it
        # a note shared only with this group is now private (never wider); keep the
        # old summary column in step
        for nid in affected:
            conn.execute("UPDATE notes SET visibility = 'private' WHERE id = ? AND share_everyone = 0 AND share_household = 0"
                         " AND NOT EXISTS (SELECT 1 FROM note_shares WHERE note_id = ?)", (nid, nid))
