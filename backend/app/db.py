"""Database connection and a tiny migration runner.

Migrations are plain .sql files in app/migrations, named NNN_description.sql.
Each one runs exactly once, in order, and is recorded in schema_migrations.
To change the database later, add a new file -- never edit an old one.
"""

import os
import sqlite3
import threading
from pathlib import Path

DB_PATH = Path(os.environ.get("IRONROD_DB", "data/ironrod.db"))
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # BEGIN IMMEDIATE: a write transaction takes the write lock up front and waits its
    # turn (busy_timeout), instead of failing with "database is locked" when two
    # requests read-then-write at the same moment.
    conn = sqlite3.connect(path, check_same_thread=False, isolation_level="IMMEDIATE")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")  # better concurrent reads
    conn.execute("PRAGMA busy_timeout = 5000")  # wait for another writer instead of failing
    return conn


class Pool:
    """Hands each web request its own connection, and takes it back afterwards.

    The web server answers requests on several threads at once, and one request
    can even hop between threads. A single sqlite3 connection shared by all of
    them isn't safe: two requests at the same moment can get each other's
    half-finished results (an empty row where a session exists, so "please sign
    in", or "database is locked"). So each request borrows a connection of its
    own for as long as it runs. SQLite keeps them consistent with each other.
    """

    def __init__(self, path: Path, keep: int = 16):
        self.path = path
        self.keep = keep
        self._idle: list[sqlite3.Connection] = []
        self._lock = threading.Lock()

    def acquire(self) -> sqlite3.Connection:
        with self._lock:
            if self._idle:
                return self._idle.pop()
        return connect(self.path)

    def release(self, conn: sqlite3.Connection):
        if conn.in_transaction:     # a request that failed halfway: undo its half-done writes
            conn.rollback()
        with self._lock:
            if len(self._idle) < self.keep:
                self._idle.append(conn)
                return
        conn.close()

    def close(self):
        with self._lock:
            for c in self._idle:
                c.close()
            self._idle.clear()


class _Rows(list):
    def fetchone(self):
        return self[0] if self else None

    def fetchall(self):
        return list(self)


class Locked:
    """A connection many threads can share for quick reads: one query at a
    time, results read in full before the next one runs. Used by the scripture
    reference parser, which every request consults."""

    def __init__(self, path: Path):
        self._conn = connect(path)
        self._lock = threading.Lock()

    def execute(self, sql: str, args=()):
        with self._lock:
            return _Rows(self._conn.execute(sql, args).fetchall())

    def close(self):
        self._conn.close()


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply any migrations that haven't run yet. Returns the names applied."""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " name TEXT PRIMARY KEY,"
        " applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
    )
    done = {row[0] for row in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if file.name in done:
            continue
        with conn:  # one transaction per migration
            conn.executescript(file.read_text())
            conn.execute("INSERT INTO schema_migrations (name) VALUES (?)", (file.name,))
        applied.append(file.name)
    return applied


def library_is_empty(conn: sqlite3.Connection) -> bool:
    return conn.execute("SELECT COUNT(*) FROM verses").fetchone()[0] == 0
