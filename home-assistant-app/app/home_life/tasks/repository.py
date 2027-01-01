from __future__ import annotations

import sqlite3
from collections.abc import Callable
from datetime import datetime
from uuid import UUID

from home_life.database import Database, to_date, to_datetime, to_text
from home_life.tasks.model import Task

# Open tasks oldest first, then completed tasks most recent first.
ORDER = " ORDER BY completed_at IS NOT NULL, completed_at DESC, created_at, rowid"


class DuplicateTaskError(Exception):
    def __init__(self, existing: Task) -> None:
        super().__init__("A task with this title already exists")
        self.existing = existing


class UnknownGoalError(Exception):
    """A task refers to a goal that does not exist."""


class TaskRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    def list(self, show_in_todos: bool | None = None) -> list[Task]:
        """All tasks, or only those that are shown in or hidden from the to-dos."""
        with self._database.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM tasks WHERE show_in_todos = COALESCE(?, show_in_todos)" + ORDER,
                (show_in_todos,),
            ).fetchall()
        return [_to_task(row) for row in rows]

    def list_for_goal(self, goal_id: UUID) -> list[Task]:
        with self._database.transaction() as connection:
            return _tasks_in_scope(connection, goal_id)

    def add(self, task: Task) -> None:
        """Raise DuplicateTaskError or UnknownGoalError if the task is not allowed."""
        with self._database.transaction() as connection:
            _check_placement(connection, task)
            connection.execute(
                "INSERT INTO tasks (id, title, created_at, completed_at, goal_id, due_date,"
                " scheduled_at, show_in_todos)"
                " VALUES (:id, :title, :created_at, :completed_at, :goal_id, :due_date,"
                " :scheduled_at, :show_in_todos)",
                _to_row(task),
            )

    def update(self, task_id: UUID, change: Callable[[Task], Task]) -> Task | None:
        """Apply a change and return the result, or None if the task does not exist.

        Raises the same errors as add().
        """
        with self._database.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM tasks WHERE id = ?", (str(task_id),)
            ).fetchone()
            if row is None:
                return None
            before = _to_task(row)
            task = change(before)
            # Duplicates from before this rule existed can still be completed or dated.
            if task.duplicate_key != before.duplicate_key:
                _check_placement(connection, task)
            connection.execute(
                "UPDATE tasks SET title = :title, completed_at = :completed_at,"
                " goal_id = :goal_id, due_date = :due_date, scheduled_at = :scheduled_at,"
                " show_in_todos = :show_in_todos WHERE id = :id",
                _to_row(task),
            )
        return task

    def delete(self, task_id: UUID) -> bool:
        """Return whether a task was deleted."""
        with self._database.transaction() as connection:
            cursor = connection.execute("DELETE FROM tasks WHERE id = ?", (str(task_id),))
        return cursor.rowcount > 0


def _check_placement(connection: sqlite3.Connection, task: Task) -> None:
    # Transactions are IMMEDIATE, so no other writer can get between check and write.
    # A unique index would do the same, but could not be created on a database that
    # already contains duplicates.
    if task.goal_id is not None:
        goal = connection.execute("SELECT 1 FROM goals WHERE id = ?", (str(task.goal_id),))
        if goal.fetchone() is None:
            raise UnknownGoalError
    for other in _tasks_in_scope(connection, task.goal_id):
        if other.id != task.id and other.duplicate_key == task.duplicate_key:
            raise DuplicateTaskError(other)


def _tasks_in_scope(connection: sqlite3.Connection, goal_id: UUID | None) -> list[Task]:
    rows = connection.execute(
        "SELECT * FROM tasks WHERE goal_id IS ?" + ORDER,
        (str(goal_id) if goal_id else None,),
    )
    return [_to_task(row) for row in rows]


def _to_row(task: Task) -> dict[str, str | bool | None]:
    return {
        "id": str(task.id),
        "title": task.title,
        "created_at": to_text(task.created_at),
        "completed_at": to_text(task.completed_at),
        "goal_id": str(task.goal_id) if task.goal_id else None,
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "scheduled_at": task.scheduled_at,
        "show_in_todos": task.show_in_todos,
    }


def _to_task(row: sqlite3.Row) -> Task:
    return Task(
        id=UUID(row["id"]),
        title=row["title"],
        created_at=datetime.fromisoformat(row["created_at"]),
        completed_at=to_datetime(row["completed_at"]),
        goal_id=UUID(row["goal_id"]) if row["goal_id"] else None,
        due_date=to_date(row["due_date"]),
        scheduled_at=row["scheduled_at"],
        show_in_todos=bool(row["show_in_todos"]),
    )
