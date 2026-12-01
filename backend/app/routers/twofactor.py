"""Two-factor sign-in setup, and the list of devices you're signed in on."""

import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app import audit, netinfo, security, throttle
from app.deps import current_session, get_conn
from app.routers.accounts import check_second_factor

router = APIRouter(prefix="/api/me", tags=["account security"])


class PasswordIn(BaseModel):
    password: str = Field(max_length=256)


class CodeIn(BaseModel):
    code: str = Field(max_length=32)


class DisableIn(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(max_length=32)


def _confirm_password(request: Request, conn, s, password: str):
    """Sensitive changes ask for the password again, so an unlocked, unattended
    phone or a stolen session cookie isn't enough."""
    who = [("pair", f"{netinfo.client_ip(request)}|{s['username']}")]
    throttle.check(who)
    row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (s["user_id"],)).fetchone()
    if not security.verify_password(password, row["password_hash"]):
        throttle.fail(who)
        audit.record(conn, request, "confirm_password", "fail", user_id=s["user_id"], username=s["username"],
                     during=request.url.path.rsplit("/api/me/", 1)[-1])
        raise HTTPException(403, "Wrong password")


def _new_codes(conn, user_id) -> list[str]:
    codes = security.new_recovery_codes()
    with conn:
        conn.execute("UPDATE users SET totp_recovery = ? WHERE id = ?",
                     (json.dumps([security.recovery_hash(c) for c in codes]), user_id))
    return codes


@router.post("/2fa/setup")
def start_setup(body: PasswordIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    """Step 1: make a secret for the authenticator app (shown as a QR code). Not on until confirmed."""
    _confirm_password(request, conn, s, body.password)
    if conn.execute("SELECT totp_enabled FROM users WHERE id = ?", (s["user_id"],)).fetchone()[0]:
        raise HTTPException(409, "Two-factor is already on")
    secret = security.new_totp_secret()
    with conn:
        conn.execute("UPDATE users SET totp_secret = ?, totp_last_step = NULL WHERE id = ?", (secret, s["user_id"]))
    return {"secret": secret, "uri": security.totp_uri(secret, s["username"])}


@router.post("/2fa/enable")
def finish_setup(body: CodeIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    """Step 2: prove the app works by typing its current code. Returns recovery codes, once."""
    who = [("code", str(s["user_id"]))]
    throttle.check(who)
    u = conn.execute("SELECT totp_secret, totp_enabled FROM users WHERE id = ?", (s["user_id"],)).fetchone()
    if u["totp_enabled"]:
        raise HTTPException(409, "Two-factor is already on")
    if not u["totp_secret"]:
        raise HTTPException(409, "Start setup first")
    step = security.verify_totp(u["totp_secret"], body.code, None)
    if step is None:
        throttle.fail(who)
        audit.record(conn, request, "2fa_enable", "fail", user_id=s["user_id"], username=s["username"], reason="wrong code")
        raise HTTPException(422, "That code didn't match. Make sure your phone's time is set automatically and try the newest code.")
    with conn:
        conn.execute("UPDATE users SET totp_enabled = 1, totp_last_step = ? WHERE id = ?", (step, s["user_id"]))
        # other devices must sign in again, now with a code
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (s["user_id"], s["token_hash"]))
    audit.record(conn, request, "2fa_enable", user_id=s["user_id"], username=s["username"])
    return {"enabled": True, "recovery_codes": _new_codes(conn, s["user_id"])}


@router.post("/2fa/disable")
def disable(body: DisableIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    _confirm_password(request, conn, s, body.password)
    if not check_second_factor(conn, s["user_id"], body.code):
        audit.record(conn, request, "2fa_disable", "fail", user_id=s["user_id"], username=s["username"], reason="wrong code")
        raise HTTPException(403, "That code didn't work")
    with conn:
        conn.execute("UPDATE users SET totp_enabled = 0, totp_secret = NULL, totp_last_step = NULL,"
                     " totp_recovery = NULL WHERE id = ?", (s["user_id"],))
    audit.record(conn, request, "2fa_disable", user_id=s["user_id"], username=s["username"])
    return {"enabled": False}


@router.post("/2fa/recovery-codes")
def regenerate_codes(body: PasswordIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    """New set of recovery codes; the old ones stop working."""
    _confirm_password(request, conn, s, body.password)
    if not conn.execute("SELECT totp_enabled FROM users WHERE id = ?", (s["user_id"],)).fetchone()[0]:
        raise HTTPException(409, "Two-factor isn't on")
    audit.record(conn, request, "2fa_new_recovery_codes", user_id=s["user_id"], username=s["username"])
    return {"recovery_codes": _new_codes(conn, s["user_id"])}


# --- devices ---------------------------------------------------------------------
@router.get("/sessions")
def sessions(s=Depends(current_session), conn=Depends(get_conn)):
    return [{"id": r["token_hash"][:16], "created_at": r["created_at"], "last_seen": r["last_seen"],
             "ip": r["ip"], "device": netinfo.describe_device(r["user_agent"]), "current": r["token_hash"] == s["token_hash"]}
            for r in conn.execute("SELECT * FROM sessions WHERE user_id = ? ORDER BY COALESCE(last_seen, created_at) DESC",
                                  (s["user_id"],))]


@router.delete("/sessions/{sid}", status_code=204)
def end_session(sid: str, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    if len(sid) != 16 or s["token_hash"].startswith(sid):
        raise HTTPException(422, "Use Sign out to end this session")
    rows = conn.execute("SELECT token_hash FROM sessions WHERE user_id = ? AND substr(token_hash, 1, 16) = ?",
                        (s["user_id"], sid)).fetchall()
    with conn:
        for r in rows:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (r[0],))
            request.app.state.journal_keys.pop(r[0], None)
    if rows:
        audit.record(conn, request, "device_signed_out", user_id=s["user_id"], username=s["username"])


@router.post("/sessions/sign-out-others")
def end_other_sessions(request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    rows = conn.execute("SELECT token_hash FROM sessions WHERE user_id = ? AND token_hash != ?",
                        (s["user_id"], s["token_hash"])).fetchall()
    with conn:
        conn.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash != ?", (s["user_id"], s["token_hash"]))
    for r in rows:
        request.app.state.journal_keys.pop(r[0], None)
    audit.record(conn, request, "device_signed_out", user_id=s["user_id"], username=s["username"], count=len(rows), all_others=True)
    return {"signed_out": len(rows)}
