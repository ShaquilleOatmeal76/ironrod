-- 017: A personal "read this week" list: talks, speeches, lessons or chapters
-- you want to get to soon. Private to each person.
--   week_start: the Monday of the week it's on; NULL = the "Later" pile.
--   Unread items from an earlier week count as Later too.
CREATE TABLE reading_list (
    id          INTEGER PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doc_id      INTEGER REFERENCES docs(id) ON DELETE CASCADE,
    href        TEXT,                       -- an app page that isn't a doc, e.g. /read/bofm/alma/32
    title       TEXT NOT NULL,
    subtitle    TEXT,
    week_start  TEXT,
    added_at    TEXT NOT NULL DEFAULT (datetime('now')),
    done_at     TEXT,
    CHECK (doc_id IS NOT NULL OR href IS NOT NULL)
);
CREATE UNIQUE INDEX reading_list_doc ON reading_list (user_id, doc_id) WHERE doc_id IS NOT NULL;
CREATE UNIQUE INDEX reading_list_href ON reading_list (user_id, href) WHERE href IS NOT NULL;
