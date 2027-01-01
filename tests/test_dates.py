"""Deadlines and planned dates work the same for tasks and goals."""

import pytest
from fastapi.testclient import TestClient

BOTH = pytest.mark.parametrize("url", ["/api/tasks", "/api/goals"])


def create(client: TestClient, url: str, **fields: object) -> dict:
    response = client.post(url, json={"title": "Dentist", **fields})
    assert response.status_code == 201
    return response.json()


@BOTH
def test_both_dates_are_independent(client: TestClient, url: str) -> None:
    item = create(client, url, due_date="2027-01-31", scheduled_at="2027-01-15T18:30")
    assert (item["due_date"], item["scheduled_at"]) == ("2027-01-31", "2027-01-15T18:30")
    assert client.get(url).json()[url.split("/")[-1]] == [item]

    def dates(**changes: object) -> tuple:
        response = client.patch(f"{url}/{item['id']}", json=changes)
        assert response.status_code == 200
        assert response.json()["completed_at"] is None
        return response.json()["due_date"], response.json()["scheduled_at"]

    # A planned date may be after the deadline.
    assert dates(scheduled_at="2027-02-20") == ("2027-01-31", "2027-02-20")
    assert dates(due_date=None) == (None, "2027-02-20")
    assert dates(due_date="2027-03-01", scheduled_at=None) == ("2027-03-01", None)
    assert dates(title="Doctor") == ("2027-03-01", None)


@BOTH
@pytest.mark.parametrize(
    "value",
    [
        "",
        "tomorrow",
        "2027-02-30",
        "2027-01-15T25:00",
        "2027-01-15 18:30",
        "2027-01-15T18:30:00",
        "2027-01-15T18:30Z",
        "2027-01-15\n",
        20270115,
    ],
)
def test_other_formats_are_rejected(client: TestClient, url: str, value: object) -> None:
    item = create(client, url)
    body = {"scheduled_at": value}
    assert client.post(url, json={"title": "Other"} | body).status_code == 422
    assert client.patch(f"{url}/{item['id']}", json=body).status_code == 422
