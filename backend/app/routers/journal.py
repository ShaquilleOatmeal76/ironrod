"""The private journal: one encrypted entry per day, readable only by its author.

Entries are encrypted with the author's journal key (see security.py). The
key is unlocked into server memory when they sign in, and dropped when they
sign out or the server restarts. Journal text never goes into search indexes,
the feed, the graph, or shared views.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app import audit, notes_html, security
from app.deps import current_session, get_conn

router = APIRouter(prefix="/api/journal", tags=["journal"])

DAY = r"^\d{4}-\d{2}-\d{2}$"


def _key(request: Request, s: dict) -> bytes:
    key = request.app.state.journal_keys.get(s["token_hash"])
    if not key:
        raise HTTPException(423, "Your journal is locked")
    return key


class SetupIn(BaseModel):
    password: str


@router.post("/setup")
def setup_journal(body: SetupIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    u = conn.execute("SELECT password_hash, journal_key_pw, journal_key_recovery FROM users WHERE id = ?",
                     (s["user_id"],)).fetchone()
    if u["journal_key_pw"] or u["journal_key_recovery"]:
        raise HTTPException(409, "Your journal is already set up")
    if not security.verify_password(body.password, u["password_hash"]):
        audit.record(conn, request, "journal_unlock", "fail", user_id=s["user_id"], username=s["username"], reason="wrong password")
        raise HTTPException(403, "Wrong password")
    keys = security.create_journal_keys(body.password)
    with conn:
        conn.execute("UPDATE users SET journal_salt = ?, journal_key_pw = ?, journal_key_recovery = ? WHERE id = ?",
                     (keys["salt"], keys["by_password"], keys["by_recovery"], s["user_id"]))
    request.app.state.journal_keys[s["token_hash"]] = keys["key"]
    # shown once; we keep no copy of it
    return {"recovery_key": keys["recovery"]}


class UnlockIn(BaseModel):
    password: str
    recovery_key: str | None = None


@router.post("/unlock")
def unlock(body: UnlockIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    u = conn.execute("SELECT password_hash, journal_salt, journal_key_pw, journal_key_recovery FROM users WHERE id = ?",
                     (s["user_id"],)).fetchone()
    if not security.verify_password(body.password, u["password_hash"]):
        raise HTTPException(403, "Wrong password")
    key = None
    if body.recovery_key:
        key = security.unwrap_with_recovery(body.recovery_key, u["journal_salt"], u["journal_key_recovery"] or b"")
        if not key:
            audit.record(conn, request, "journal_unlock", "fail", user_id=s["user_id"], username=s["username"],
                         reason="wrong recovery key")
            raise HTTPException(403, "That recovery key doesn't match")
        audit.record(conn, request, "journal_recovery_key_used", user_id=s["user_id"], username=s["username"])
        # re-lock the key to the current password (e.g. after a password reset)
        with conn:
            conn.execute("UPDATE users SET journal_key_pw = ? WHERE id = ?",
                         (security.rewrap_for_password(body.password, u["journal_salt"], key), s["user_id"]))
    elif u["journal_key_pw"]:
        key = security.unwrap_with_password(body.password, u["journal_salt"], u["journal_key_pw"])
    if not key:
        raise HTTPException(409, "Use your recovery key to unlock your journal after a password reset")
    request.app.state.journal_keys[s["token_hash"]] = key
    return {"unlocked": True}


@router.post("/lock")
def lock(request: Request, s=Depends(current_session)):
    request.app.state.journal_keys.pop(s["token_hash"], None)
    return {"unlocked": False}


class RecoveryIn(BaseModel):
    password: str


@router.post("/recovery-key")
def new_recovery_key(body: RecoveryIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    key = _key(request, s)
    u = conn.execute("SELECT password_hash, journal_salt FROM users WHERE id = ?", (s["user_id"],)).fetchone()
    if not security.verify_password(body.password, u["password_hash"]):
        raise HTTPException(403, "Wrong password")
    recovery = security.new_recovery_key()
    blob = security._wrap(security._recovery_kek(recovery, u["journal_salt"]), key)
    with conn:
        conn.execute("UPDATE users SET journal_key_recovery = ? WHERE id = ?", (blob, s["user_id"]))
    return {"recovery_key": recovery}


@router.get("/days")
def days(month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"), s=Depends(current_session), conn=Depends(get_conn)):
    """Which days have an entry (no content, so it works while locked)."""
    sql, args = "SELECT day FROM journal_entries WHERE owner_id = ?", [s["user_id"]]
    if month:
        sql += " AND day LIKE ?"
        args.append(month + "-%")
    rows = [r[0] for r in conn.execute(sql + " ORDER BY day DESC", args)]
    total = conn.execute("SELECT COUNT(*) FROM journal_entries WHERE owner_id = ?", (s["user_id"],)).fetchone()[0]
    return {"days": rows, "total": total}


@router.get("/search")
def search(q: str = Query(min_length=1, max_length=100), request: Request = None, s=Depends(current_session),
           conn=Depends(get_conn)):
    key = _key(request, s)
    needle = q.lower()
    hits = []
    for r in conn.execute("SELECT day, ciphertext FROM journal_entries WHERE owner_id = ? ORDER BY day DESC",
                          (s["user_id"],)):
        text = notes_html.read(security.decrypt_entry(key, s["user_id"], r["day"], r["ciphertext"]))["text"]
        i = text.lower().find(needle)
        if i >= 0:
            start = max(0, i - 60)
            hits.append({"day": r["day"], "snippet": ("…" if start else "") + text[start:i + len(q) + 100]})
    return hits[:50]


@router.get("/{day}")
def read_entry(day: str, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    if not _valid_day(day):
        raise HTTPException(422, "Bad date")
    key = _key(request, s)
    r = conn.execute("SELECT ciphertext, updated_at FROM journal_entries WHERE owner_id = ? AND day = ?",
                     (s["user_id"], day)).fetchone()
    if not r:
        return {"day": day, "html": "", "updated_at": None}
    return {"day": day, "html": security.decrypt_entry(key, s["user_id"], day, r["ciphertext"]),
            "updated_at": r["updated_at"]}


class EntryIn(BaseModel):
    html: str = Field(max_length=200_000)


@router.put("/{day}")
def write_entry(day: str, body: EntryIn, request: Request, s=Depends(current_session), conn=Depends(get_conn)):
    if not _valid_day(day):
        raise HTTPException(422, "Bad date")
    key = _key(request, s)
    html = notes_html.sanitize(body.html)
    with conn:
        if not notes_html.read(html)["text"]:
            conn.execute("DELETE FROM journal_entries WHERE owner_id = ? AND day = ?", (s["user_id"], day))
            return {"day": day, "saved": False}
        blob = security.encrypt_entry(key, s["user_id"], day, html)
        conn.execute(
            "INSERT INTO journal_entries (owner_id, day, ciphertext) VALUES (?, ?, ?)"
            " ON CONFLICT(owner_id, day) DO UPDATE SET ciphertext = excluded.ciphertext, updated_at = CURRENT_TIMESTAMP",
            (s["user_id"], day, blob))
    return {"day": day, "saved": True}


def _valid_day(day: str) -> bool:
    import re
    from datetime import date
    if not re.match(DAY, day):
        return False
    try:
        date.fromisoformat(day)
        return True
    except ValueError:
        return False
