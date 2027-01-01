"""What Home Life says over MQTT: topics, discovery configs and the state.

This module only builds messages; home_life.mqtt.bridge sends them.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any

from home_life.goals.model import Goal, GoalStatus
from home_life.settings import MqttSettings
from home_life.tasks.model import Task

ONLINE = "online"
OFFLINE = "offline"


@dataclass(frozen=True)
class Topics:
    base: str

    @property
    def availability(self) -> str:
        return f"{self.base}/availability"

    @property
    def state(self) -> str:
        return f"{self.base}/state"

    @property
    def complete_task(self) -> str:
        return f"{self.base}/complete_task"

    @property
    def complete_next_task(self) -> str:
        return f"{self.base}/complete_next_task"


def discovery_messages(settings: MqttSettings) -> dict[str, str]:
    """The Home Assistant discovery payload of each entity, by topic."""
    topics = Topics(settings.instance_id)

    def sensor(key: str, name: str, icon: str, **config: Any) -> tuple[str, str, dict]:
        return "sensor", key, {
            "name": name,
            "icon": icon,
            "state_topic": topics.state,
            "value_template": f"{{{{ value_json.{key} }}}}",
            **config,
        }

    count = {"state_class": "measurement"}
    entities = [
        sensor("open_tasks", "Offene Aufgaben", "mdi:checkbox-blank-outline", **count),
        sensor("due_tasks", "Fällige Aufgaben", "mdi:calendar-alert", **count),
        sensor("active_goals", "Aktive Ziele", "mdi:flag-outline", **count),
        sensor("completed_goals", "Abgeschlossene Ziele", "mdi:flag-checkered", **count),
        sensor(
            "next_task",
            "Nächste Aufgabe",
            "mdi:checkbox-marked-circle-outline",
            # Home Assistant shows a rendered None as "unknown".
            value_template="{{ value_json.next_task.title | default(none) }}",
            json_attributes_topic=topics.state,
            json_attributes_template="{{ value_json.next_task | to_json }}",
        ),
        (
            "button",
            "complete_next_task",
            {
                "name": "Nächste Aufgabe erledigen",
                "icon": "mdi:check",
                "command_topic": topics.complete_next_task,
            },
        ),
    ]
    return {
        f"{settings.discovery_prefix}/{component}/{settings.instance_id}/{key}/config": _dump(
            {
                **config,
                "unique_id": f"{settings.instance_id}_{key}",
                # Independent of the display names.
                "default_entity_id": f"{component}.{settings.instance_id}_{key}".lower(),
                "availability_topic": topics.availability,
                "device": {
                    "identifiers": [settings.instance_id],
                    "name": settings.device_name,
                    "manufacturer": "Home Life",
                },
                "origin": {"name": "Home Life"},
            }
        )
        for component, key, config in entities
    }


def state_message(tasks: Iterable[Task], goals: Iterable[Goal], today: date) -> str:
    goals = list(goals)
    open_tasks = relevant_tasks(tasks, goals)
    task = next_task(open_tasks)
    titles = {goal.id: goal.title for goal in goals}
    statuses = [goal.status for goal in goals]
    return _dump(
        {
            "open_tasks": len(open_tasks),
            "due_tasks": sum(t.due_date is not None and t.due_date <= today for t in open_tasks),
            "active_goals": statuses.count(GoalStatus.ACTIVE),
            "completed_goals": statuses.count(GoalStatus.COMPLETED),
            # Always an object, because Home Assistant uses it as attributes.
            "next_task": {
                "task_id": str(task.id),
                "title": task.title,
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "scheduled_at": task.scheduled_at,
                "goal_id": str(task.goal_id) if task.goal_id else None,
                "goal_title": titles.get(task.goal_id),
            }
            if task
            else {},
        }
    )


def relevant_tasks(tasks: Iterable[Task], goals: Iterable[Goal]) -> list[Task]:
    """Open tasks, without the steps of goals that were archived unfinished."""
    archived = {goal.id for goal in goals if goal.status is GoalStatus.ARCHIVED}
    return [t for t in tasks if not t.is_completed and t.goal_id not in archived]


def next_task(open_tasks: Iterable[Task]) -> Task | None:
    """The task with the earliest deadline or planned day; undated ones come last."""

    def day(task: Task) -> str:
        days = [task.due_date.isoformat()] if task.due_date else []
        if task.scheduled_at:
            days.append(task.scheduled_at[:10])
        return min(days, default="9999-12-31")

    # min() keeps the repository's order, oldest first, for equal days.
    return min(open_tasks, key=day, default=None)


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)
