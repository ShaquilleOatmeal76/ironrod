-- A record of sign-ins and account changes, for spotting trouble.
CREATE TABLE auth_events (
  id         INTEGER PRIMARY KEY,
  at         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  event      TEXT NOT NULL,                 -- e.g. login, login_code, password_change, admin_reset_password
  outcome    TEXT NOT NULL,                 -- ok | fail | blocked
  user_id    INTEGER,                       -- who it was about (if known)
  username   TEXT,                          -- what was typed / who it was about
  actor_id   INTEGER,                       -- who did it, when different (an admin)
  ip         TEXT,
  via        TEXT,                          -- internet | tailnet | home
  user_agent TEXT,
  detail     TEXT                           -- JSON with extra facts (reason, method…)
);
CREATE INDEX idx_auth_events_at ON auth_events(at);
CREATE INDEX idx_auth_events_user ON auth_events(user_id, at);
