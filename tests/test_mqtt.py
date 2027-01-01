"""The MQTT bridge, with a fake client instead of a broker."""

import json
import logging
import time
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from paho.mqtt.client import Client

from home_life.mqtt import bridge as bridge_module
from home_life.settings import MqttSettings, Settings, load_mqtt_settings
from home_life.web import create_app

MQTT = MqttSettings(host="broker.test", username="user", password="s3cret")
SUCCESS = SimpleNamespace(is_failure=False)


class Failure(str):
    is_failure = True


class FakeClient:
    """Behaves like paho's client; the test plays the broker."""

    def __init__(self) -> None:
        # Fails on methods that the real client does not have.
        self.mock = Mock(spec=Client)
        self.connected = False
        self.published: list[tuple[str, str]] = []
        self.mock.is_connected.side_effect = lambda: self.connected
        self.mock.publish.side_effect = self._publish

    def _publish(self, topic: str, payload: str, qos: int, retain: bool) -> Mock:
        assert retain
        self.published.append((topic, payload))
        return Mock()

    def connect(self) -> None:
        self.connected = True
        self.mock.on_connect(self.mock, None, None, SUCCESS, None)

    def lose_connection(self) -> None:
        self.connected = False
        self.mock.on_disconnect(self.mock, None, None, Failure("Keep alive timeout"), None)

    def send(self, topic: str, payload: str = "PRESS", retain: bool = False) -> None:
        message = SimpleNamespace(topic=topic, payload=payload.encode(), retain=retain)
        self.mock.on_message(self.mock, None, message)

    def last(self, topic: str) -> str | None:
        return next((p for t, p in reversed(self.published) if t == topic), None)

    @property
    def state(self) -> dict[str, Any]:
        return json.loads(self.last("home_life/state") or "{}")


def wait_until(condition: Callable[[], Any]) -> None:
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.005)


@pytest.fixture
def broker(monkeypatch: pytest.MonkeyPatch) -> FakeClient:
    fake = FakeClient()
    monkeypatch.setattr(bridge_module, "create_client", lambda: fake.mock)
    return fake


@pytest.fixture
def web(tmp_path: Path, broker: FakeClient) -> Iterator[TestClient]:
    with TestClient(create_app(Settings(data_dir=tmp_path, mqtt=MQTT))) as client:
        yield client


@pytest.fixture
def connected(web: TestClient, broker: FakeClient) -> TestClient:
    broker.connect()
    wait_until(lambda: broker.last("home_life/availability") == "online")
    return web


def add_task(web: TestClient, title: str, **fields: Any) -> str:
    return web.post("/api/tasks", json={"title": title, **fields}).json()["id"]


def is_completed(web: TestClient, task_id: str) -> bool:
    tasks = web.get("/api/tasks").json()["tasks"]
    return next(task["completed"] for task in tasks if task["id"] == task_id)


def test_connection_setup(web: TestClient, broker: FakeClient) -> None:
    broker.mock.connect_async.assert_called_once_with("broker.test", 1883)
    broker.mock.username_pw_set.assert_called_once_with("user", "s3cret")
    broker.mock.will_set.assert_called_once_with(
        "home_life/availability", "offline", qos=1, retain=True
    )
    broker.mock.loop_start.assert_called_once_with()


def test_discovery(connected: TestClient, broker: FakeClient) -> None:
    configs = {t: json.loads(p) for t, p in broker.published if t.endswith("/config")}
    assert set(configs) == {
        "homeassistant/sensor/home_life/open_tasks/config",
        "homeassistant/sensor/home_life/due_tasks/config",
        "homeassistant/sensor/home_life/active_goals/config",
        "homeassistant/sensor/home_life/completed_goals/config",
        "homeassistant/sensor/home_life/next_task/config",
        "homeassistant/button/home_life/complete_next_task/config",
    }
    for topic, config in configs.items():
        component, key = topic.split("/")[1], topic.split("/")[3]
        assert config["unique_id"] == f"home_life_{key}"
        assert config["default_entity_id"] == f"{component}.home_life_{key}"
        assert config["availability_topic"] == "home_life/availability"
        assert config["device"]["identifiers"] == ["home_life"]
        assert config["device"]["name"] == "Home Life"
        if component == "sensor":
            assert config["state_topic"] == "home_life/state"
    button = configs["homeassistant/button/home_life/complete_next_task/config"]
    assert button["name"] == "Nächste Aufgabe erledigen"
    assert button["command_topic"] == "home_life/complete_next_task"


def test_prefix_and_instance_are_configurable() -> None:
    settings = MqttSettings("h", discovery_prefix="ha/x", instance_id="Flat-2", device_name="Flat")
    messages = bridge_module.discovery_messages(settings)
    config = json.loads(messages["ha/x/sensor/Flat-2/open_tasks/config"])
    assert config["unique_id"] == "Flat-2_open_tasks"
    assert config["state_topic"] == "Flat-2/state"
    assert config["device"]["name"] == "Flat"


def test_state_follows_changes(connected: TestClient, broker: FakeClient) -> None:
    assert broker.state == {
        "open_tasks": 0, "due_tasks": 0, "active_goals": 0, "completed_goals": 0,
        "next_task": {},
    }  # fmt: skip
    today = date.today()
    tomorrow = (today + timedelta(days=1)).isoformat()
    goal = connected.post("/api/goals", json={"title": "Küche"}).json()["id"]
    done = connected.post("/api/goals", json={"title": "Bad"}).json()["id"]
    connected.patch(f"/api/goals/{done}", json={"status": "completed"})
    add_task(connected, "Undated")
    add_task(connected, "Tomorrow", due_date=tomorrow)
    step = add_task(
        connected, "Step", goal_id=goal, due_date=today.isoformat(), scheduled_at=f"{tomorrow}T18:30"
    )
    wait_until(lambda: broker.state["open_tasks"] == 3)
    assert broker.state == {
        "open_tasks": 3, "due_tasks": 1, "active_goals": 1, "completed_goals": 1,
        "next_task": {
            "task_id": step, "title": "Step", "due_date": today.isoformat(),
            "scheduled_at": f"{tomorrow}T18:30", "goal_id": goal, "goal_title": "Küche",
        },
    }  # fmt: skip

    connected.patch(f"/api/goals/{goal}", json={"status": "archived"})
    wait_until(lambda: broker.state["open_tasks"] == 2)
    assert broker.state["next_task"]["title"] == "Tomorrow"


def test_reading_publishes_nothing(connected: TestClient, broker: FakeClient) -> None:
    before = len(broker.published)
    connected.get("/api/tasks")
    connected.get("/health")
    add_task(connected, "Task")
    wait_until(lambda: broker.state["open_tasks"] == 1)
    assert len(broker.published) == before + 1


def test_periodic_refresh(broker: FakeClient) -> None:
    tasks, goals = Mock(), Mock()
    tasks.list.return_value = goals.list.return_value = []
    bridge = bridge_module.MqttBridge(MQTT, tasks, goals, refresh_seconds=0.01)
    bridge.start()
    broker.connect()
    wait_until(lambda: [t for t, _ in broker.published].count("home_life/state") >= 3)
    bridge.stop()


def test_complete_task(connected: TestClient, broker: FakeClient) -> None:
    task = add_task(connected, "Task")
    wait_until(lambda: broker.state["open_tasks"] == 1)
    broker.send("home_life/complete_task", json.dumps({"task_id": task}))
    wait_until(lambda: broker.state["open_tasks"] == 0)
    assert is_completed(connected, task)


def test_bad_commands_are_logged_and_survived(
    connected: TestClient, broker: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    unknown = str(uuid4())
    for payload in (json.dumps({"task_id": unknown}), "not json", '{"task_id": 5}', "{}", "[]"):
        broker.send("home_life/complete_task", payload)
    task = add_task(connected, "Task")
    broker.send("home_life/complete_task", json.dumps({"task_id": task}))
    wait_until(lambda: is_completed(connected, task))
    assert f"cannot complete task {unknown}, it does not exist" in caplog.text
    assert caplog.text.count("ignored a command") == 4


def test_complete_next_task(connected: TestClient, broker: FakeClient) -> None:
    other = add_task(connected, "Undated")
    first = add_task(connected, "Dated", due_date="2027-01-01")
    broker.send("home_life/complete_next_task")
    wait_until(lambda: is_completed(connected, first))
    assert not is_completed(connected, other)
    wait_until(lambda: broker.state.get("next_task", {}).get("title") == "Undated")


def test_next_task_command_without_open_tasks(
    connected: TestClient, broker: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    broker.send("home_life/complete_next_task")
    wait_until(lambda: "no open task" in caplog.text)


def test_commands_are_never_executed_twice(connected: TestClient, broker: FakeClient) -> None:
    """Neither retained commands nor QoS 1 redelivery may complete another task."""
    broker.mock.subscribe.assert_called_once_with(
        [("home_life/complete_task", 1), ("home_life/complete_next_task", 0)]
    )
    task = add_task(connected, "Task")
    broker.send("home_life/complete_next_task", retain=True)
    broker.send("home_life/complete_task", json.dumps({"task_id": str(uuid4())}))
    add_task(connected, "Later")
    wait_until(lambda: broker.state["open_tasks"] == 2)
    assert not is_completed(connected, task)


def test_unavailable_broker_does_not_affect_the_web_app(
    web: TestClient, broker: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    for _ in range(3):
        broker.mock.on_connect_fail(broker.mock, None)
    add_task(web, "Offline")
    assert web.get("/health").status_code == 200
    assert broker.published == []
    assert caplog.text.count("cannot be reached") == 1

    broker.connect()
    wait_until(lambda: broker.last("home_life/availability") == "online")
    assert broker.state["next_task"]["title"] == "Offline"


def test_reconnect_announces_everything_again(
    connected: TestClient, broker: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    broker.lose_connection()
    assert "connection was lost" in caplog.text
    broker.published.clear()
    add_task(connected, "Meanwhile")
    broker.connect()
    wait_until(lambda: broker.last("home_life/availability") == "online")
    assert sum(topic.endswith("/config") for topic, _ in broker.published) == 6
    assert broker.state["open_tasks"] == 1
    assert broker.mock.subscribe.call_count == 2


def test_refused_login_does_not_reveal_the_password(
    web: TestClient, broker: FakeClient, caplog: pytest.LogCaptureFixture
) -> None:
    broker.mock.on_connect(broker.mock, None, None, Failure("Not authorized"), None)
    assert "Not authorized" in caplog.text
    assert "s3cret" not in caplog.text + repr(MQTT) + repr(Settings(mqtt=MQTT))
    broker.mock.subscribe.assert_not_called()


def test_shutdown_reports_offline(tmp_path: Path, broker: FakeClient) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path, mqtt=MQTT))):
        broker.connect()
    assert broker.published[-1] == ("home_life/availability", "offline")
    broker.mock.disconnect.assert_called_once_with()
    broker.mock.loop_stop.assert_called_once_with()


def test_failing_start_does_not_break_the_web_app(tmp_path: Path, broker: FakeClient) -> None:
    broker.mock.connect_async.side_effect = ValueError("Invalid host")
    with TestClient(create_app(Settings(data_dir=tmp_path, mqtt=MQTT))) as web:
        add_task(web, "Task")
        assert web.get("/health").status_code == 200


def test_disabled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bridge = Mock()
    monkeypatch.setattr("home_life.web.MqttBridge", bridge)
    with TestClient(create_app(Settings(data_dir=tmp_path))) as web:
        add_task(web, "Task")
    bridge.assert_not_called()


def test_options_file(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    file = tmp_path / "options.json"

    def load(options: Any) -> MqttSettings | None:
        file.write_text(json.dumps(options), encoding="utf-8")
        return load_mqtt_settings(file)

    options = {
        "mqtt_enabled": True, "mqtt_host": "core-mosquitto", "mqtt_port": 1884,
        "mqtt_username": "user", "mqtt_password": " s3cret ", "mqtt_discovery_prefix": "ha/",
        "mqtt_instance_id": "flat", "mqtt_device_name": "Wohnung",
    }  # fmt: skip
    assert load(options) == MqttSettings(
        "core-mosquitto", 1884, "user", " s3cret ", "ha", "flat", "Wohnung"
    )
    assert load({"mqtt_enabled": True, "mqtt_host": "h"}) == MqttSettings("h")
    assert load({**options, "mqtt_enabled": False}) is None
    assert load({}) is None
    assert caplog.text == ""

    for wrong in (
        {"mqtt_host": ""}, {"mqtt_port": "x"}, {"mqtt_port": 0}, {"mqtt_port": None},
        {"mqtt_discovery_prefix": "a/#"}, {"mqtt_instance_id": "a/b"}, {"mqtt_device_name": ""},
    ):  # fmt: skip
        caplog.clear()
        assert load({**options, **wrong}) is None
        assert "MQTT is off" in caplog.text
        assert "s3cret" not in caplog.text
    assert load([]) is None
    file.write_text("{", encoding="utf-8")
    assert load_mqtt_settings(file) is None
    assert load_mqtt_settings(tmp_path / "missing.json") is None


def test_settings_from_env_use_the_options_file(tmp_path: Path) -> None:
    file = tmp_path / "options.json"
    file.write_text('{"mqtt_enabled": true, "mqtt_host": "h"}', encoding="utf-8")
    assert Settings.from_env({"HOME_LIFE_OPTIONS_FILE": str(file)}).mqtt == MqttSettings("h")
