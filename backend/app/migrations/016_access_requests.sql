-- 016: Requests for access from the public landing page.
-- Visitors fill in a form; an admin approves (which makes a one-use invite) or declines.
CREATE TABLE access_requests (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    contact     TEXT NOT NULL,              -- email or phone, as they typed it
    relation    TEXT,                       -- "how do you know Kade?"
    message     TEXT,
    ip          TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'declined')),
    decided_at  TEXT,
    decided_by  INTEGER REFERENCES users(id) ON DELETE SET NULL
);
CREATE INDEX access_requests_status ON access_requests (status, created_at);
CREATE INDEX access_requests_ip ON access_requests (ip, created_at);
