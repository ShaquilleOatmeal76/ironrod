"""Passwords, session tokens and journal encryption.

Passwords: scrypt (memory-hard, in Python's standard library), with a random
salt per password, stored as  scrypt$N$r$p$salt$hash.

Sessions: the browser gets a random 256-bit token in an HttpOnly cookie; the
database only ever stores its SHA-256, so a leaked database can't be used to
log in.

Journal: each person has a random 256-bit journal key. Entries are encrypted
with AES-256-GCM using that key. The key itself is stored only "wrapped"
(encrypted) by (a) a key derived from their password and (b) a recovery key
shown to them once. The unwrapped key lives only in server memory while they're
signed in — after a restart they unlock the journal with their password again.
"""

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SCRYPT_N, SCRYPT_R, SCRYPT_P = 2**15, 8, 1
_MAXMEM = 128 * SCRYPT_N * SCRYPT_R * 2


def _scrypt(secret: bytes, salt: bytes, length: int = 32) -> bytes:
    return hashlib.scrypt(secret, salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, maxmem=_MAXMEM, dklen=length)


# --- passwords -----------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = _scrypt(password.encode(), salt)
    return f"scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        # spend the same time either way so timing doesn't reveal which usernames exist
        _scrypt(password.encode(), b"0" * 16)
        return False
    try:
        _, n, r, p, salt, digest = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p),
                             maxmem=128 * int(n) * int(r) * 2, dklen=32)
        return hmac.compare_digest(got, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


PASSWORD_MIN = 10


def password_problem(password: str) -> str | None:
    if len(password) < PASSWORD_MIN:
        return f"Use at least {PASSWORD_MIN} characters (a short phrase works well)"
    if len(password) > 256:
        return "That password is too long"
    return None


# --- tokens -----------------------------------------------------------------------
def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# --- journal keys ---------------------------------------------------------------------
def _wrap(kek: bytes, key: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(kek).encrypt(nonce, key, b"ironrod-journal-key")


def _unwrap(kek: bytes, blob: bytes) -> bytes:
    return AESGCM(kek).decrypt(blob[:12], blob[12:], b"ironrod-journal-key")


def new_recovery_key() -> str:
    """A key people can write down: 6 groups of 5 base32 characters."""
    raw = base64.b32encode(os.urandom(20)).decode().rstrip("=")
    return "-".join(raw[i:i + 5] for i in range(0, 30, 5))


def _recovery_kek(recovery: str, salt: bytes) -> bytes:
    clean = recovery.replace("-", "").replace(" ", "").upper()
    return _scrypt(clean.encode(), salt + b"recovery")


def create_journal_keys(password: str) -> dict:
    """Make a journal key and wrap it with the password and a new recovery key."""
    salt = os.urandom(16)
    key = AESGCM.generate_key(bit_length=256)
    recovery = new_recovery_key()
    return {"salt": salt, "key": key, "recovery": recovery,
            "by_password": _wrap(_scrypt(password.encode(), salt + b"journal"), key),
            "by_recovery": _wrap(_recovery_kek(recovery, salt), key)}


def unwrap_with_password(password: str, salt: bytes, blob: bytes) -> bytes | None:
    try:
        return _unwrap(_scrypt(password.encode(), salt + b"journal"), blob)
    except Exception:
        return None


def unwrap_with_recovery(recovery: str, salt: bytes, blob: bytes) -> bytes | None:
    try:
        return _unwrap(_recovery_kek(recovery, salt), blob)
    except Exception:
        return None


def rewrap_for_password(password: str, salt: bytes, key: bytes) -> bytes:
    return _wrap(_scrypt(password.encode(), salt + b"journal"), key)


def encrypt_entry(key: bytes, owner_id: int, day: str, plaintext: str) -> bytes:
    nonce = os.urandom(12)
    # the owner and day are bound in as associated data, so an entry can't be
    # swapped to another person or date without failing to decrypt
    return nonce + AESGCM(key).encrypt(nonce, plaintext.encode(), f"{owner_id}:{day}".encode())


def decrypt_entry(key: bytes, owner_id: int, day: str, blob: bytes) -> str:
    return AESGCM(key).decrypt(blob[:12], blob[12:], f"{owner_id}:{day}".encode()).decode()


# --- two-factor (TOTP, RFC 6238) ------------------------------------------------
# The same 6-digit codes as Google Authenticator, 1Password, Authy, etc.
# A shared secret is turned into a code for each 30-second window:
#   code = HMAC-SHA1(secret, window number) -> 6 digits
TOTP_STEP = 30


def new_totp_secret() -> str:
    return base64.b32encode(os.urandom(20)).decode().rstrip("=")


def totp_uri(secret: str, username: str, issuer: str = "Iron Rod") -> str:
    from urllib.parse import quote
    return (f"otpauth://totp/{quote(issuer)}:{quote(username)}?secret={secret}"
            f"&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period={TOTP_STEP}")


def _hotp(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def totp_now(secret: str, at: float | None = None) -> str:
    import time
    return _hotp(secret, int((at if at is not None else time.time()) // TOTP_STEP))


def verify_totp(secret: str, code: str, last_step: int | None, at: float | None = None) -> int | None:
    """The time step the code belongs to, or None if it's wrong (or already used).
    Accepts the previous and next window too, for phones whose clock is a bit off."""
    import time
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    if len(code) != 6:
        return None
    now = int((at if at is not None else time.time()) // TOTP_STEP)
    for step in (now - 1, now, now + 1):
        if last_step is not None and step <= last_step:
            continue     # each code works once
        if hmac.compare_digest(_hotp(secret, step), code):
            return step
    return None


def new_recovery_codes(n: int = 10) -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    return ["".join(secrets.choice(alphabet) for _ in range(4)) + "-" + "".join(secrets.choice(alphabet) for _ in range(4))
            for _ in range(n)]


def recovery_hash(code: str) -> str:
    return hashlib.sha256(code.strip().lower().replace(" ", "").encode()).hexdigest()
