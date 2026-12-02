-- 015: Highlight part of a verse.
-- A highlight with offsets covers only some words: from character start_offset
-- of its first verse to character end_offset of its last verse (end exclusive).
-- NULL offsets (every highlight before this) mean whole verses.
ALTER TABLE highlights ADD COLUMN start_offset INTEGER;
ALTER TABLE highlights ADD COLUMN end_offset INTEGER;
