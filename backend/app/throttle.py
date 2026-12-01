"""Slowing down password guessing.

Three limits, all "failures in a sliding window", kept in memory:
  - one address + one username: 5 per 10 minutes  (someone mistyping, or one guesser)
  - one address, any usernames: 20 per 10 minutes (one guesser trying many accounts)
  - one username, any address:  30 per hour       (many machines guessing one account)
The last one could lock a real person out during an attack. That's the right
trade for a family app, and two-factor makes the guessing pointless anyway.
"""

import time
from collections import defaultdict

from fastapi import HTTPException

_events: dict[str, list[float]] = defaultdict(list)

LIMITS = {
    "pair": (5, 600),
    "ip": (20, 600),
    "user": (30, 3600),
    "code": (8, 600),     # two-factor codes per person
}


def _keys(ip: str, username: str):
    u = username.strip().lower()
    return [("pair", f"{ip}|{u}"), ("ip", ip), ("user", u)]


def _recent(kind: str, key: str) -> list[float]:
    limit, window = LIMITS[kind]
    k = f"{kind}:{key}"
    _events[k] = [t for t in _events[k] if t > time.time() - window]
    return _events[k]


def check(kinds_keys):
    for kind, key in kinds_keys:
        if len(_recent(kind, key)) >= LIMITS[kind][0]:
            raise HTTPException(429, "Too many tries. Wait a few minutes and try again.")


def fail(kinds_keys):
    now = time.time()
    for kind, key in kinds_keys:
        _events[f"{kind}:{key}"].append(now)


def clear(kinds_keys):
    for kind, key in kinds_keys:
        _events.pop(f"{kind}:{key}", None)


def check_login(ip, username):
    check(_keys(ip, username))


def fail_login(ip, username):
    fail(_keys(ip, username))


def clear_login(ip, username):
    clear([("pair", f"{ip}|{username.strip().lower()}")])


def reset_all():
    """For tests."""
    _events.clear()
