from __future__ import annotations

import sqlite3
from datetime import datetime
from uuid import UUID

from home_life.database import Database
from home_life.tasks.model import Task


class TaskRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    def list(self) -> list[Task]:
        """Open tasks oldest first, then completed tasks most recent first."""
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM tasks"
                " ORDER BY completed_at IS NOT NULL, completed_at DESC, created_at, rowid"
            ).fetchall()
        return [_to_task(row) for row in rows]

    def add(self, task: Task) -> None:
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO tasks (id, title, created_at, completed_at) VALUES (?, ?, ?, ?)",
                (
                    str(task.id),
                    task.title,
                    _to_text(task.created_at),
                    _to_text(task.completed_at),
                ),
            )

    def set_completed(self, task_id: UUID, completed: bool, now: datetime) -> Task | None:
        """Return the updated task, or None if it does not exist."""
        with self._database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (str(task_id),)
            ).fetchone()
            if row is None:
                return None
            task = _to_task(row)
            task = task.complete(now) if completed else task.reopen()
            connection.execute(
                "UPDATE tasks SET completed_at = ? WHERE id = ?",
                (_to_text(task.completed_at), str(task.id)),
            )
        return task

    def delete(self, task_id: UUID) -> bool:
        """Return whether a task was deleted."""
        with self._database.transaction() as connection:
            cursor = connection.execute("DELETE FROM tasks WHERE id = ?", (str(task_id),))
        return cursor.rowcount > 0


def _to_text(value: datetime | None) -> str | None:
    # A fixed precision keeps the text sortable.
    return value.isoformat(timespec="microseconds") if value else None


def _to_task(row: sqlite3.Row) -> Task:
    completed_at = row["completed_at"]
    return Task(
        id=UUID(row["id"]),
        title=row["title"],
        created_at=datetime.fromisoformat(row["created_at"]),
        completed_at=datetime.fromisoformat(completed_at) if completed_at else None,
    )
