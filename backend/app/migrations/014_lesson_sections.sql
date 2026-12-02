-- 014: Come Follow Me lessons now keep each section's scripture line
-- ("Micah 6:1–8"), videos and teaching tips. Mark lessons imported before this
-- so Library -> "Add footnotes & links" fetches them again. Highlights and
-- notes on their paragraphs are kept (see importers/extras.resync).
UPDATE docs SET extras = 0
 WHERE collection_id IN (SELECT id FROM collections WHERE kind = 'cfm');
