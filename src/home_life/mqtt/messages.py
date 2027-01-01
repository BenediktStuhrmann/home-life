"""What Home Life says over MQTT: topics, discovery configs and the state.

This module only builds messages; home_life.mqtt.bridge sends them.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Any
from uuid import UUID

from home_life.goals.model import Goal, GoalStatus
from home_life.settings import MqttSettings
from home_life.tasks.model import Task

ONLINE = "online"
OFFLINE = "offline"

# Identifies the switch of a task or goal in topics, unique IDs and entity IDs.
ITEM_KEY_PATTERN = r"(?:task|goal)_[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}"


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

    @property
    def set_task(self) -> str:
        return f"{self.base}/set_task"

    @property
    def set_goal(self) -> str:
        return f"{self.base}/set_goal"

    def item_state(self, key: str) -> str:
        return f"{self.base}/{key}/state"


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
        _config_topic(settings, component, key): _config(settings, component, key, config)
        for component, key, config in entities
    }


def item_messages(
    settings: MqttSettings, tasks: Iterable[Task], goals: Iterable[Goal]
) -> dict[str, dict[str, str]]:
    """Discovery config and state, by topic, of the switch of each task and goal.

    The outer key identifies the switch. Archived goals and their steps have none.
    """
    topics = Topics(settings.instance_id)
    shown_goals = {goal.id: goal for goal in goals if goal.status is not GoalStatus.ARCHIVED}
    items = {}

    def add(
        kind: str, item_id: UUID, name: str, icon: str, command_topic: str,
        is_completed: bool, attributes: dict[str, Any],
    ) -> None:  # fmt: skip
        key = f"{kind}_{item_id}"
        id_field = f"{kind}_id"

        def command(completed: bool) -> str:
            return _dump({id_field: str(item_id), "completed": completed})

        config = {
            "name": name,
            "icon": icon,
            "command_topic": command_topic,
            "payload_on": command(True),
            "payload_off": command(False),
            "state_topic": topics.item_state(key),
            "state_on": "ON",
            "state_off": "OFF",
            # The defaults accept the empty message that clears a removed item.
            "value_template": "{{ (value_json | default({})).state | default('') }}",
            "json_attributes_topic": topics.item_state(key),
            "json_attributes_template": (
                "{{ (value_json | default({})).attributes | default({}) | to_json }}"
            ),
        }
        state = {
            "state": "ON" if is_completed else "OFF",
            "attributes": {id_field: str(item_id), **attributes},
        }
        items[key] = {
            _config_topic(settings, "switch", key): _config(settings, "switch", key, config),
            topics.item_state(key): _dump(state),
        }

    for goal in shown_goals.values():
        add(
            "goal", goal.id, f"Ziel: {goal.title}", "mdi:flag-checkered", topics.set_goal,
            goal.status is GoalStatus.COMPLETED,
            {
                "title": goal.title,
                "status": goal.status.value,
                "progress_percent": goal.progress_percent,
                "task_count": goal.task_count,
                "completed_task_count": goal.completed_task_count,
                "due_date": goal.due_date.isoformat() if goal.due_date else None,
                "scheduled_at": goal.scheduled_at,
            },
        )  # fmt: skip
    for task in tasks:
        goal = shown_goals.get(task.goal_id)
        if task.goal_id and not goal:
            continue
        add(
            "task", task.id, f"{task.title} ({goal.title})" if goal else task.title,
            "mdi:checkbox-marked-circle-outline", topics.set_task, task.is_completed,
            {
                "title": task.title,
                "goal_id": str(goal.id) if goal else None,
                "goal_title": goal.title if goal else None,
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "scheduled_at": task.scheduled_at,
                "show_in_todos": task.show_in_todos,
            },
        )  # fmt: skip
    return items


def item_config_filter(settings: MqttSettings) -> str:
    """Subscription to the discovery configs of all switches of this instance."""
    return _config_topic(settings, "switch", "+")


def item_key(settings: MqttSettings, config_topic: str) -> str | None:
    """The switch a discovery topic belongs to, or None if it is not a task or goal."""
    prefix, suffix = _config_topic(settings, "switch", "+").split("+")
    match = re.fullmatch(
        re.escape(prefix) + f"({ITEM_KEY_PATTERN})" + re.escape(suffix), config_topic
    )
    return match[1] if match else None


def item_removal_messages(settings: MqttSettings, key: str) -> dict[str, str]:
    """Empty retained messages delete the entity and what the broker stored for it."""
    # The config goes last: as long as it exists, an interrupted removal is repeated.
    return {
        Topics(settings.instance_id).item_state(key): "",
        _config_topic(settings, "switch", key): "",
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


def _config_topic(settings: MqttSettings, component: str, key: str) -> str:
    return f"{settings.discovery_prefix}/{component}/{settings.instance_id}/{key}/config"


def _config(settings: MqttSettings, component: str, key: str, config: dict[str, Any]) -> str:
    """A discovery payload: the entity's own config plus what all entities share."""
    entity_id = f"{component}.{settings.instance_id}_{key.replace('-', '_')}"
    return _dump(
        {
            **config,
            "unique_id": f"{settings.instance_id}_{key}",
            # Independent of the display names.
            "default_entity_id": entity_id.lower(),
            "availability_topic": Topics(settings.instance_id).availability,
            "device": {
                "identifiers": [settings.instance_id],
                "name": settings.device_name,
                "manufacturer": "Home Life",
            },
            "origin": {"name": "Home Life"},
        }
    )


def _dump(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)
