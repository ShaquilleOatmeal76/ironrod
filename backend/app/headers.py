"""Security headers sent with every response.

The important one is the Content-Security-Policy (CSP): it tells the browser to
run only Iron Rod's own scripts. If someone ever slipped HTML into a note, the
browser would still refuse to run it. SvelteKit's page shell has one small inline
<script>; rather than allowing *all* inline scripts, we allow exactly that one by
its SHA-256 hash, read from the built index.html at startup.
"""

import base64
import hashlib
import re
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _csp(static_dir: str) -> str:
    hashes = []
    index = Path(static_dir) / "index.html"
    if index.exists():
        for body in re.findall(r"<script>(.*?)</script>", index.read_text(encoding="utf-8"), re.S):
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            hashes.append(f"'sha256-{digest}'")
    return "; ".join([
        "default-src 'self'",
        "script-src 'self' " + " ".join(hashes),
        "style-src 'self' 'unsafe-inline'",     # style="" attributes (highlight colors etc.)
        "img-src 'self' data: blob:",
        "font-src 'self' data:",
        "connect-src 'self'",
        "worker-src 'self'",
        "manifest-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


def security_headers(response, https: bool, static_dir) -> None:
    h = response.headers
    h.setdefault("Content-Security-Policy", _csp(str(static_dir)))
    h.setdefault("X-Content-Type-Options", "nosniff")          # don't guess file types
    h.setdefault("X-Frame-Options", "DENY")                    # can't be framed by another site (clickjacking)
    h.setdefault("Referrer-Policy", "same-origin")             # don't leak page URLs to other sites
    h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    if https:
        # browsers remember to always use HTTPS for this site
        h.setdefault("Strict-Transport-Security", "max-age=31536000")
