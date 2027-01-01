"""Editing tasks and the rule against duplicates."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient


def create(client: TestClient, title: str, **fields: str) -> dict:
    response = client.post("/api/tasks", json={"title": title, **fields})
    assert response.status_code == 201
    return response.json()


def create_goal(client: TestClient, title: str = "Goal") -> dict:
    return client.post("/api/goals", json={"title": title}).json()


def patch(client: TestClient, task: dict, **fields: object):
    return client.patch(f"/api/tasks/{task['id']}", json=fields)


def test_edit_title_keeps_everything_else(client: TestClient) -> None:
    task = create(client, "Buy milk", due_date="2027-01-31")
    patch(client, task, completed=True)
    before = client.get("/api/tasks").json()["tasks"][0]
    response = patch(client, task, title="  Buy oat milk ")
    assert response.status_code == 200
    assert response.json() == before | {"title": "Buy oat milk"}
    assert client.get("/api/tasks").json() == {"tasks": [response.json()]}


def test_due_date_can_be_set_and_cleared(client: TestClient) -> None:
    task = create(client, "Buy milk")
    assert patch(client, task, due_date="2027-01-31").json()["due_date"] == "2027-01-31"
    assert patch(client, task, title="Milk").json()["due_date"] == "2027-01-31"
    assert patch(client, task, due_date=None).json()["due_date"] is None


@pytest.mark.parametrize("title", ["Straße fegen", " STRASSE \t fegen ", "straße  FEGEN"])
@pytest.mark.parametrize("completed", [False, True])
def test_duplicate_is_a_conflict(client: TestClient, title: str, completed: bool) -> None:
    task = create(client, "Straße fegen")
    task = patch(client, task, completed=completed).json()
    response = client.post("/api/tasks", json={"title": title})
    assert response.status_code == 409
    assert response.json() == {
        "detail": "A task with this title already exists",
        "existing_task": task,
    }
    assert client.get("/api/tasks").json() == {"tasks": [task]}


def test_renaming_to_a_duplicate_is_a_conflict(client: TestClient) -> None:
    milk, bread = create(client, "Milk"), create(client, "Bread")
    response = patch(client, bread, title="milk", completed=True)
    assert response.status_code == 409
    assert response.json()["existing_task"] == milk
    assert client.get("/api/tasks").json() == {"tasks": [milk, bread]}
    # Changing only the spelling of its own title is fine.
    assert patch(client, milk, title="MILK").json()["title"] == "MILK"


def test_title_is_free_again_after_deletion(client: TestClient) -> None:
    client.delete(f"/api/tasks/{create(client, 'Milk')['id']}")
    create(client, "Milk")


def test_duplicates_are_per_scope(client: TestClient) -> None:
    one, two = create_goal(client, "One"), create_goal(client, "Two")
    unlinked = create(client, "Milk")
    linked = create(client, "Milk", goal_id=one["id"])
    create(client, "Milk", goal_id=two["id"])
    assert (
        client.post("/api/tasks", json={"title": "milk", "goal_id": one["id"]}).status_code
        == 409
    )
    # Moving a task into a scope is checked like creating it there.
    assert patch(client, linked, goal_id=None).json()["existing_task"] == unlinked
    assert patch(client, linked, goal_id=None, title="Bread").json()["goal_id"] is None


def test_concurrent_duplicates_create_one_task(client: TestClient) -> None:
    with ThreadPoolExecutor(8) as pool:
        responses = pool.map(
            lambda _: client.post("/api/tasks", json={"title": "Milk"}), range(16)
        )
        codes = sorted(response.status_code for response in responses)
    assert codes == [201] + [409] * 15


def test_conflict_is_part_of_the_schema(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for operation in (paths["/api/tasks"]["post"], paths["/api/tasks/{task_id}"]["patch"]):
        schema = operation["responses"]["409"]["content"]["application/json"]["schema"]
        assert schema["$ref"].endswith("/DuplicateTaskResponse")
