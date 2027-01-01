"""Iron Rod API server.

Serves the JSON API under /api and the built web app (SvelteKit) for every
other path, so the whole thing runs as one container on one port.
"""

import mimetypes
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.deps import current_session
from app.refs import RefIndex
from app.routers import accounts, docs, graph, journal, library, markup, plans, search, social, twofactor, security_log, highlights, backups as backups_router, export, lessons, access, reading_list
from app import backups
import asyncio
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
    app.state.conn = conn                       # for startup work and tests
    app.state.db = db.Pool(db.DB_PATH)          # each request borrows its own connection
    app.state.refs = RefIndex(db.Locked(db.DB_PATH))
    # unlocked journal keys, by session; memory only, gone on restart
    app.state.journal_keys = {}
    # nightly backups (see app/backups.py); runs in the background
    task = asyncio.create_task(backups.run_forever()) if backups.ENABLED else None
    yield
    if task:
        task.cancel()
    app.state.db.close()
    app.state.refs.conn.close()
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
app.include_router(reading_list.router, dependencies=[Depends(current_session)])
app.include_router(access.router)   # public POST; admin routes check for themselves
app.include_router(twofactor.router, dependencies=[Depends(current_session)])
app.include_router(security_log.router, dependencies=[Depends(current_session)])
app.include_router(highlights.router, dependencies=[Depends(current_session)])
app.include_router(journal.router, dependencies=[Depends(current_session)])
app.include_router(social.router, dependencies=[Depends(current_session)])
app.include_router(export.router, dependencies=[Depends(current_session)])
app.include_router(lessons.router, dependencies=[Depends(current_session)])
app.include_router(backups_router.router, dependencies=[Depends(current_session)])


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    security_headers(response, https=netinfo.is_https(request), static_dir=STATIC_DIR)
    if request.url.path == "/_app/version.json":
        # how open pages notice a new version; must never be served from a cache
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def site_cors(request: Request, call_next):
    """The landing page (another origin) may post access requests, and read the
    answer, including errors. Nothing else in the API is readable cross-origin."""
    response = await call_next(request)
    if request.url.path == "/api/access-requests" and request.method in ("POST", "OPTIONS"):
        response.headers.update(access.cors_headers(request.headers.get("origin")))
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


# --- Device reset page ------------------------------------------------------
RESET_SCRIPT = """
(async () => {
  const say = (t) => (document.getElementById('s').textContent = t);
  try {
    for (const r of (await navigator.serviceWorker?.getRegistrations?.()) ?? []) await r.unregister();
    for (const k of (await caches?.keys?.()) ?? []) await caches.delete(k);
  } catch (e) {}
  try { localStorage.clear(); sessionStorage.clear(); } catch (e) {}
  say('Done. Opening Iron Rod…');
  setTimeout(() => location.replace('/'), 900);
})();
"""
RESET_SCRIPT_HASH = __import__("base64").b64encode(__import__("hashlib").sha256(RESET_SCRIPT.encode()).digest()).decode()
RESET_HTML = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Resetting Iron Rod</title></head>
<body style="margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#0b0d10;color:#e6eaf0;font:16px/1.5 system-ui,sans-serif">
<div style="max-width:380px;padding:24px"><p style="font-weight:600;font-size:20px;margin:0 0 8px">Resetting Iron Rod on this device</p>
<p id="s" style="color:#b4becc;margin:0">Clearing the saved copy…</p>
<p style="margin-top:18px"><a href="/" style="color:#5eead4">Open Iron Rod</a></p></div>
<script>{RESET_SCRIPT}</script></body></html>"""


# --- Web app -------------------------------------------------------------
# Built files (JS/CSS) are served directly; any other path returns index.html
# so the app's own router can handle URLs like /read/bofm/alma/32.
if STATIC_DIR.exists():
    app.mount("/_app", StaticFiles(directory=STATIC_DIR / "_app"), name="assets")

    mimetypes.add_type("application/manifest+json", ".webmanifest")
    # The page shell and service worker must always be re-checked, so a new
    # version reaches phones right after `docker compose up -d --build`.
    NO_CACHE = {"Cache-Control": "no-cache"}

    @app.get("/reset", include_in_schema=False)
    def reset_device():
        """A way out if the app ever won't start on a phone: wipes Iron Rod's saved
        copy in this browser (offline cache, service worker, local settings), then
        goes back to the start. Server data is untouched."""
        return HTMLResponse(RESET_HTML, headers={
            "Clear-Site-Data": '"cache", "storage"',
            "Cache-Control": "no-store",
            "Content-Security-Policy": f"default-src 'self'; script-src 'sha256-{RESET_SCRIPT_HASH}'; style-src 'unsafe-inline'",
        })

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (STATIC_DIR / path).resolve()
        if path and file.is_file() and STATIC_DIR.resolve() in file.parents:
            headers = NO_CACHE if file.name in ("service-worker.js", "manifest.webmanifest") else None
            return FileResponse(file, headers=headers)
        return FileResponse(STATIC_DIR / "index.html", headers=NO_CACHE)
