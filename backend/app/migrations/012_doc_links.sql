-- 012: Links and footnotes inside talks and lessons, and lesson reading-list progress.
--
-- Until now an import kept only each paragraph's text. Now it also keeps:
--   doc_notes  the footnotes of a paragraph ("1. See Alma 34:32.")
--   doc_links  every link in a paragraph or footnote: a scripture reference
--              (with its verse range), another talk or manual page, a study
--              help entry, or a web page
-- so a reference can open in place ("peek") and a lesson can list its materials.
-- docs.extras says whether a doc has been through this (0 = imported before 012).

CREATE TABLE doc_notes (
  id        INTEGER PRIMARY KEY,
  para_id   INTEGER NOT NULL REFERENCES doc_paras(id) ON DELETE CASCADE,
  position  INTEGER NOT NULL,
  marker    TEXT NOT NULL,          -- "1", "2", "*"
  text      TEXT NOT NULL
);
CREATE INDEX idx_doc_notes_para ON doc_notes(para_id);

CREATE TABLE doc_links (
  id              INTEGER PRIMARY KEY,
  para_id         INTEGER NOT NULL REFERENCES doc_paras(id) ON DELETE CASCADE,
  note_id         INTEGER REFERENCES doc_notes(id) ON DELETE CASCADE,   -- NULL = in the paragraph itself
  position        INTEGER NOT NULL,
  text            TEXT NOT NULL,    -- the link's words, as they appear in the text
  kind            TEXT NOT NULL CHECK (kind IN ('scripture', 'doc', 'help', 'web')),
  uri             TEXT,             -- "/general-conference/2020/10/55renlund", "/scriptures/bd/micah", or a full URL
  start_verse_id  INTEGER REFERENCES verses(id),
  end_verse_id    INTEGER REFERENCES verses(id)
);
CREATE INDEX idx_doc_links_para ON doc_links(para_id);
CREATE INDEX idx_doc_links_uri ON doc_links(uri);
CREATE INDEX idx_doc_links_verse ON doc_links(start_verse_id);

ALTER TABLE docs ADD COLUMN extras INTEGER NOT NULL DEFAULT 0;   -- 1 = links & notes kept, 2 = couldn't match

-- Which items of a Come Follow Me week someone has checked off.
-- item is "doc:<id>" for the lesson or a talk, "ch:<chapter id>" for a chapter.
CREATE TABLE lesson_progress (
  owner_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  doc_id    INTEGER NOT NULL REFERENCES docs(id) ON DELETE CASCADE,
  item      TEXT NOT NULL,
  done_at   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (owner_id, doc_id, item)
);
