-- Has this person opened the how-to guide yet? New accounts land on it first.
ALTER TABLE users ADD COLUMN guide_seen INTEGER NOT NULL DEFAULT 0;
