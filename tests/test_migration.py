import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from home_life.database import MIGRATIONS
from home_life.settings import Settings
from home_life.web import create_app

CREATED = "2026-12-30T08:24:02.857774+00:00"
COMPLETED = "2026-12-30T09:00:00.000000+00:00"


def create_database(path: Path, version: int, *inserts: tuple[str, tuple]) -> None:
    path.parent.mkdir()
    with closing(sqlite3.connect(path)) as connection, connection:
        for statement in MIGRATIONS[:version]:
            connection.execute(statement)
        for statement, row in inserts:
            connection.execute(statement, row)
        connection.execute(f"PRAGMA user_version = {version}")


def test_version_1_database_is_upgraded_in_place(settings: Settings) -> None:
    """The first release allowed duplicates, so they must survive and stay usable."""
    open_id, done_id, twin_id = (str(uuid4()) for _ in range(3))
    insert = "INSERT INTO tasks VALUES (?, ?, ?, ?)"
    create_database(
        settings.database_path,
        1,
        (insert, (open_id, "Bäder putzen", CREATED, None)),
        (insert, (done_id, "Duschen", CREATED, COMPLETED)),
        (insert, (twin_id, "bäder  putzen", CREATED, None)),
    )

    client = TestClient(create_app(settings))
    tasks = client.get("/api/tasks").json()["tasks"]
    assert [(t["id"], t["title"], t["completed"]) for t in tasks] == [
        (open_id, "Bäder putzen", False),
        (twin_id, "bäder  putzen", False),
        (done_id, "Duschen", True),
    ]
    assert all(t["goal_id"] is None and t["due_date"] is None for t in tasks)
    assert all(t["scheduled_at"] is None and t["show_in_todos"] for t in tasks)
    assert client.get("/api/goals").json() == {"goals": []}

    # Existing duplicates can be completed and renamed apart, but not added to.
    twin = f"/api/tasks/{twin_id}"
    assert client.patch(twin, json={"completed": True}).status_code == 200
    assert client.post("/api/tasks", json={"title": "Bäder putzen"}).status_code == 409
    assert client.patch(twin, json={"title": "Bad putzen"}).status_code == 200

    # Starting again changes nothing.
    before = client.get("/api/tasks").json()
    assert TestClient(create_app(settings)).get("/api/tasks").json() == before
    with closing(sqlite3.connect(settings.database_path)) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        assert version == len(MIGRATIONS)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def test_version_5_dates_and_visibility_are_kept(settings: Settings) -> None:
    """Version 5 had target_date and listed only tasks without a goal."""
    goal_id, step_id, task_id = (str(uuid4()) for _ in range(3))
    insert_task = "INSERT INTO tasks VALUES (?, ?, ?, ?, ?, ?)"
    create_database(
        settings.database_path,
        5,
        (
            "INSERT INTO goals VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (goal_id, "Umzug", "Text", "active", "2027-03-01", CREATED, CREATED, None),
        ),
        (insert_task, (step_id, "Packen", CREATED, COMPLETED, goal_id, "2027-02-01")),
        (insert_task, (task_id, "Einkaufen", CREATED, None, None, "2027-01-02")),
    )

    client = TestClient(create_app(settings))
    goal = client.get(f"/api/goals/{goal_id}").json()
    assert (goal["title"], goal["description"]) == ("Umzug", "Text")
    assert (goal["due_date"], goal["scheduled_at"]) == ("2027-03-01", None)
    assert (goal["show_in_todos"], goal["progress_percent"]) == (False, 100)
    tasks = {task["id"]: task for task in client.get("/api/tasks").json()["tasks"]}
    assert tasks.keys() == {step_id, task_id}
    assert tasks[step_id]["due_date"] == "2027-02-01"
    assert tasks[step_id]["show_in_todos"] is False
    assert tasks[task_id]["due_date"] == "2027-01-02"
    assert tasks[task_id]["show_in_todos"] is True
