"""Who is on the other end of a request, when Iron Rod sits behind a proxy.

Behind Tailscale Serve/Funnel (or Cloudflare Tunnel) every request reaches
Iron Rod from the proxy, so request.client.host is always the same address.
The proxy puts the visitor's real address in a header:
  - Tailscale: X-Forwarded-For (tailscaled adds the address it saw last)
  - Cloudflare: CF-Connecting-IP

Anyone can send those headers, though. So they're only believed when you've
said which proxy is in front, with IRONROD_TRUST_PROXY=tailscale (or
cloudflare). Otherwise the direct connection's address is used.

"From the internet" matters for one thing: a brand-new install can't be claimed
from outside. With Tailscale, people on your tailnet arrive with identity
headers (Tailscale-User-Login), which Tailscale strips from anything a visitor
sends, so Funnel visitors from the public internet never have them.
"""

import os

from fastapi import Request

TRUST = os.environ.get("IRONROD_TRUST_PROXY", "").strip().lower()


def _forwarded_for(request: Request) -> str | None:
    # the right-most entry is the one our own proxy added; anything to its
    # left came from the visitor and could be made up
    xff = request.headers.get("x-forwarded-for", "")
    parts = [p.strip() for p in xff.split(",") if p.strip()]
    return parts[-1][:64] if parts else None


def from_internet(request: Request) -> bool:
    """Did this request come from the public internet (not home or your tailnet)?"""
    if TRUST == "cloudflare":
        return bool(request.headers.get("cf-connecting-ip"))
    if TRUST == "tailscale":
        return bool(_forwarded_for(request)) and not request.headers.get("tailscale-user-login")
    return False


# old name, kept for callers
via_tunnel = from_internet


def client_ip(request: Request) -> str:
    if TRUST == "cloudflare" and request.headers.get("cf-connecting-ip"):
        return request.headers["cf-connecting-ip"].strip()[:64]
    if TRUST == "tailscale" and (ip := _forwarded_for(request)):
        return ip
    return request.client.host if request.client else "?"


def is_https(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    # Tailscale serve and cloudflared both talk plain HTTP to us and say so here.
    # Believing this is harmless: it only decides whether *your own* cookie is HTTPS-only.
    return request.headers.get("x-forwarded-proto") == "https"


def describe_device(ua: str | None) -> str:
    """'Safari on iPhone' from a user-agent string (rough, for recognizing your own devices)."""
    ua = ua or ""
    os_ = next((name for key, name in [("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                                         ("Windows", "Windows"), ("Mac OS X", "Mac"), ("CrOS", "Chromebook"),
                                         ("Linux", "Linux")] if key in ua), "unknown device")
    browser = next((name for key, name in [("Edg/", "Edge"), ("Firefox/", "Firefox"), ("CriOS", "Chrome"),
                                             ("Chrome/", "Chrome"), ("Safari/", "Safari"), ("curl/", "curl"),
                                             ("python", "script")] if key in ua), "browser")
    return f"{browser} on {os_}"
