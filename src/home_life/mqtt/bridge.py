"""Keeps Home Assistant up to date over MQTT and executes its commands.

Two background threads keep all of this away from the web server: paho's network thread,
which also reconnects, and a worker that does everything touching the database. Callbacks
only hand jobs to the worker.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime
from functools import partial
from queue import Empty, SimpleQueue
from threading import Thread
from typing import Any
from uuid import UUID

from paho.mqtt.client import Client, MQTTMessage
from paho.mqtt.enums import CallbackAPIVersion
from pydantic import ValidationError

from home_life.api_types import RequestBody
from home_life.goals.repository import GoalRepository
from home_life.mqtt.messages import (
    OFFLINE,
    ONLINE,
    Topics,
    discovery_messages,
    next_task,
    relevant_tasks,
    state_message,
)
from home_life.settings import MqttSettings
from home_life.tasks.repository import TaskRepository

# Also moves tasks into "due" after midnight.
REFRESH_SECONDS = 60
MAX_RECONNECT_SECONDS = 60
STOP_SECONDS = 3

logger = logging.getLogger(__name__)


class CompleteTaskCommand(RequestBody):
    task_id: UUID


def create_client() -> Client:
    return Client(CallbackAPIVersion.VERSION2)


class MqttBridge:
    def __init__(
        self,
        settings: MqttSettings,
        tasks: TaskRepository,
        goals: GoalRepository,
        refresh_seconds: float = REFRESH_SECONDS,
    ) -> None:
        self._settings = settings
        self._topics = Topics(settings.instance_id)
        self._tasks = tasks
        self._goals = goals
        self._refresh_seconds = refresh_seconds
        self._jobs: SimpleQueue[Callable[[], None] | None] = SimpleQueue()
        self._worker = Thread(target=self._work, name="home-life-mqtt", daemon=True)
        self._problem_logged = False

        self._client = client = create_client()
        if settings.username:
            client.username_pw_set(settings.username, settings.password or None)
        # The broker announces this by itself when the connection is lost.
        client.will_set(self._topics.availability, OFFLINE, qos=1, retain=True)
        client.reconnect_delay_set(min_delay=1, max_delay=MAX_RECONNECT_SECONDS)
        client.on_connect = self._on_connect
        client.on_connect_fail = self._on_connect_fail
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message

    def start(self) -> None:
        """Connect in the background; an unreachable broker is retried forever."""
        self._client.connect_async(self._settings.host, self._settings.port)
        self._worker.start()
        self._client.loop_start()

    def stop(self) -> None:
        self._jobs.put(None)
        if self._worker.is_alive():
            self._worker.join(STOP_SECONDS)
        if self._client.is_connected():
            # A clean disconnect does not trigger the last will.
            try:
                self._publish(self._topics.availability, OFFLINE).wait_for_publish(STOP_SECONDS)
            except (RuntimeError, ValueError):
                pass  # The connection was lost just now, so the last will applies.
        self._client.disconnect()
        self._client.loop_stop()

    def refresh(self) -> None:
        """Publish the current state soon. Never blocks or fails."""
        self._jobs.put(self._publish_state)

    # Worker thread

    def _work(self) -> None:
        while True:
            try:
                job = self._jobs.get(timeout=self._refresh_seconds)
            except Empty:
                job = self._publish_state
            if job is None:
                return
            try:
                job()
            except Exception:
                logger.exception("MQTT: a background job failed")

    def _announce(self) -> None:
        for topic, payload in discovery_messages(self._settings).items():
            self._publish(topic, payload)
        self._publish_state()
        self._publish(self._topics.availability, ONLINE)

    def _publish_state(self) -> None:
        # Nothing to catch up on later: connecting publishes the current state.
        if self._client.is_connected():
            # Local time, as for the deadlines in the UI.
            state = state_message(self._tasks.list(), self._goals.list(), date.today())
            self._publish(self._topics.state, state)

    def _publish(self, topic: str, payload: str) -> Any:
        # QoS 0 is not queued while offline, so no outdated state is sent later.
        return self._client.publish(topic, payload, qos=0, retain=True)

    def _complete_task(self, payload: bytes) -> None:
        try:
            task_id = CompleteTaskCommand.model_validate_json(payload).task_id
        except ValidationError as error:
            reason = error.errors()[0]["msg"]
            logger.warning('MQTT: ignored a command, expected {"task_id": "..."}: %s', reason)
            return
        self._complete(task_id)

    def _complete_next_task(self) -> None:
        task = next_task(relevant_tasks(self._tasks.list(), self._goals.list()))
        if task is None:
            logger.info("MQTT: there is no open task to complete")
            return
        self._complete(task.id)

    def _complete(self, task_id: UUID) -> None:
        # The database reports the change, which publishes the new state.
        task = self._tasks.update(task_id, lambda task: task.complete(datetime.now(UTC)))
        if task is None:
            logger.warning("MQTT: cannot complete task %s, it does not exist", task_id)
        else:
            logger.info("MQTT: completed task %s", task_id)

    # paho's network thread

    def _on_connect(
        self, client: Client, userdata: Any, flags: Any, reason_code: Any, properties: Any
    ) -> None:
        if reason_code.is_failure:
            self._log_problem(f"the broker refused the connection ({reason_code})")
            return
        self._problem_logged = False
        logger.info("MQTT: connected to %s:%s", self._settings.host, self._settings.port)
        # Completing the next task twice would complete two tasks, so that command must
        # not use QoS 1, which can deliver a message more than once.
        client.subscribe([(self._topics.complete_task, 1), (self._topics.complete_next_task, 0)])
        self._jobs.put(self._announce)

    def _on_connect_fail(self, client: Client, userdata: Any) -> None:
        self._log_problem("the broker cannot be reached")

    def _on_disconnect(
        self, client: Client, userdata: Any, flags: Any, reason_code: Any, properties: Any
    ) -> None:
        if reason_code.is_failure:
            self._log_problem(f"the connection was lost ({reason_code})")

    def _on_message(self, client: Client, userdata: Any, message: MQTTMessage) -> None:
        if message.retain:
            # It would be executed again after every reconnect.
            logger.warning("MQTT: ignored a retained command on %s", message.topic)
        elif message.topic == self._topics.complete_task:
            self._jobs.put(partial(self._complete_task, message.payload))
        elif message.topic == self._topics.complete_next_task:
            self._jobs.put(self._complete_next_task)

    def _log_problem(self, problem: str) -> None:
        """Log only the first of the many failures while the broker is away."""
        if not self._problem_logged:
            self._problem_logged = True
            logger.warning(
                "MQTT: %s. Retrying in the background; the web UI is not affected.", problem
            )
