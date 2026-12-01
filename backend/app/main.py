"""Iron Rod API server.

Serves the JSON API under /api and the built web app (SvelteKit) for every
other path, so the whole thing runs as one container on one port.
"""

import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.deps import current_session
from app.refs import RefIndex
from app.routers import accounts, docs, graph, journal, library, markup, plans, search, social, twofactor, security_log
from app import netinfo
from app.headers import security_headers

STATIC_DIR = Path(os.environ.get("IRONROD_STATIC", Path(__file__).parent / "static"))
AUTO_IMPORT = os.environ.get("IRONROD_AUTO_IMPORT", "1") == "1"
# The interactive API docs (/docs) are handy while developing but show anyone the
# whole API map, so they're off unless you ask for them.
API_DOCS = os.environ.get("IRONROD_API_DOCS", "0") == "1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    conn = db.connect()
    applied = db.migrate(conn)
    if applied:
        print(f"Applied migrations: {', '.join(applied)}")
    if AUTO_IMPORT and db.library_is_empty(conn):
        from scripts import import_scriptures
        import_scriptures.run(conn=conn)
    app.state.conn = conn
    app.state.refs = RefIndex(conn)
    # unlocked journal keys, by session; memory only, gone on restart
    app.state.journal_keys = {}
    yield
    conn.close()


app = FastAPI(title="Iron Rod", lifespan=lifespan,
              docs_url="/docs" if API_DOCS else None, redoc_url=None,
              openapi_url="/openapi.json" if API_DOCS else None)
app.include_router(library.router, dependencies=[Depends(current_session)])
app.include_router(markup.router, dependencies=[Depends(current_session)])
app.include_router(search.router, dependencies=[Depends(current_session)])
app.include_router(docs.router, dependencies=[Depends(current_session)])
app.include_router(plans.router, dependencies=[Depends(current_session)])
app.include_router(graph.router, dependencies=[Depends(current_session)])
app.include_router(accounts.router)
app.include_router(twofactor.router, dependencies=[Depends(current_session)])
app.include_router(security_log.router, dependencies=[Depends(current_session)])
app.include_router(journal.router, dependencies=[Depends(current_session)])
app.include_router(social.router, dependencies=[Depends(current_session)])


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    security_headers(response, https=netinfo.is_https(request), static_dir=STATIC_DIR)
    return response


@app.middleware("http")
async def csrf_guard(request: Request, call_next):
    """Reject state-changing API calls that don't carry our custom header.
    Browsers won't let another website add it without permission (CORS), so a
    malicious page can't trick a signed-in browser into posting to Iron Rod."""
    if (request.method in ("POST", "PUT", "PATCH", "DELETE") and request.url.path.startswith("/api/")
            and request.headers.get("x-ironrod") != "1"):
        return JSONResponse({"detail": "Missing request header"}, status_code=403)
    return await call_next(request)


@app.get("/api/health")
def health():
    return {"status": "ok"}


# --- Web app -------------------------------------------------------------
# Built files (JS/CSS) are served directly; any other path returns index.html
# so the app's own router can handle URLs like /read/bofm/alma/32.
if STATIC_DIR.exists():
    app.mount("/_app", StaticFiles(directory=STATIC_DIR / "_app"), name="assets")

    mimetypes.add_type("application/manifest+json", ".webmanifest")
    # The page shell and service worker must always be re-checked, so a new
    # version reaches phones right after `docker compose up -d --build`.
    NO_CACHE = {"Cache-Control": "no-cache"}

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (STATIC_DIR / path).resolve()
        if path and file.is_file() and STATIC_DIR.resolve() in file.parents:
            headers = NO_CACHE if file.name in ("service-worker.js", "manifest.webmanifest") else None
            return FileResponse(file, headers=headers)
        return FileResponse(STATIC_DIR / "index.html", headers=NO_CACHE)
