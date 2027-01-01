from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from fastapi import APIRouter, FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StrictBool

from home_life.api_types import PatchBody, RequestBody, Schedule, Title
from home_life.tasks.model import HiddenTaskError, Task
from home_life.tasks.repository import DuplicateTaskError, TaskRepository, UnknownGoalError


class CreateTaskRequest(RequestBody):
    title: Title
    goal_id: UUID | None = None
    due_date: date | None = None
    scheduled_at: Schedule | None = None
    # Null or omitted: true without a goal, false with one.
    show_in_todos: StrictBool | None = None


class UpdateTaskRequest(PatchBody):
    nullable = frozenset({"goal_id", "due_date", "scheduled_at"})

    title: Title | None = None
    completed: StrictBool | None = None
    goal_id: UUID | None = None
    due_date: date | None = None
    scheduled_at: Schedule | None = None
    show_in_todos: StrictBool | None = None


class TaskResponse(BaseModel):
    id: UUID
    title: str
    completed: bool
    created_at: datetime
    completed_at: datetime | None
    goal_id: UUID | None
    due_date: date | None
    scheduled_at: str | None
    show_in_todos: bool

    @classmethod
    def from_task(cls, task: Task) -> TaskResponse:
        return cls(
            id=task.id,
            title=task.title,
            completed=task.is_completed,
            created_at=task.created_at,
            completed_at=task.completed_at,
            goal_id=task.goal_id,
            due_date=task.due_date,
            scheduled_at=task.scheduled_at,
            show_in_todos=task.show_in_todos,
        )


class TaskListResponse(BaseModel):
    tasks: list[TaskResponse]


class DuplicateTaskResponse(BaseModel):
    detail: str
    existing_task: TaskResponse


CONFLICT = {status.HTTP_409_CONFLICT: {"model": DuplicateTaskResponse}}


def create_task_router(repository: TaskRepository) -> APIRouter:
    router = APIRouter(prefix="/api/tasks", tags=["tasks"])

    @router.get("")
    def list_tasks(show_in_todos: bool | None = None) -> TaskListResponse:
        return TaskListResponse(
            tasks=[TaskResponse.from_task(task) for task in repository.list(show_in_todos)]
        )

    @router.post("", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
    def create_task(request: CreateTaskRequest) -> TaskResponse:
        task = Task.create(
            request.title,
            now=datetime.now(UTC),
            goal_id=request.goal_id,
            due_date=request.due_date,
            scheduled_at=request.scheduled_at,
            show_in_todos=request.show_in_todos,
        )
        repository.add(task)
        return TaskResponse.from_task(task)

    @router.patch("/{task_id}", responses=CONFLICT)
    def update_task(task_id: UUID, request: UpdateTaskRequest) -> TaskResponse:
        def change(task: Task) -> Task:
            fields = request.changes()
            completed = fields.pop("completed", None)
            task = task.edit(**fields)
            if completed is None:
                return task
            return task.complete(datetime.now(UTC)) if completed else task.reopen()

        task = repository.update(task_id, change)
        if task is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")
        return TaskResponse.from_task(task)

    @router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_task(task_id: UUID) -> None:
        if not repository.delete(task_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Task not found")

    return router


def handle_task_errors(app: FastAPI) -> None:
    @app.exception_handler(DuplicateTaskError)
    def duplicate(_: Request, error: DuplicateTaskError) -> JSONResponse:
        body = DuplicateTaskResponse(
            detail=str(error), existing_task=TaskResponse.from_task(error.existing)
        )
        return JSONResponse(body.model_dump(mode="json"), status.HTTP_409_CONFLICT)

    @app.exception_handler(HiddenTaskError)
    def hidden(_: Request, error: HiddenTaskError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status.HTTP_422_UNPROCESSABLE_CONTENT)

    @app.exception_handler(UnknownGoalError)
    def unknown_goal(_: Request, error: UnknownGoalError) -> JSONResponse:
        return JSONResponse({"detail": "Goal not found"}, status.HTTP_404_NOT_FOUND)
