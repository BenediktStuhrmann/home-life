from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, StrictBool, StringConstraints

from home_life.tasks.model import MAX_TITLE_LENGTH, Task
from home_life.tasks.repository import TaskRepository

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_LENGTH),
]


class CreateTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Title


class UpdateTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    completed: StrictBool


class TaskResponse(BaseModel):
    id: UUID
    title: str
    completed: bool
    created_at: datetime
    completed_at: datetime | None

    @classmethod
    def from_task(cls, task: Task) -> TaskResponse:
        return cls(
            id=task.id,
            title=task.title,
            completed=task.is_completed,
            created_at=task.created_at,
            completed_at=task.completed_at,
        )


class TaskListResponse(BaseModel):
    tasks: list[TaskResponse]


def create_task_router(repository: TaskRepository) -> APIRouter:
    router = APIRouter(prefix="/api/tasks", tags=["tasks"])

    @router.get("")
    def list_tasks() -> TaskListResponse:
        return TaskListResponse(
            tasks=[TaskResponse.from_task(task) for task in repository.list()]
        )

    @router.post("", status_code=status.HTTP_201_CREATED)
    def create_task(request: CreateTaskRequest) -> TaskResponse:
        task = Task.create(request.title, now=datetime.now(UTC))
        repository.add(task)
        return TaskResponse.from_task(task)

    @router.patch("/{task_id}")
    def update_task(task_id: UUID, request: UpdateTaskRequest) -> TaskResponse:
        task = repository.set_completed(task_id, request.completed, now=datetime.now(UTC))
        if task is None:
            raise _not_found()
        return TaskResponse.from_task(task)

    @router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_task(task_id: UUID) -> None:
        if not repository.delete(task_id):
            raise _not_found()

    return router


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
