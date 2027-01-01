from datetime import UTC, datetime, timedelta

import pytest

from home_life.tasks.model import Task
from home_life.titles import MAX_TITLE_LENGTH

NOW = datetime(2026, 1, 1, tzinfo=UTC)
LATER = NOW + timedelta(hours=1)


def test_new_task_is_open_and_title_is_trimmed() -> None:
    task = Task.create("  Water plants ", now=NOW)
    assert task.title == "Water plants"
    assert task.created_at == NOW
    assert not task.is_completed


@pytest.mark.parametrize("title", ["", "  ", "x" * (MAX_TITLE_LENGTH + 1)])
def test_invalid_titles_are_rejected(title: str) -> None:
    with pytest.raises(ValueError):
        Task.create(title, now=NOW)


def test_completing_twice_keeps_first_completion_time() -> None:
    task = Task.create("Water plants", now=NOW).complete(NOW).complete(LATER)
    assert task.completed_at == NOW


def test_reopened_task_can_be_completed_again() -> None:
    task = Task.create("Water plants", now=NOW).complete(NOW).reopen()
    assert not task.is_completed
    assert task.complete(LATER).completed_at == LATER
