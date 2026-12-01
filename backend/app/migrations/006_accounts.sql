-- 006: Family accounts, sharing, feed and the private journal.
--
-- The existing user 1 ("me") keeps all of its notes, highlights and plans; the
-- first-run setup screen turns it into the admin account by giving it a real
-- username and password.

CREATE TABLE households (
  id         INTEGER PRIMARY KEY,
  name       TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO households (id, name) VALUES (1, 'My household');

ALTER TABLE users ADD COLUMN household_id INTEGER REFERENCES households(id);
ALTER TABLE users ADD COLUMN password_hash TEXT;            -- scrypt; NULL = not set up yet
ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'member';  -- 'admin' | 'member'
ALTER TABLE users ADD COLUMN active INTEGER NOT NULL DEFAULT 1;
-- Private journal key, encrypted ("wrapped") twice: once with a key derived
-- from the password, once with a recovery key the person writes down.
ALTER TABLE users ADD COLUMN journal_salt BLOB;
ALTER TABLE users ADD COLUMN journal_key_pw BLOB;
ALTER TABLE users ADD COLUMN journal_key_recovery BLOB;
UPDATE users SET household_id = 1, role = 'admin' WHERE id = 1;

CREATE TABLE sessions (
  token_hash TEXT PRIMARY KEY,         -- sha256 of the cookie value; the cookie itself is never stored
  user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  expires_at TEXT NOT NULL,
  user_agent TEXT
);
CREATE INDEX idx_sessions_user ON sessions(user_id);

CREATE TABLE invites (
  token_hash   TEXT PRIMARY KEY,
  household_id INTEGER NOT NULL REFERENCES households(id),
  created_by   INTEGER NOT NULL REFERENCES users(id),
  expires_at   TEXT NOT NULL,
  max_uses     INTEGER NOT NULL DEFAULT 10,
  uses         INTEGER NOT NULL DEFAULT 0,
  note         TEXT,
  created_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Sharing groups can mix households ("Bigelow siblings", "Grandparents").
CREATE TABLE groups (
  id         INTEGER PRIMARY KEY,
  name       TEXT NOT NULL,
  created_by INTEGER NOT NULL REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE group_members (
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  user_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (group_id, user_id)
);

-- notes.visibility: 'private' | 'household' | 'selected' (= the groups below)
CREATE TABLE note_shares (
  note_id  INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
  group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
  PRIMARY KEY (note_id, group_id)
);

CREATE TABLE comments (
  id         INTEGER PRIMARY KEY,
  note_id    INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
  author_id  INTEGER NOT NULL REFERENCES users(id),
  body       TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_comments_note ON comments(note_id);

CREATE TABLE reactions (
  note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  emoji   TEXT NOT NULL,
  PRIMARY KEY (note_id, user_id, emoji)
);

-- What shows in the family feed. Visibility is re-checked when the feed is
-- read, so making a note private later removes it from everyone's feed.
CREATE TABLE activity (
  id          INTEGER PRIMARY KEY,
  actor_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  verb        TEXT NOT NULL,           -- note | comment | link | para_link | milestone
  object_id   INTEGER,                 -- note id / link id / ...
  detail      TEXT,                    -- small JSON blob for milestones
  created_at  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_activity_time ON activity(created_at DESC);

-- Private journal: one encrypted entry per day. Plaintext never touches disk.
CREATE TABLE journal_entries (
  id         INTEGER PRIMARY KEY,
  owner_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  day        TEXT NOT NULL,            -- YYYY-MM-DD
  ciphertext BLOB NOT NULL,            -- AES-256-GCM(nonce || data)
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (owner_id, day)
);
