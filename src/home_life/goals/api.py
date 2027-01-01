from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Annotated, Any, Self
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    Field,
    StrictBool,
    StringConstraints,
    computed_field,
)

from home_life.api_types import PatchBody, RequestBody, Schedule, Title
from home_life.goals.model import MAX_DESCRIPTION_LENGTH, Goal, GoalStatus
from home_life.goals.repository import GoalRepository
from home_life.tasks.api import TaskResponse
from home_life.tasks.repository import TaskRepository

# A blank description is stored as null.
Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=MAX_DESCRIPTION_LENGTH),
    AfterValidator(lambda text: text or None),
]

# "target_date" is the former name, still accepted from older clients.
DueDate = Annotated[
    date | None, Field(validation_alias=AliasChoices("due_date", "target_date"))
]


class CreateGoalRequest(RequestBody):
    title: Title
    description: Description | None = None
    due_date: DueDate = None
    scheduled_at: Schedule | None = None
    show_in_todos: StrictBool = False


class UpdateGoalRequest(PatchBody):
    nullable = frozenset({"description", "due_date", "scheduled_at"})

    title: Title | None = None
    description: Description | None = None
    status: GoalStatus | None = None
    due_date: DueDate = None
    scheduled_at: Schedule | None = None
    show_in_todos: StrictBool | None = None


class GoalResponse(BaseModel):
    id: UUID
    title: str
    description: str | None
    status: GoalStatus
    due_date: date | None
    scheduled_at: str | None
    show_in_todos: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    task_count: int
    completed_task_count: int
    progress_percent: int

    @computed_field(json_schema_extra={"deprecated": True})
    def target_date(self) -> date | None:
        """The former name of due_date."""
        return self.due_date

    @classmethod
    def from_goal(cls, goal: Goal, **extra: Any) -> Self:
        return cls(
            id=goal.id,
            title=goal.title,
            description=goal.description,
            status=goal.status,
            due_date=goal.due_date,
            scheduled_at=goal.scheduled_at,
            show_in_todos=goal.show_in_todos,
            created_at=goal.created_at,
            updated_at=goal.updated_at,
            completed_at=goal.completed_at,
            task_count=goal.task_count,
            completed_task_count=goal.completed_task_count,
            progress_percent=goal.progress_percent,
            **extra,
        )


class GoalDetailResponse(GoalResponse):
    tasks: list[TaskResponse]


class GoalListResponse(BaseModel):
    goals: list[GoalResponse]


def create_goal_router(goals: GoalRepository, tasks: TaskRepository) -> APIRouter:
    router = APIRouter(prefix="/api/goals", tags=["goals"])

    @router.get("")
    def list_goals() -> GoalListResponse:
        return GoalListResponse(goals=[GoalResponse.from_goal(g) for g in goals.list()])

    @router.post("", status_code=status.HTTP_201_CREATED)
    def create_goal(request: CreateGoalRequest) -> GoalResponse:
        goal = Goal.create(
            request.title,
            now=datetime.now(UTC),
            description=request.description,
            due_date=request.due_date,
            scheduled_at=request.scheduled_at,
            show_in_todos=request.show_in_todos,
        )
        goals.add(goal)
        return GoalResponse.from_goal(goal)

    @router.get("/{goal_id}")
    def get_goal(goal_id: UUID) -> GoalDetailResponse:
        goal = goals.get(goal_id)
        if goal is None:
            raise _not_found()
        return GoalDetailResponse.from_goal(
            goal, tasks=[TaskResponse.from_task(t) for t in tasks.list_for_goal(goal_id)]
        )

    @router.patch("/{goal_id}")
    def update_goal(goal_id: UUID, request: UpdateGoalRequest) -> GoalResponse:
        now = datetime.now(UTC)

        def change(goal: Goal) -> Goal:
            fields = request.changes()
            new_status = fields.pop("status", None)
            goal = replace(goal, **fields)
            return goal.with_status(new_status, now) if new_status else goal

        goal = goals.update(goal_id, change, now)
        if goal is None:
            raise _not_found()
        return GoalResponse.from_goal(goal)

    @router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_goal(goal_id: UUID) -> None:
        """Also deletes the goal's tasks. Archive a goal to keep them."""
        if not goals.delete(goal_id):
            raise _not_found()

    return router


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Goal not found")
