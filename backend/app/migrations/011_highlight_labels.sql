-- Personal highlight labels: each person names and colors their own (up to 9).
-- Highlights now point at a label instead of one of four fixed colors, so
-- renaming or recoloring a label updates every verse that uses it.
BEGIN;

CREATE TABLE highlight_labels (
  id         INTEGER PRIMARY KEY,
  owner_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  position   INTEGER NOT NULL,          -- 0..8; position+1 is its number key
  name       TEXT NOT NULL,
  color      TEXT NOT NULL,             -- a palette name (amber, teal, blue, ...)
  legacy     TEXT,                      -- the old fixed color it replaced, for older app versions
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX idx_highlight_labels_owner ON highlight_labels(owner_id, position);

-- everyone starts with the four originals plus four new ones
INSERT INTO highlight_labels (owner_id, position, name, color, legacy)
  SELECT id, 0, 'Promise', 'amber', 'promise' FROM users
  UNION ALL SELECT id, 1, 'Christ', 'teal', 'christ' FROM users
  UNION ALL SELECT id, 2, 'Doctrine', 'blue', 'doctrine' FROM users
  UNION ALL SELECT id, 3, 'Question', 'purple', 'question' FROM users
  UNION ALL SELECT id, 4, 'Commandment', 'red', NULL FROM users
  UNION ALL SELECT id, 5, 'Prophecy', 'green', NULL FROM users
  UNION ALL SELECT id, 6, 'Covenant', 'sky', NULL FROM users
  UNION ALL SELECT id, 7, 'Favorite', 'pink', NULL FROM users;

-- scripture highlights: same rows, now pointing at the matching label
CREATE TABLE highlights_new (
  id              INTEGER PRIMARY KEY,
  owner_id        INTEGER NOT NULL REFERENCES users(id),
  start_verse_id  INTEGER NOT NULL REFERENCES verses(id),
  end_verse_id    INTEGER NOT NULL REFERENCES verses(id),
  label_id        INTEGER NOT NULL REFERENCES highlight_labels(id) ON DELETE CASCADE,
  created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK (end_verse_id >= start_verse_id)
);
INSERT INTO highlights_new (id, owner_id, start_verse_id, end_verse_id, label_id, created_at)
  SELECT h.id, h.owner_id, h.start_verse_id, h.end_verse_id, l.id, h.created_at
  FROM highlights h JOIN highlight_labels l ON l.owner_id = h.owner_id AND l.legacy = h.color;
DROP TABLE highlights;
ALTER TABLE highlights_new RENAME TO highlights;
CREATE INDEX idx_highlights_range ON highlights(owner_id, start_verse_id, end_verse_id);
CREATE INDEX idx_highlights_label ON highlights(label_id);

-- talk paragraph highlights, same treatment
CREATE TABLE para_highlights_new (
  owner_id   INTEGER NOT NULL REFERENCES users(id),
  para_id    INTEGER NOT NULL REFERENCES doc_paras(id) ON DELETE CASCADE,
  label_id   INTEGER NOT NULL REFERENCES highlight_labels(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (owner_id, para_id)
);
INSERT INTO para_highlights_new (owner_id, para_id, label_id, created_at)
  SELECT p.owner_id, p.para_id, l.id, p.created_at
  FROM para_highlights p JOIN highlight_labels l ON l.owner_id = p.owner_id AND l.legacy = p.color;
DROP TABLE para_highlights;
ALTER TABLE para_highlights_new RENAME TO para_highlights;
CREATE INDEX idx_para_highlights_label ON para_highlights(label_id);

-- personal settings that follow you between devices (reading text size,
-- sidebar layout...), as JSON
ALTER TABLE users ADD COLUMN prefs TEXT;

COMMIT;
