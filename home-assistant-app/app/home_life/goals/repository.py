from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from uuid import UUID

from home_life.database import Database, to_date, to_datetime, to_text
from home_life.goals.model import Goal, GoalStatus

SELECT = """
    SELECT goals.*,
        (SELECT COUNT(*) FROM tasks WHERE goal_id = goals.id) AS task_count,
        (SELECT COUNT(completed_at) FROM tasks WHERE goal_id = goals.id)
            AS completed_task_count
    FROM goals
"""


class GoalRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    def list(self) -> list[Goal]:
        """All goals, oldest first."""
        with self._database.transaction() as connection:
            rows = connection.execute(SELECT + " ORDER BY created_at, rowid").fetchall()
        return [_to_goal(row) for row in rows]

    def get(self, goal_id: UUID) -> Goal | None:
        with self._database.transaction() as connection:
            return _find(connection, goal_id)

    def add(self, goal: Goal) -> None:
        with self._database.transaction() as connection:
            connection.execute(
                "INSERT INTO goals (id, title, description, status, due_date,"
                " scheduled_at, show_in_todos, created_at, updated_at, completed_at)"
                " VALUES (:id, :title, :description, :status, :due_date,"
                " :scheduled_at, :show_in_todos,"
                " :created_at, :updated_at, :completed_at)",
                _to_row(goal),
            )

    def update(
        self, goal_id: UUID, change: Callable[[Goal], Goal], now: datetime
    ) -> Goal | None:
        """Apply a change and return the result, or None if the goal does not exist."""
        with self._database.transaction() as connection:
            before = _find(connection, goal_id)
            if before is None:
                return None
            goal = change(before)
            if goal != before:
                goal = replace(goal, updated_at=now)
            connection.execute(
                "UPDATE goals SET title = :title, description = :description,"
                " status = :status, due_date = :due_date,"
                " scheduled_at = :scheduled_at, show_in_todos = :show_in_todos,"
                " updated_at = :updated_at, completed_at = :completed_at WHERE id = :id",
                _to_row(goal),
            )
        return goal

    def delete(self, goal_id: UUID) -> bool:
        """Delete a goal and its tasks; return whether it existed."""
        with self._database.transaction() as connection:
            cursor = connection.execute("DELETE FROM goals WHERE id = ?", (str(goal_id),))
        return cursor.rowcount > 0


def _find(connection: sqlite3.Connection, goal_id: UUID) -> Goal | None:
    row = connection.execute(SELECT + " WHERE id = ?", (str(goal_id),)).fetchone()
    return _to_goal(row) if row else None


def _to_row(goal: Goal) -> dict[str, str | bool | None]:
    return {
        "id": str(goal.id),
        "title": goal.title,
        "description": goal.description,
        "status": goal.status.value,
        "due_date": goal.due_date.isoformat() if goal.due_date else None,
        "scheduled_at": goal.scheduled_at,
        "show_in_todos": goal.show_in_todos,
        "created_at": to_text(goal.created_at),
        "updated_at": to_text(goal.updated_at),
        "completed_at": to_text(goal.completed_at),
    }


def _to_goal(row: sqlite3.Row) -> Goal:
    return Goal(
        id=UUID(row["id"]),
        title=row["title"],
        description=row["description"],
        status=GoalStatus(row["status"]),
        due_date=to_date(row["due_date"]),
        scheduled_at=row["scheduled_at"],
        show_in_todos=bool(row["show_in_todos"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        updated_at=datetime.fromisoformat(row["updated_at"]),
        completed_at=to_datetime(row["completed_at"]),
        task_count=row["task_count"],
        completed_task_count=row["completed_task_count"],
    )
