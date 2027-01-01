from collections.abc import Callable
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient


def create_goal(client: TestClient, **fields: object) -> dict:
    response = client.post("/api/goals", json={"title": "Move house", **fields})
    assert response.status_code == 201
    return response.json()


def patch_goal(client: TestClient, goal: dict, **fields: object) -> dict:
    response = client.patch(f"/api/goals/{goal['id']}", json=fields)
    assert response.status_code == 200
    return response.json()


def get_goal(client: TestClient, goal: dict) -> dict:
    response = client.get(f"/api/goals/{goal['id']}")
    assert response.status_code == 200
    return response.json()


def add_task(client: TestClient, title: str, goal: dict | None) -> dict:
    body = {"title": title, "goal_id": goal and goal["id"]}
    response = client.post("/api/tasks", json=body)
    assert response.status_code == 201
    return response.json()


def complete(client: TestClient, task: dict) -> None:
    assert (
        client.patch(f"/api/tasks/{task['id']}", json={"completed": True}).status_code == 200
    )


def test_create_with_title_only(client: TestClient) -> None:
    goal = create_goal(client, title="  Move house ")
    assert goal == {
        "id": goal["id"],
        "title": "Move house",
        "description": None,
        "status": "active",
        "due_date": None,
        "target_date": None,
        "scheduled_at": None,
        "show_in_todos": False,
        "created_at": goal["created_at"],
        "updated_at": goal["created_at"],
        "completed_at": None,
        "task_count": 0,
        "completed_task_count": 0,
        "progress_percent": 0,
    }
    assert client.get("/api/goals").json() == {"goals": [goal]}
    assert get_goal(client, goal) == goal | {"tasks": []}


def test_edit(client: TestClient, wait_for_clock: Callable[[], None]) -> None:
    goal = create_goal(client, description=" By spring ", due_date="2027-03-01")
    assert (goal["description"], goal["due_date"]) == ("By spring", "2027-03-01")

    wait_for_clock()
    edited = patch_goal(client, goal, title="Move flat")
    assert edited["updated_at"] > goal["updated_at"]
    assert edited == goal | {"title": "Move flat", "updated_at": edited["updated_at"]}
    assert patch_goal(client, goal, title="Move flat") == edited

    cleared = patch_goal(client, goal, description="  ", due_date=None)
    assert (cleared["description"], cleared["due_date"]) == (None, None)
    assert client.get("/api/goals").json() == {"goals": [cleared]}


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"title": None},
        {"title": " "},
        {"title": "x" * 201},
        {"description": "x" * 2001},
        {"status": "paused"},
        {"status": None},
        {"due_date": "soon"},
        {"target_date": "soon"},
        {"due_date": "2027-01-01", "target_date": "2027-01-02"},
        {"show_in_todos": 1},
        {"progress_percent": 50},
    ],
)
def test_invalid_input_is_rejected(client: TestClient, body: dict) -> None:
    goal = create_goal(client)
    assert client.patch(f"/api/goals/{goal['id']}", json=body).status_code == 422
    invalid_new_goal = {"title": "ok"} | body if body else {}
    assert client.post("/api/goals", json=invalid_new_goal).status_code == 422
    assert client.get("/api/goals").json() == {"goals": [goal]}


def test_unknown_goal(client: TestClient) -> None:
    url = f"/api/goals/{uuid4()}"
    for response in (
        client.get(url),
        client.patch(url, json={"title": "x"}),
        client.delete(url),
        client.post("/api/tasks", json={"title": "x", "goal_id": str(uuid4())}),
    ):
        assert response.status_code == 404
        assert response.json() == {"detail": "Goal not found"}
    assert client.get("/api/tasks").json() == {"tasks": []}


def test_simple_goal_is_all_or_nothing(client: TestClient) -> None:
    goal = create_goal(client)
    completed = patch_goal(client, goal, status="completed")
    assert completed["progress_percent"] == 100
    assert completed["completed_at"] is not None
    # Archiving hides a goal but does not undo it.
    archived = patch_goal(client, goal, status="archived")
    assert archived["progress_percent"] == 100
    reopened = patch_goal(client, goal, status="active")
    assert (reopened["progress_percent"], reopened["completed_at"]) == (0, None)
    assert patch_goal(client, goal, status="archived")["progress_percent"] == 0


def test_progress_follows_the_tasks(client: TestClient) -> None:
    goal = create_goal(client)
    unlinked = add_task(client, "Unlinked", None)
    complete(client, unlinked)
    tasks = [add_task(client, title, goal) for title in "abc"]
    seen = [get_goal(client, goal)["progress_percent"]]
    for task in tasks:
        complete(client, task)
        seen.append(get_goal(client, goal)["progress_percent"])
    assert seen == [0, 33, 66, 100]

    detail = get_goal(client, goal)
    assert (detail["task_count"], detail["completed_task_count"]) == (3, 3)
    assert {task["title"] for task in detail["tasks"]} == set("abc")
    # Finished tasks do not close the goal; that stays the user's decision.
    assert detail["status"] == "active"


def test_tasks_decide_even_if_the_goal_is_marked_completed(client: TestClient) -> None:
    goal = create_goal(client)
    task = add_task(client, "a", goal)
    assert patch_goal(client, goal, status="completed")["progress_percent"] == 0
    client.delete(f"/api/tasks/{task['id']}")
    assert get_goal(client, goal)["progress_percent"] == 100


def test_link_and_unlink_existing_task(client: TestClient) -> None:
    goal, task = create_goal(client), add_task(client, "Pack", None)
    url = f"/api/tasks/{task['id']}"
    assert client.patch(url, json={"goal_id": goal["id"]}).status_code == 200
    assert [t["id"] for t in get_goal(client, goal)["tasks"]] == [task["id"]]
    assert client.patch(url, json={"goal_id": str(uuid4())}).status_code == 404
    assert client.patch(url, json={"goal_id": None}).json() == task
    assert get_goal(client, goal)["tasks"] == []


def test_delete_removes_only_the_goals_own_tasks(client: TestClient) -> None:
    goal, other = create_goal(client), create_goal(client, title="Other")
    add_task(client, "Pack", goal)
    kept = [add_task(client, "Pack", other), add_task(client, "Pack", None)]
    assert client.delete(f"/api/goals/{goal['id']}").status_code == 204
    assert client.get("/api/tasks").json() == {"tasks": kept}
    assert client.get(f"/api/goals/{goal['id']}").status_code == 404


def test_former_name_of_the_due_date_still_works(client: TestClient) -> None:
    goal = create_goal(client, target_date="2027-03-01")
    assert goal["due_date"] == goal["target_date"] == "2027-03-01"
    patched = patch_goal(client, goal, target_date="2027-04-01")
    assert patched["due_date"] == patched["target_date"] == "2027-04-01"
    assert patch_goal(client, goal, target_date=None)["due_date"] is None


def test_goal_as_todo_is_not_a_task(client: TestClient) -> None:
    goal = create_goal(client, show_in_todos=True)
    assert goal["show_in_todos"] is True
    assert client.get("/api/tasks").json() == {"tasks": []}
    done = patch_goal(client, goal, status="completed")
    assert (done["progress_percent"], done["show_in_todos"]) == (100, True)
    assert patch_goal(client, goal, status="active")["progress_percent"] == 0
    assert patch_goal(client, goal, show_in_todos=False)["show_in_todos"] is False
    assert client.get("/api/goals").json()["goals"][0]["show_in_todos"] is False
