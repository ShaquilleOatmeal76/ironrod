"""Shared FastAPI dependencies: database, reference parser, and who's signed in."""

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request

from app.security import token_hash

SESSION_COOKIE = "ironrod_session"


def get_conn(request: Request):
    """A database connection for this request alone (see db.Pool for why).
    Everything in one request shares it; it goes back to the pool afterwards."""
    pool = request.app.state.db
    conn = pool.acquire()
    try:
        yield conn
    finally:
        pool.release(conn)


def get_refs(request: Request):
    """The scripture reference parser (built once at startup)."""
    return request.app.state.refs


def current_session(request: Request, conn=Depends(get_conn)) -> dict:
    """The signed-in person, from their session cookie. 401 if not signed in."""
    cached = getattr(request.state, "session", None)
    if cached:
        return cached
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Sign in required")
    th = token_hash(token)
    row = conn.execute(
        "SELECT s.user_id, s.expires_at, s.last_seen, u.role, u.household_id, u.active, u.display_name, u.username"
        " FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?", (th,)).fetchone()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    if not row or row["expires_at"] < now or not row["active"]:
        raise HTTPException(401, "Sign in required")
    # note when each device was last used (at most every 5 minutes, to save writes)
    if not row["last_seen"] or row["last_seen"] < (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S"):
        with conn:
            conn.execute("UPDATE sessions SET last_seen = ? WHERE token_hash = ?", (now, th))
    sess = {"user_id": row["user_id"], "role": row["role"], "household_id": row["household_id"],
            "token_hash": th, "display_name": row["display_name"], "username": row["username"]}
    request.state.session = sess
    return sess


def get_user_id(session: dict = Depends(current_session)) -> int:
    return session["user_id"]


def require_admin(session: dict = Depends(current_session)) -> dict:
    if session["role"] != "admin":
        raise HTTPException(403, "Only the family admin can do that")
    return session
