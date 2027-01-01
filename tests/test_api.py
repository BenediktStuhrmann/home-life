import sqlite3
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from home_life.settings import Settings
from home_life.web import create_app


def create(client: TestClient, title: str) -> dict:
    response = client.post("/api/tasks", json={"title": title})
    assert response.status_code == 201
    return response.json()


def set_completed(client: TestClient, task: dict, completed: bool) -> dict:
    response = client.patch(f"/api/tasks/{task['id']}", json={"completed": completed})
    assert response.status_code == 200
    return response.json()


def titles(client: TestClient) -> list[str]:
    return [task["title"] for task in client.get("/api/tasks").json()["tasks"]]


def test_create_and_list(client: TestClient) -> None:
    assert client.get("/api/tasks").json() == {"tasks": []}
    task = create(client, "  Buy milk ")
    assert task.keys() == {
        "id", "title", "completed", "created_at", "completed_at", "goal_id", "due_date",
        "scheduled_at", "show_in_todos",
    }  # fmt: skip
    assert task["goal_id"] is None
    assert task["due_date"] is None
    assert task["scheduled_at"] is None
    assert task["show_in_todos"] is True
    assert task["title"] == "Buy milk"
    assert task["completed"] is False
    assert task["completed_at"] is None
    assert client.get("/api/tasks").json() == {"tasks": [task]}


def test_complete_and_reopen(client: TestClient) -> None:
    task = create(client, "Buy milk")
    completed = set_completed(client, task, True)
    assert completed["completed"] is True
    assert completed["completed_at"] is not None
    assert client.get("/api/tasks").json() == {"tasks": [completed]}
    assert set_completed(client, task, False) == task


def test_open_tasks_come_first_then_latest_completed(
    client: TestClient, wait_for_clock: Callable[[], None]
) -> None:
    a, b, _, _ = [create(client, title) for title in "abcd"]
    set_completed(client, a, True)
    wait_for_clock()
    set_completed(client, b, True)
    assert titles(client) == ["c", "d", "b", "a"]


def test_delete(client: TestClient) -> None:
    task = create(client, "Buy milk")
    create(client, "Keep me")
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 204
    assert titles(client) == ["Keep me"]
    assert client.delete(f"/api/tasks/{task['id']}").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": "   "},
        {"title": "x" * 201},
        {"title": 5},
        {"title": "ok", "unknown": 1},
        {"title": "ok", "show_in_todos": "yes"},
    ],
)
def test_invalid_create_is_rejected(client: TestClient, body: dict) -> None:
    assert client.post("/api/tasks", json=body).status_code == 422
    assert titles(client) == []


def test_invalid_update_is_rejected(client: TestClient) -> None:
    task = create(client, "Buy milk")
    for body in (
        {},
        {"completed": "yes"},
        {"completed": None},
        {"title": None},
        {"title": "  "},
        {"title": "x" * 201},
        {"due_date": "tomorrow"},
        {"show_in_todos": None},
        {"title": "ok", "unknown": 1},
    ):
        assert client.patch(f"/api/tasks/{task['id']}", json=body).status_code == 422
    assert client.get("/api/tasks").json() == {"tasks": [task]}


def test_unknown_task(client: TestClient) -> None:
    response = client.patch(f"/api/tasks/{uuid4()}", json={"completed": True})
    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}
    assert client.delete("/api/tasks/not-a-uuid").status_code == 422


def test_tasks_survive_restart(client: TestClient, settings: Settings) -> None:
    create(client, "Buy milk")
    assert titles(TestClient(create_app(settings))) == ["Buy milk"]


def test_newer_database_is_refused(client: TestClient, settings: Settings) -> None:
    connection = sqlite3.connect(settings.database_path)
    connection.execute("PRAGMA user_version = 999")
    connection.close()
    with pytest.raises(RuntimeError, match="newer"):
        create_app(settings)


def test_health(client: TestClient, settings: Settings) -> None:
    response = client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})

    connection = sqlite3.connect(settings.database_path)
    connection.execute("DROP TABLE tasks")
    connection.close()
    assert client.get("/health").status_code == 503


def test_ui_is_served_with_relative_urls(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert '<base href="./">' in page.text
    assert 'src="app.js?v=0.3.5"' in page.text
    assert 'href="style.css?v=0.3.5"' in page.text
    ingress_page = client.get("/", headers={"X-Ingress-Path": "/api/hassio_ingress/test-token"})
    assert '<base href="/api/hassio_ingress/test-token/">' in ingress_page.text
    script = client.get("/app.js")
    assert "javascript" in script.headers["content-type"]
    assert '"/api' not in script.text
    assert "javascript" in client.get("/presentation.js").headers["content-type"]
    assert "Vorhaben" not in page.text + script.text


@pytest.mark.parametrize(
    ("peer", "status"), [("172.30.32.2", 200), ("127.0.0.1", 200), ("172.30.33.9", 403)]
)
def test_allowed_clients(tmp_path: Path, peer: str, status: int) -> None:
    app = create_app(
        Settings(data_dir=tmp_path, allowed_clients=frozenset({"172.30.32.2"}))
    )
    client = TestClient(app, client=(peer, 1234))
    # A forwarded header must not be able to override the real peer.
    headers = {"X-Forwarded-For": "172.30.32.2"}
    assert client.get("/api/tasks", headers=headers).status_code == status
    assert client.get("/", headers=headers).status_code == status


def test_settings_from_env() -> None:
    assert Settings.from_env({}) == Settings()
    assert Settings.from_env(
        {
            "HOME_LIFE_DATA_DIR": "/data",
            "HOME_LIFE_HOST": "0.0.0.0",
            "HOME_LIFE_PORT": "9000",
            "HOME_LIFE_ALLOWED_CLIENTS": "10.0.0.1, 10.0.0.2",
        }
    ) == Settings(Path("/data"), "0.0.0.0", 9000, frozenset({"10.0.0.1", "10.0.0.2"}))
