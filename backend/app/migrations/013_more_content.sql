-- 013: Room for more kinds of content, and chapter summaries.
--
-- collections.kind gains:
--   help   Guide to the Scriptures, Bible Dictionary, Topical Guide
--   hymns  the hymnbook
--   book   any other Church book or manual (Preach My Gospel, Saints, ...)
-- SQLite can't change a CHECK constraint in place, so the table is rebuilt.
-- Foreign keys are switched off while that happens so docs aren't touched.
PRAGMA foreign_keys = OFF;
BEGIN;

CREATE TABLE collections_new (
  id          INTEGER PRIMARY KEY,
  kind        TEXT NOT NULL CHECK (kind IN ('conference', 'byu', 'cfm', 'help', 'hymns', 'book')),
  slug        TEXT NOT NULL UNIQUE,
  title       TEXT NOT NULL,
  sort_key    TEXT NOT NULL,
  imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO collections_new (id, kind, slug, title, sort_key, imported_at)
  SELECT id, kind, slug, title, sort_key, imported_at FROM collections;
DROP TABLE collections;
ALTER TABLE collections_new RENAME TO collections;

-- The short summary printed above each chapter ("Alma teaches the poor ...").
ALTER TABLE chapters ADD COLUMN summary TEXT;

COMMIT;
PRAGMA foreign_keys = ON;
