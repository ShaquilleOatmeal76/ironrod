"""Who can see what. Every query that returns other people's things goes
through these helpers, so the sharing rules live in one place.

Notes
  private    only the author
  household  everyone in the author's household
  selected   members of the groups the note is shared with (plus the author)

Links (verse<->verse and verse<->talk) are study structure: visible to your
household. Highlights, plans, reading history and the journal are always
personal.
"""

_MY_HOUSEHOLD = "(SELECT id FROM users WHERE household_id = (SELECT household_id FROM users WHERE id = ?))"


def note_visible(alias: str, me: int) -> tuple[str, list]:
    sql = (f"({alias}.owner_id = ?"
           f" OR ({alias}.visibility = 'household' AND {alias}.owner_id IN {_MY_HOUSEHOLD})"
           f" OR ({alias}.visibility = 'selected' AND EXISTS (SELECT 1 FROM note_shares s"
           f"   JOIN group_members gm ON gm.group_id = s.group_id WHERE s.note_id = {alias}.id AND gm.user_id = ?)))")
    return sql, [me, me, me]


def household_owned(alias: str, me: int) -> tuple[str, list]:
    return f"({alias}.owner_id IN {_MY_HOUSEHOLD})", [me]


def can_see_note(conn, note_id: int, me: int) -> bool:
    frag, args = note_visible("n", me)
    return conn.execute(f"SELECT 1 FROM notes n WHERE n.id = ? AND {frag}", [note_id, *args]).fetchone() is not None


def same_household(conn, a: int, b: int) -> bool:
    row = conn.execute("SELECT u1.household_id = u2.household_id FROM users u1, users u2 WHERE u1.id = ? AND u2.id = ?",
                       (a, b)).fetchone()
    return bool(row and row[0])


def person(conn, user_id: int) -> dict:
    row = conn.execute("SELECT id, display_name, username FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        return {"id": user_id, "name": "someone", "initials": "?"}
    parts = row["display_name"].split()
    initials = (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()
    return {"id": row["id"], "name": row["display_name"], "username": row["username"], "initials": initials}
