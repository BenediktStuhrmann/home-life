from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID, uuid4

MAX_TITLE_LENGTH = 200


@dataclass(frozen=True)
class Task:
    id: UUID
    title: str
    created_at: datetime
    completed_at: datetime | None = None

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("Task title must not be blank")
        if len(self.title) > MAX_TITLE_LENGTH:
            raise ValueError(f"Task title must be at most {MAX_TITLE_LENGTH} characters")

    @classmethod
    def create(cls, title: str, now: datetime) -> Task:
        return cls(id=uuid4(), title=title.strip(), created_at=now)

    @property
    def is_completed(self) -> bool:
        return self.completed_at is not None

    def complete(self, now: datetime) -> Task:
        """Completing twice keeps the original completion time."""
        return self if self.is_completed else replace(self, completed_at=now)

    def reopen(self) -> Task:
        return replace(self, completed_at=None)
