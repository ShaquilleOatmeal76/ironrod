"""Cloudflare Turnstile: a free, mostly invisible "are you a person?" check.

The landing page's form gets a token from Cloudflare in the visitor's browser;
we ask Cloudflare whether that token is real before saving the request.
Only on when IRONROD_TURNSTILE_SECRET is set; without it the form still works,
protected by the per-address limits alone.
"""

import json
import os
import urllib.parse
import urllib.request

SECRET = os.environ.get("IRONROD_TURNSTILE_SECRET", "").strip()
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def enabled() -> bool:
    return bool(SECRET)


def verify(token: str | None, ip: str | None) -> bool:
    if not enabled():
        return True
    if not token:
        return False
    data = urllib.parse.urlencode({"secret": SECRET, "response": token, **({"remoteip": ip} if ip else {})}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(VERIFY_URL, data=data), timeout=8) as r:
            return bool(json.load(r).get("success"))
    except Exception:
        return False        # can't reach Cloudflare: refuse rather than let bots through
