"""Who can see what. Every query that returns other people's things goes
through these helpers, so the sharing rules live in one place.

Notes are shared with any mix of audiences (ticked in the note editor):
  everyone    every account on this Iron Rod
  household   everyone in the author's household
  groups      members of each group the note is shared with
The author always sees their own notes. Nothing ticked = private.

Links (verse<->verse and verse<->talk) are study structure: visible to your
household. Highlights, plans, reading history and the journal are always
personal.
"""

import json

_MY_HOUSEHOLD = "(SELECT id FROM users WHERE household_id = (SELECT household_id FROM users WHERE id = ?))"


def note_visible(alias: str, me: int) -> tuple[str, list]:
    sql = (f"({alias}.owner_id = ?"
           f" OR {alias}.share_everyone = 1"
           f" OR ({alias}.share_household = 1 AND {alias}.owner_id IN {_MY_HOUSEHOLD})"
           f" OR EXISTS (SELECT 1 FROM note_shares s JOIN group_members gm ON gm.group_id = s.group_id"
           f"   WHERE s.note_id = {alias}.id AND gm.user_id = ?))")
    return sql, [me, me, me]


def note_groups(conn, note_id: int) -> list[dict]:
    return [{"id": g[0], "name": g[1]} for g in conn.execute(
        "SELECT g.id, g.name FROM note_shares s JOIN groups g ON g.id = s.group_id WHERE s.note_id = ? ORDER BY g.name",
        (note_id,))]


def is_shared(conn, row) -> bool:
    """Shared with anyone besides the author?"""
    return bool(row["share_everyone"] or row["share_household"] or conn.execute(
        "SELECT 1 FROM note_shares WHERE note_id = ? LIMIT 1", (row["id"],)).fetchone())


def summary(everyone: bool, household: bool, has_groups: bool) -> str:
    """One word for the UI: private | everyone | household | groups | mixed."""
    if everyone:
        return "everyone"
    if household and has_groups:
        return "mixed"
    return "household" if household else ("groups" if has_groups else "private")


def legacy_visibility(everyone: bool, household: bool, has_groups: bool) -> str:
    """Value for the old notes.visibility column (only allows these three)."""
    if not (everyone or household or has_groups):
        return "private"
    return "household" if household and not everyone and not has_groups else "selected"


def my_group_ids(conn, user_id: int) -> set[int]:
    return {r[0] for r in conn.execute("SELECT group_id FROM group_members WHERE user_id = ?", (user_id,))}


def default_share(conn, user_id: int) -> dict:
    """This person's starting choice for new notes (groups they've left drop off)."""
    raw = conn.execute("SELECT default_share FROM users WHERE id = ?", (user_id,)).fetchone()
    try:
        d = json.loads(raw[0]) if raw and raw[0] else None
    except ValueError:
        d = None
    if not isinstance(d, dict):
        return {"everyone": False, "household": True, "group_ids": []}
    mine = my_group_ids(conn, user_id)
    return {"everyone": bool(d.get("everyone")), "household": bool(d.get("household")),
            "group_ids": sorted(g for g in d.get("group_ids", []) if g in mine)}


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
