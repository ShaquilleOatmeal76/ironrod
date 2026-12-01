-- A note can now be shared with several audiences at once:
--   everyone on this Iron Rod, your household, and any number of groups.
-- Nothing ticked = private. (The old notes.visibility column is kept as a
-- one-word summary for older clients; these columns are what count.)
ALTER TABLE notes ADD COLUMN share_everyone  INTEGER NOT NULL DEFAULT 0;
ALTER TABLE notes ADD COLUMN share_household INTEGER NOT NULL DEFAULT 0;
UPDATE notes SET share_household = 1 WHERE visibility = 'household';
-- group shares now always count, so make sure no stale ones linger on notes
-- that weren't group-shared before
DELETE FROM note_shares WHERE note_id IN (SELECT id FROM notes WHERE visibility != 'selected');

-- each person's starting choice for new notes, as JSON {everyone, household, group_ids}
-- (NULL = your household, the original default)
ALTER TABLE users ADD COLUMN default_share TEXT;
