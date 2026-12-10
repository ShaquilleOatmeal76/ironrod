"""Requests for access from the public landing page (theironrodproject.com).

Anyone may POST a request (it's the one public write in Iron Rod), so it is
kept small and boring: a few short text fields, a "person" check (Turnstile),
a few requests per address per hour, and a cap on how many can wait at once.
Nothing is sent anywhere; the admin sees requests in the app, and approving one
makes a single-use invite link for the admin to send themselves.
"""

import os
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app import audit, netinfo, security, turnstile
from app.deps import get_conn, require_admin
from app.routers.accounts import INVITE_DAYS, _now, _ts

router = APIRouter(prefix="/api", tags=["access"])

# the landing page's address(es); only they may post from a browser
SITE_ORIGINS = {o.strip().rstrip("/") for o in os.environ.get(
    "IRONROD_SITE_ORIGINS", "https://theironrodproject.com,https://www.theironrodproject.com").split(",") if o.strip()}
PER_IP_PER_HOUR = 3
MAX_PENDING = 100


def cors_headers(origin: str | None) -> dict:
    if origin and origin.rstrip("/") in SITE_ORIGINS:
        return {"Access-Control-Allow-Origin": origin, "Vary": "Origin",
                "Access-Control-Allow-Methods": "POST, OPTIONS",
                "Access-Control-Allow-Headers": "content-type, x-ironrod",
                "Access-Control-Max-Age": "600"}
    return {}


class RequestIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    contact: str = Field(min_length=3, max_length=120)
    relation: str | None = Field(None, max_length=120)
    message: str | None = Field(None, max_length=600)
    turnstile: str | None = Field(None, max_length=4096)
    website: str | None = Field(None, max_length=200)    # hidden field: people leave it empty, bots fill it


@router.options("/access-requests", include_in_schema=False)
def preflight(request: Request):
    return Response(status_code=204, headers=cors_headers(request.headers.get("origin")))


@router.post("/access-requests", status_code=202)
def create_request(body: RequestIn, request: Request, conn=Depends(get_conn)):
    ip = netinfo.client_ip(request)
    if body.website:                    # a bot: pretend it worked
        return {"ok": True}
    if not turnstile.verify(body.turnstile, ip):
        raise HTTPException(400, "Couldn't confirm you're a person. Reload the page and try again.")
    since = _ts(_now() - timedelta(hours=1))
    if conn.execute("SELECT COUNT(*) FROM access_requests WHERE ip = ? AND created_at > ?", (ip, since)).fetchone()[0] >= PER_IP_PER_HOUR:
        raise HTTPException(429, "That's a few requests already. Try again in an hour.")
    if conn.execute("SELECT COUNT(*) FROM access_requests WHERE status = 'pending'").fetchone()[0] >= MAX_PENDING:
        raise HTTPException(503, "Not taking new requests right now. Try again later.")
    clean = lambda s: " ".join(s.split()) if s else None
    contact = body.contact.strip()
    dup = conn.execute("SELECT 1 FROM access_requests WHERE status = 'pending' AND lower(contact) = lower(?)",
                       (contact,)).fetchone()
    if not dup:
        with conn:
            conn.execute("INSERT INTO access_requests (name, contact, relation, message, ip, created_at)"
                         " VALUES (?, ?, ?, ?, ?, ?)",
                         (clean(body.name), contact, clean(body.relation), (body.message or "").strip() or None,
                          ip, _ts(_now())))
        audit.record(conn, request, "access_requested")
    return {"ok": True}


# --- admin ---------------------------------------------------------------------------
@router.get("/access-requests")
def list_requests(status: str = "pending", conn=Depends(get_conn), _=Depends(require_admin)):
    if status not in ("pending", "approved", "declined"):
        raise HTTPException(400, "Unknown status")
    rows = conn.execute("SELECT id, name, contact, relation, message, created_at, status, decided_at"
                        " FROM access_requests WHERE status = ? ORDER BY created_at DESC LIMIT 200", (status,))
    return [dict(r) for r in rows]


@router.get("/access-requests/count")
def pending_count(conn=Depends(get_conn), _=Depends(require_admin)):
    return {"pending": conn.execute("SELECT COUNT(*) FROM access_requests WHERE status = 'pending'").fetchone()[0]}


class ApproveIn(BaseModel):
    household_id: int


def _pending(conn, rid: int):
    row = conn.execute("SELECT * FROM access_requests WHERE id = ?", (rid,)).fetchone()
    if not row:
        raise HTTPException(404, "Request not found")
    if row["status"] != "pending":
        raise HTTPException(409, "Already handled")
    return row


@router.post("/access-requests/{rid}/approve")
def approve(rid: int, body: ApproveIn, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    row = _pending(conn, rid)
    if not conn.execute("SELECT 1 FROM households WHERE id = ?", (body.household_id,)).fetchone():
        raise HTTPException(404, "Household not found")
    token = security.new_token()
    expires = _now() + timedelta(days=INVITE_DAYS)
    with conn:
        conn.execute("INSERT INTO invites (token_hash, household_id, created_by, expires_at, max_uses, note)"
                     " VALUES (?, ?, ?, ?, 1, ?)",
                     (security.token_hash(token), body.household_id, admin["user_id"], _ts(expires), f"For {row['name']}"[:80]))
        conn.execute("UPDATE access_requests SET status = 'approved', decided_at = ?, decided_by = ? WHERE id = ?",
                     (_ts(_now()), admin["user_id"], rid))
    audit.record(conn, request, "access_approved", actor_id=admin["user_id"], username=admin["username"],
                 household_id=body.household_id)
    return {"path": f"/join/{token}", "expires_at": _ts(expires), "name": row["name"], "contact": row["contact"]}


@router.post("/access-requests/{rid}/decline")
def decline(rid: int, request: Request, conn=Depends(get_conn), admin=Depends(require_admin)):
    _pending(conn, rid)
    with conn:
        conn.execute("UPDATE access_requests SET status = 'declined', decided_at = ?, decided_by = ? WHERE id = ?",
                     (_ts(_now()), admin["user_id"], rid))
    audit.record(conn, request, "access_declined", actor_id=admin["user_id"], username=admin["username"])
    return {"ok": True}


@router.delete("/access-requests/{rid}", status_code=204)
def forget(rid: int, conn=Depends(get_conn), _=Depends(require_admin)):
    """Remove a handled request (and the person's details) for good."""
    with conn:
        conn.execute("DELETE FROM access_requests WHERE id = ? AND status != 'pending'", (rid,))
