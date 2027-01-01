"""Which tasks the global to-dos show."""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def goal(client: TestClient) -> dict:
    return client.post("/api/goals", json={"title": "Move house"}).json()


def create(client: TestClient, title: str, **fields: object) -> dict:
    response = client.post("/api/tasks", json={"title": title, **fields})
    assert response.status_code == 201
    return response.json()


def titles(client: TestClient, query: str = "") -> list[str]:
    return [task["title"] for task in client.get("/api/tasks" + query).json()["tasks"]]


def test_defaults_and_filter(client: TestClient, goal: dict) -> None:
    create(client, "Unlinked")
    create(client, "Hidden step", goal_id=goal["id"])
    create(client, "Shown step", goal_id=goal["id"], show_in_todos=True)
    assert titles(client) == ["Unlinked", "Hidden step", "Shown step"]
    assert titles(client, "?show_in_todos=true") == ["Unlinked", "Shown step"]
    assert titles(client, "?show_in_todos=false") == ["Hidden step"]
    detail = client.get(f"/api/goals/{goal['id']}").json()
    assert [task["title"] for task in detail["tasks"]] == ["Hidden step", "Shown step"]


def test_hidden_tasks_count_towards_progress(client: TestClient, goal: dict) -> None:
    hidden = create(client, "Hidden", goal_id=goal["id"], show_in_todos=False)
    create(client, "Shown", goal_id=goal["id"], show_in_todos=True)
    client.patch(f"/api/tasks/{hidden['id']}", json={"completed": True})
    detail = client.get(f"/api/goals/{goal['id']}").json()
    assert (detail["task_count"], detail["progress_percent"]) == (2, 50)


def test_visibility_can_be_edited_and_survives_other_edits(
    client: TestClient, goal: dict
) -> None:
    task = create(client, "Pack", goal_id=goal["id"])
    url = f"/api/tasks/{task['id']}"
    shown = client.patch(url, json={"show_in_todos": True}).json()
    assert shown == task | {"show_in_todos": True}
    fields = {"title": "Pack boxes", "due_date": "2027-01-31", "completed": True}
    edited = client.patch(url, json=fields).json()
    assert edited == shown | fields | {"completed_at": edited["completed_at"]}
    assert client.patch(url, json={"show_in_todos": False}).json()["show_in_todos"] is False


def test_a_task_without_a_goal_is_never_hidden(client: TestClient, goal: dict) -> None:
    body = {"title": "Lost", "show_in_todos": False}
    assert client.post("/api/tasks", json=body).status_code == 422
    unlinked = create(client, "Unlinked")
    response = client.patch(f"/api/tasks/{unlinked['id']}", json={"show_in_todos": False})
    assert response.status_code == 422

    step = f"/api/tasks/{create(client, 'Step', goal_id=goal['id'])['id']}"
    both = {"goal_id": None, "show_in_todos": False}
    assert client.patch(step, json=both).status_code == 422
    assert client.patch(step, json={"goal_id": None}).json()["show_in_todos"] is True
    # Linking a task does not hide it.
    assert client.patch(step, json={"goal_id": goal["id"]}).json()["show_in_todos"] is True
