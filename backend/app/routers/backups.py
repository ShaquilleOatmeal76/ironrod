"""Admin view of the nightly backups: list them, make one now, download one.

A backup holds everyone's notes (journals stay encrypted), so downloading asks
for the admin's password again and every download goes in the security log.
"""

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import audit, backups
from app.deps import get_conn, require_admin
from app.routers.twofactor import _confirm_password

router = APIRouter(prefix="/api/admin/backups", tags=["backups"])


class PasswordIn(BaseModel):
    password: str = Field(max_length=256)


@router.get("")
def list_all(_=Depends(require_admin)):
    return {**backups.status(), "items": backups.list_backups()}


@router.post("")
async def back_up_now(request: Request, conn=Depends(get_conn), s=Depends(require_admin)):
    try:
        meta = await asyncio.to_thread(backups.make_backup, "by hand")
    except Exception as e:
        audit.record(conn, request, "backup", "fail", user_id=s["user_id"], username=s["username"], error=str(e)[:200])
        raise HTTPException(500, "The backup didn't work. The server log has the details.")
    audit.record(conn, request, "backup", user_id=s["user_id"], username=s["username"], name=meta["name"],
                 check=meta["check"])
    return meta


@router.post("/{name}/download")
def download(name: str, body: PasswordIn, request: Request, conn=Depends(get_conn), s=Depends(require_admin)):
    path = backups.path_for(name)
    if not path:
        raise HTTPException(404, "No backup by that name")
    _confirm_password(request, conn, s, body.password)
    audit.record(conn, request, "backup_download", user_id=s["user_id"], username=s["username"], name=name)
    return FileResponse(path, media_type="application/gzip", filename=name,
                        headers={"Cache-Control": "no-store"})
