"""Accounts: first-run setup, sign in/out, invites, households, groups, admin."""

import json
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import netinfo, security, throttle
from app.deps import SESSION_COOKIE, current_session, get_conn, get_user_id, require_admin
from app.visibility import person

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
            "two_factor": {"enabled": bool(u["totp_enabled"]),
                           "recovery_left": len(json.loads(u["totp_recovery"] or "[]")) if u["totp_enabled"] else 0},
            "journal": {"set_up": bool(u["journal_key_pw"]),
                        "unlocked": bool(th and th in request.app.state.journal_keys)}}


# --- status & first-run setup ------------------------------------------------------
@router.get("/auth/status")
def auth_status(request: Request, conn=Depends(get_conn)):
    setup_needed = conn.execute("SELECT COUNT(*) FROM users WHERE password_hash IS NOT NULL").fetchone()[0] == 0
    try:
        s = current_session(request)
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
    return {"ok": True}


# --- sign in / out ---------------------------------------------------------------
class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=256)


@router.post("/auth/login")
def login(body: LoginIn, request: Request, response: Response, conn=Depends(get_conn)):
    ip = netinfo.client_ip(request)
    throttle.check_login(ip, body.username)
    row = conn.execute("SELECT id, password_hash, active, totp_enabled, journal_salt, journal_key_pw"
                       " FROM users WHERE username = ?", (body.username.strip().lower(),)).fetchone()
    # verify_password still does the slow hash when the user doesn't exist, so
    # timing doesn't reveal which usernames are real
    if not security.verify_password(body.password, row["password_hash"] if row else None) or not row["active"]:
        throttle.fail_login(ip, body.username)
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
        return {"ok": False, "two_factor": True, "ticket": ticket}
    _start_session(request, response, conn, row["id"], body.password)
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
        raise HTTPException(401, "That took too long. Sign in again.")
    who = [("code", str(p["user_id"]))]
    throttle.check(who)
    if not check_second_factor(conn, p["user_id"], body.code):
        throttle.fail(who)
        p["tries"] += 1
        if p["tries"] >= 5:
            _pending.pop(th, None)
            raise HTTPException(401, "Too many wrong codes. Sign in again.")
        raise HTTPException(401, "That code didn't work. Check your authenticator app and try again.")
    _pending.pop(th, None)
    throttle.clear(who)
    _start_session(request, response, conn, p["user_id"], journal_key=p["journal_key"])
    return {"ok": True}


def check_second_factor(conn, user_id: int, code: str) -> bool:
    """A current authenticator code (used once) or an unused recovery code (used up)."""
    u = conn.execute("SELECT totp_secret, totp_last_step, totp_recovery FROM users WHERE id = ? AND totp_enabled = 1",
                     (user_id,)).fetchone()
    if not u:
        return False
    step = security.verify_totp(u["totp_secret"], code, u["totp_last_step"])
    if step is not None:
        with conn:
            conn.execute("UPDATE users SET totp_last_step = ? WHERE id = ?", (step, user_id))
        return True
    hashes = json.loads(u["totp_recovery"] or "[]")
    h = security.recovery_hash(code)
    if h in hashes:
        hashes.remove(h)
        with conn:
            conn.execute("UPDATE users SET totp_recovery = ? WHERE id = ?", (json.dumps(hashes), user_id))
        return True
    return False


@router.post("/auth/logout")
def logout(request: Request, response: Response, conn=Depends(get_conn)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        th = security.token_hash(token)
        request.app.state.journal_keys.pop(th, None)
        with conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (th,))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/me")
def me(request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    return _me(conn, s["user_id"], request, s["token_hash"])


class ProfileIn(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)


@router.patch("/me")
def update_profile(body: ProfileIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    with conn:
        conn.execute("UPDATE users SET display_name = ? WHERE id = ?", (body.display_name.strip(), s["user_id"]))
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
        out.append({"id": h["id"], "name": h["name"], "members": members})
    return out


class HouseholdIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@router.post("/households", status_code=201)
def create_household(body: HouseholdIn, conn=Depends(get_conn), _=Depends(require_admin)):
    with conn:
        cur = conn.execute("INSERT INTO households (name) VALUES (?)", (body.name.strip(),))
    return {"id": cur.lastrowid, "name": body.name.strip()}


@router.patch("/households/{hid}")
def rename_household(hid: int, body: HouseholdIn, conn=Depends(get_conn), _=Depends(require_admin)):
    with conn:
        n = conn.execute("UPDATE households SET name = ? WHERE id = ?", (body.name.strip(), hid)).rowcount
    if not n:
        raise HTTPException(404, "Household not found")
    return {"id": hid, "name": body.name.strip()}


# --- invites -------------------------------------------------------------------------
class InviteIn(BaseModel):
    household_id: int
    max_uses: int = Field(5, ge=1, le=50)
    note: str | None = Field(None, max_length=80)


@router.post("/invites", status_code=201)
def create_invite(body: InviteIn, conn=Depends(get_conn), admin=Depends(require_admin)):
    if not conn.execute("SELECT 1 FROM households WHERE id = ?", (body.household_id,)).fetchone():
        raise HTTPException(404, "Household not found")
    token = security.new_token()
    expires = _now() + timedelta(days=INVITE_DAYS)
    with conn:
        conn.execute("INSERT INTO invites (token_hash, household_id, created_by, expires_at, max_uses, note)"
                     " VALUES (?, ?, ?, ?, ?, ?)",
                     (security.token_hash(token), body.household_id, admin["user_id"], _ts(expires), body.max_uses, body.note))
    # the token is only ever shown here, once
    return {"token": token, "path": f"/join/{token}", "expires_at": _ts(expires), "max_uses": body.max_uses}


@router.get("/invites")
def list_invites(conn=Depends(get_conn), _=Depends(require_admin)):
    return [dict(r) for r in conn.execute(
        "SELECT substr(i.token_hash, 1, 10) AS id, h.name AS household, i.expires_at, i.max_uses, i.uses, i.note"
        " FROM invites i JOIN households h ON h.id = i.household_id WHERE i.expires_at > ? AND i.uses < i.max_uses"
        " ORDER BY i.created_at DESC", (_ts(_now()),))]


@router.delete("/invites/{short_id}", status_code=204)
def revoke_invite(short_id: str, conn=Depends(get_conn), _=Depends(require_admin)):
    with conn:
        conn.execute("DELETE FROM invites WHERE substr(token_hash, 1, 10) = ?", (short_id,))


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
    return {"ok": True}


# --- admin: manage people ---------------------------------------------------------------
class AdminUserPatch(BaseModel):
    role: str | None = Field(None, pattern="^(admin|member)$")
    active: bool | None = None
    household_id: int | None = None


@router.patch("/admin/users/{uid}")
def admin_update_user(uid: int, body: AdminUserPatch, conn=Depends(get_conn), admin=Depends(require_admin)):
    if uid == admin["user_id"] and (body.role == "member" or body.active is False):
        raise HTTPException(422, "You can't remove your own admin access")
    with conn:
        if body.role:
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (body.role, uid))
        if body.active is not None:
            conn.execute("UPDATE users SET active = ? WHERE id = ?", (int(body.active), uid))
            if not body.active:
                conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        if body.household_id:
            conn.execute("UPDATE users SET household_id = ? WHERE id = ?", (body.household_id, uid))
    return {"ok": True}


@router.post("/admin/users/{uid}/reset-password")
def admin_reset_password(uid: int, conn=Depends(get_conn), admin=Depends(require_admin)):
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
    return {"temporary_password": temp}


@router.post("/admin/users/{uid}/reset-2fa")
def admin_reset_two_factor(uid: int, conn=Depends(get_conn), admin=Depends(require_admin)):
    """For a lost phone: turns two-factor off so they can sign in with just their password."""
    if uid == admin["user_id"]:
        raise HTTPException(422, "Turn off your own two-factor from your account page")
    with conn:
        n = conn.execute("UPDATE users SET totp_enabled = 0, totp_secret = NULL, totp_last_step = NULL,"
                         " totp_recovery = NULL WHERE id = ?", (uid,)).rowcount
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    if not n:
        raise HTTPException(404, "Person not found")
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
        conn.execute("UPDATE notes SET visibility = 'private' WHERE visibility = 'selected' AND id IN"
                     " (SELECT note_id FROM note_shares WHERE group_id = ?) AND id NOT IN"
                     " (SELECT note_id FROM note_shares WHERE group_id != ?)", (gid, gid))
        conn.execute("DELETE FROM groups WHERE id = ?", (gid,))
