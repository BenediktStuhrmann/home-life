from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from home_life.titles import check_title, normalize_title


class HiddenTaskError(ValueError):
    """A task without a goal would be hidden everywhere."""

    def __init__(self) -> None:
        super().__init__("A task without a goal is always shown in the to-dos")


@dataclass(frozen=True)
class Task:
    id: UUID
    title: str
    created_at: datetime
    completed_at: datetime | None = None
    goal_id: UUID | None = None
    due_date: date | None = None
    # See home_life.schedule for the format. Independent of due_date.
    scheduled_at: str | None = None
    show_in_todos: bool = True

    def __post_init__(self) -> None:
        check_title(self.title)
        if self.goal_id is None and not self.show_in_todos:
            raise HiddenTaskError

    @classmethod
    def create(
        cls,
        title: str,
        now: datetime,
        goal_id: UUID | None = None,
        due_date: date | None = None,
        scheduled_at: str | None = None,
        show_in_todos: bool | None = None,
    ) -> Task:
        """By default, only tasks without a goal are shown in the to-dos."""
        if show_in_todos is None:
            show_in_todos = goal_id is None
        return cls(
            id=uuid4(),
            title=title.strip(),
            created_at=now,
            goal_id=goal_id,
            due_date=due_date,
            scheduled_at=scheduled_at,
            show_in_todos=show_in_todos,
        )

    def edit(self, **fields: Any) -> Task:
        """Change fields. Unlinking a task from its goal moves it to the to-dos."""
        if fields.get("goal_id", self.goal_id) is None:
            fields.setdefault("show_in_todos", True)
        return replace(self, **fields)

    @property
    def is_completed(self) -> bool:
        return self.completed_at is not None

    @property
    def duplicate_key(self) -> tuple[UUID | None, str]:
        """No two tasks may share this: the scope (goal or none) and normalized title."""
        return self.goal_id, normalize_title(self.title)

    def complete(self, now: datetime) -> Task:
        """Completing twice keeps the original completion time."""
        return self if self.is_completed else replace(self, completed_at=now)

    def reopen(self) -> Task:
        return replace(self, completed_at=None)
