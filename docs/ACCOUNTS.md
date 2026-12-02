# Accounts, sharing and the journal

How Iron Rod handles people, and why it's built the way it is.

## The people model

- **Admin:** the first account (made on the setup screen). Admins invite people,
  create and rename households, reset passwords, deactivate accounts and
  import talks. You can make more than one admin from **Family → manage**.
- **Household:** a family unit, e.g. *The Bigelows* or *Grandma & Grandpa*.
  Notes set to "household" are seen by everyone in yours. Links and reading
  milestones are shared with your household only.
- **Group:** any set of people, from any household. You make them yourself
  (e.g. *Siblings*, *Book of Mormon class*) and share particular notes with them.

| Thing | Who sees it |
|---|---|
| Note: *Only me* | you |
| Note: *🏠 Household* | your household |
| Note: *🌐 Everyone* | every account on this Iron Rod, any household |
| Note: *groups* | members of the groups you pick |
| Note: a mix (e.g. household + Siblings) | anyone matched by any of them |
| Links between verses / talks | your household |
| Highlights, reading plans, streaks | only you |
| Milestones in the feed | your household |
| Journal | only you. Not even an admin can read it |

Each person picks a **default** for new notes (Account → Default sharing;
"your household" until they change it) and can change any note later.

Visibility is checked on the server every time anything is read: in the
reader, search, the graph, the notes list and the feed. It's checked again at
read time, so if you make a note private later, it disappears from everyone's
feed right away. Tests in `backend/tests/test_accounts.py` check that private
notes never show up through any of those paths.

## Managing households (admins)

**Family → People** shows every household and who's in it.

- **+ New household** makes an empty one (names must be unique).
- **manage → Move to household** moves a person, you included. They stay
  signed in. From then on, notes shared with "household" are seen by their
  new household instead of the old one, in both directions. Notes shared with
  everyone or with groups, and journals, don't change.
- **delete** appears only on an empty household. Move people out first
  (deactivated accounts count), so nobody is ever deleted by accident. Unused
  invite links for that household stop working.

Every create, rename, move and delete is in the security log.

## Inviting someone

1. **Family → Invite someone**: pick (or create) their household and press
   **Make link**.
2. Text them the link. It works for 7 days, up to the number of uses you set.
   Only a hash of it is stored, so it's shown once.
3. They open it, choose a username and password, and land in the family feed.

They still need a way to reach the server (Tailscale, etc.); see
[ACCESS.md](ACCESS.md).

## Sign-in security, briefly

- **Passwords** are hashed with **scrypt** (memory-hard, so guessing is slow and
  expensive). At least 10 characters.
- **Sessions** are a random token in an `HttpOnly`, `SameSite=Lax` cookie
  (JavaScript can't read it). Only the token's SHA-256 is stored, so a stolen
  database copy can't be used to log in. Sessions last 60 days. Changing your
  password signs out your other devices.
- **CSRF:** every change must carry an `x-ironrod: 1` header. Another website
  can't add custom headers to a cross-site request, so it can't make your
  browser change things in Iron Rod.
- **Throttling:** see "Sign-in limits" below.
- **On shared devices:** signing out wipes the app's offline cache. Account and
  journal requests are never cached in the first place.

## Two-step sign-in (TOTP)

Optional per person, strongly recommended for admins (they get a reminder).

- Turning it on makes a random 160-bit secret, shown as a QR code. Your
  authenticator app and the server both turn that secret plus the current
  30-second window into the same 6-digit code (HMAC-SHA1, RFC 6238). The
  implementation is checked against the RFC's official test vectors.
- Signing in becomes two steps. The right password returns a short-lived
  *ticket* (5 minutes, kept only in memory), not a session. The session is
  created only after a valid code. Five wrong codes burn the ticket, and
  codes are also limited per person.
- Each code works once: the server remembers the last time window used, so
  a code someone watched you type can't be replayed.
- **Recovery codes:** 10 one-time codes, shown once. Only their hashes are
  stored. Lost phone and codes? An admin can turn two-step off for you.
- Turning it on signs out your other devices, so they have to sign in again
  with a code.
- What it doesn't cover: the secret is stored in the database (as with
  almost every TOTP setup), so someone holding a copy of the database could
  generate codes. Protect your backups.

## Sign-in limits and real addresses

Wrong guesses are counted three ways: per address and username (5 per 10
minutes), per address across all usernames (20 per 10 minutes), and per
username from any address (30 per hour). Behind a proxy, every request looks
like it comes from the proxy, so Iron Rod reads the visitor's real address from
the proxy's header. It only trusts that header when told which proxy is in front
(`IRONROD_TRUST_PROXY=tailscale` or `cloudflare`), because anyone can send a
fake one. With Tailscale it takes the *right-most* `X-Forwarded-For` entry, the
one tailscaled added itself.

## Security log

Every sign-in, failed attempt, two-step code, password change, journal unlock
failure, invite and admin action is recorded with the time, the username that
was typed, the visitor's address, whether it came from the internet, your
tailnet or home, and a rough device description. Passwords, codes and tokens
are never written down.

- **Admins:** your initials → **Security log**, with 24-hour counts, the
  addresses failing most, and filters.
- **Everyone:** Account → Your devices → *recent activity on your account*.
- **For a SIEM:** each event is also one JSON line in
  `data/logs/security.jsonl` (rotated at 5 MB, 5 files) and in
  `docker logs ironrod`. Example:

```json
{"ts": "2026-12-01T20:27:45Z", "app": "ironrod", "type": "security", "event": "login",
 "outcome": "fail", "user": "kade", "ip": "203.0.113.66", "via": "internet",
 "device": "Chrome on Windows", "reason": "wrong password"}
```

Database entries are kept 180 days.

## The container

`docker-compose.yml` limits what a bug in Iron Rod could be used for:
- **Read-only filesystem.** The app's code can't be changed. Only `/data`
  (database + logs) and a small in-memory `/tmp` are writable.
- **No Linux privileges.** Every capability is dropped. The startup script
  keeps only the three it needs (fix ownership of `/data`, switch user), then
  runs the server as the unprivileged `ironrod` user with none of them.
- **No new privileges.** Nothing inside can gain privileges later (for
  example through setuid programs).
- **Memory and process limits** (768 MB, 200 processes), and bounded Docker
  logs.

## Security headers

Every response carries a strict Content-Security-Policy. Only Iron Rod's own
scripts run, plus SvelteKit's one inline startup script, which is allowed by
its exact SHA-256 hash rather than by allowing inline scripts in general. It
also can't be framed by other sites, and HTTPS visits get HSTS. The
interactive API docs are off unless `IRONROD_API_DOCS=1`.

## The journal: how the encryption works

```
your password ──scrypt──▶ password key ─┐
                                        ├─ each unlocks (wraps) ─▶ journal key ──AES-256-GCM──▶ entries
recovery key ──scrypt──▶ recovery key ──┘
```

- When you turn the journal on, the server makes a random 256-bit **journal
  key**. It's stored only *wrapped* (encrypted) twice: once with a key derived
  from your password, once with a key derived from a **recovery key** shown to
  you once.
- Each day's entry is encrypted with AES-256-GCM. The day and your user id are
  bound in as "associated data", so an entry can't be swapped to another day
  or person without detection.
- **Unlocking** unwraps the journal key into the server's memory for your
  session only. It's never written to disk. Locking, signing out, or
  restarting the server forgets it.
- **If an admin resets your password**, the password-wrapped copy is thrown
  away (the admin never knows your journal key). You unlock once with the new
  password **plus your recovery key**, and it's re-wrapped for the new password.
- **Lose both your password and recovery key = the journal is gone.** That's
  the price of "nobody else can read it". Make a new recovery key any time
  under **Account**.

What this protects against: someone with a copy of the database or a backup,
or another family member (admins included). What it doesn't: someone with full
control of the running server while you're unlocked, because the key is in
memory then. For a family server that's the right trade.

Journal search decrypts your entries in memory to look through them. There's
no plaintext search index on disk.
