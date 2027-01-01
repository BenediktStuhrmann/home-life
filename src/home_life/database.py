from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

# Append-only: entry N upgrades the schema from version N to N + 1.
MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE tasks (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        completed_at TEXT
    )
    """,
    """
    CREATE TABLE goals (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        description TEXT,
        status TEXT NOT NULL,
        target_date TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        completed_at TEXT
    )
    """,
    "ALTER TABLE tasks ADD COLUMN goal_id TEXT REFERENCES goals (id) ON DELETE CASCADE",
    "ALTER TABLE tasks ADD COLUMN due_date TEXT",
    "CREATE INDEX tasks_by_goal ON tasks (goal_id)",
    # Tasks and goals use the same names for the same kind of date.
    "ALTER TABLE goals RENAME COLUMN target_date TO due_date",
    "ALTER TABLE goals ADD COLUMN scheduled_at TEXT",
    "ALTER TABLE goals ADD COLUMN show_in_todos INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE tasks ADD COLUMN scheduled_at TEXT",
    "ALTER TABLE tasks ADD COLUMN show_in_todos INTEGER NOT NULL DEFAULT 1",
    # Until now, the global list only contained tasks without a goal.
    "UPDATE tasks SET show_in_todos = 0 WHERE goal_id IS NOT NULL",
)


class Database:
    def __init__(self, path: Path) -> None:
        self._path = path
        # Called after every committed change of data. Must neither block nor fail.
        self.on_change: Callable[[], None] = lambda: None

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Open a connection, commit on success, roll back on error."""
        connection = sqlite3.connect(self._path, isolation_level=None)
        connection.row_factory = sqlite3.Row
        try:
            # SQLite only enforces foreign keys when asked to, per connection.
            connection.execute("PRAGMA foreign_keys = ON")
            # IMMEDIATE makes concurrent read-then-write transactions wait their turn
            # instead of failing with "database is locked".
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.execute("COMMIT")
            # Counted per connection, and every transaction has its own.
            changed = connection.total_changes > 0
        finally:
            # Closing discards a transaction that was not committed.
            connection.close()
        if changed:
            self.on_change()

    def migrate(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > len(MIGRATIONS):
                raise RuntimeError(
                    f"Database schema version {version} is newer than this app supports"
                )
            for statement in MIGRATIONS[version:]:
                connection.execute(statement)
            connection.execute(f"PRAGMA user_version = {len(MIGRATIONS)}")

    def check(self) -> None:
        """Raise sqlite3.Error if the storage cannot be read."""
        with self.transaction() as connection:
            connection.execute("SELECT 1 FROM tasks LIMIT 1")
            connection.execute("SELECT 1 FROM goals LIMIT 1")


def to_text(value: datetime | None) -> str | None:
    # A fixed precision keeps the text sortable.
    return value.isoformat(timespec="microseconds") if value else None


def to_datetime(text: str | None) -> datetime | None:
    return datetime.fromisoformat(text) if text else None


def to_date(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None
