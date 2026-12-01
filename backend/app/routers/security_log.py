"""Reading the security log: admins see everything, everyone sees their own."""

import json

from fastapi import APIRouter, Depends, Query

from app.deps import current_session, get_conn, require_admin
from app.netinfo import describe_device

router = APIRouter(prefix="/api", tags=["security log"])


def _row(r) -> dict:
    return {"id": r["id"], "at": r["at"], "event": r["event"], "outcome": r["outcome"], "user_id": r["user_id"],
            "username": r["username"], "actor_id": r["actor_id"], "ip": r["ip"], "via": r["via"],
            "device": describe_device(r["user_agent"]), "detail": json.loads(r["detail"]) if r["detail"] else {}}


@router.get("/admin/security-log")
def admin_log(before: int | None = None, limit: int = Query(100, le=500), outcome: str | None = None,
              q: str | None = Query(None, max_length=64), conn=Depends(get_conn), _=Depends(require_admin)):
    sql, args = "SELECT * FROM auth_events WHERE 1=1", []
    if before:
        sql += " AND id < ?"
        args.append(before)
    if outcome in ("ok", "fail", "blocked"):
        sql += " AND outcome = ?"
        args.append(outcome)
    elif outcome == "problems":
        sql += " AND outcome != 'ok'"
    if q:
        sql += " AND (username LIKE ? OR ip LIKE ? OR event LIKE ?)"
        args += [f"%{q.lower()}%"] * 3
    rows = conn.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
    names = {r[0]: r[1] for r in conn.execute("SELECT id, display_name FROM users")}
    items = [{**_row(r), "user_name": names.get(r["user_id"]), "actor_name": names.get(r["actor_id"])} for r in rows]

    def count(where, since):
        return conn.execute(f"SELECT COUNT(*) FROM auth_events WHERE {where} AND at >= datetime('now', ?)",
                            (since,)).fetchone()[0]
    summary = {
        "failed_24h": count("outcome = 'fail' AND event IN ('login', 'login_code')", "-1 day"),
        "blocked_24h": count("outcome = 'blocked'", "-1 day"),
        "internet_signins_7d": count("outcome = 'ok' AND event IN ('login', 'login_code') AND via = 'internet'", "-7 days"),
        "addresses_failing_24h": conn.execute(
            "SELECT ip, COUNT(*) AS n FROM auth_events WHERE outcome != 'ok' AND at >= datetime('now', '-1 day')"
            " GROUP BY ip ORDER BY n DESC LIMIT 5").fetchall(),
    }
    summary["addresses_failing_24h"] = [{"ip": r[0], "count": r[1]} for r in summary["addresses_failing_24h"]]
    return {"items": items, "next": items[-1]["id"] if len(items) == limit else None, "summary": summary}


@router.get("/me/security-log")
def my_log(conn=Depends(get_conn), s=Depends(current_session)):
    """Your own recent sign-ins and account changes (so you'd notice someone else)."""
    rows = conn.execute("SELECT * FROM auth_events WHERE user_id = ? ORDER BY id DESC LIMIT 25", (s["user_id"],)).fetchall()
    return [_row(r) for r in rows]
