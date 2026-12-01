-- Two-factor sign-in (authenticator app codes) and a "your devices" list.
ALTER TABLE users ADD COLUMN totp_secret TEXT;              -- base32; set while enrolling, kept once enabled
ALTER TABLE users ADD COLUMN totp_enabled INTEGER NOT NULL DEFAULT 0;
ALTER TABLE users ADD COLUMN totp_last_step INTEGER;        -- last code's time step, so a code can't be reused
ALTER TABLE users ADD COLUMN totp_recovery TEXT;            -- JSON list of sha256 hashes of unused recovery codes

ALTER TABLE sessions ADD COLUMN ip TEXT;
ALTER TABLE sessions ADD COLUMN last_seen TEXT;
