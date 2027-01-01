from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from home_life.titles import check_title

MAX_DESCRIPTION_LENGTH = 2000


class GoalStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    ARCHIVED = "archived"


@dataclass(frozen=True)
class Goal:
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    description: str | None = None
    status: GoalStatus = GoalStatus.ACTIVE
    due_date: date | None = None
    # See home_life.schedule for the format. Independent of due_date.
    scheduled_at: str | None = None
    # Lists the goal itself as a to-do; ticking it off completes the goal.
    show_in_todos: bool = False
    # Survives archiving, so that an archived goal still counts as completed.
    completed_at: datetime | None = None
    # Derived from the linked tasks when loading; never stored.
    task_count: int = 0
    completed_task_count: int = 0

    def __post_init__(self) -> None:
        check_title(self.title)

    @classmethod
    def create(
        cls,
        title: str,
        now: datetime,
        description: str | None = None,
        due_date: date | None = None,
        scheduled_at: str | None = None,
        show_in_todos: bool = False,
    ) -> Goal:
        return cls(
            id=uuid4(),
            title=title.strip(),
            created_at=now,
            updated_at=now,
            description=description,
            due_date=due_date,
            scheduled_at=scheduled_at,
            show_in_todos=show_in_todos,
        )

    @property
    def progress_percent(self) -> int:
        """Share of completed tasks; without tasks, all or nothing."""
        if self.task_count:
            # Rounding down reserves 100 for "everything is done".
            return self.completed_task_count * 100 // self.task_count
        return 100 if self.completed_at else 0

    def with_status(self, status: GoalStatus, now: datetime) -> Goal:
        completed_at = self.completed_at
        if status is GoalStatus.ACTIVE:
            completed_at = None
        elif status is GoalStatus.COMPLETED:
            completed_at = completed_at or now
        return replace(self, status=status, completed_at=completed_at)
