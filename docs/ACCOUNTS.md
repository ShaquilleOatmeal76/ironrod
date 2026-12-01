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
| Note: *Household* (default) | your household |
| Note: *Groups* | members of the groups you pick |
| Links between verses / talks | your household |
| Highlights, reading plans, streaks | only you |
| Milestones in the feed | your household |
| Journal | only you. Not even an admin can read it |

Visibility is checked on the server every time anything is read: in the
reader, search, the graph, the notes list and the feed. It's checked again at
read time, so if you make a note private later, it disappears from everyone's
feed right away. Tests in `backend/tests/test_accounts.py` check that private
notes never show up through any of those paths.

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
- **Throttling:** 5 wrong passwords in 10 minutes for a username+IP blocks
  further tries for a while.
- **On shared devices:** signing out wipes the app's offline cache. Account and
  journal requests are never cached in the first place.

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
