"""Smoke tests of the real Docker images. Run with: pytest -m container"""

import json
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest

pytestmark = pytest.mark.container

ROOT = Path(__file__).parent.parent
PORT = 8099


def docker(*args: str) -> str:
    result = subprocess.run(
        ["docker", *args], capture_output=True, text=True, encoding="utf-8", timeout=300
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


@pytest.fixture
def name() -> Iterator[str]:
    """A unique name for the image, container and volume, all removed afterwards."""
    name = f"home-life-test-{uuid4().hex[:8]}"
    yield name
    for command in (["rm", "-f"], ["volume", "rm", "-f"], ["image", "rm", "-f"]):
        subprocess.run(["docker", *command, name], capture_output=True, timeout=60)


def start(name: str, *options: str) -> str:
    """Start the container, wait until it is healthy and return its base URL."""
    docker(
        "run", "-d", "--init", "--name", name, "-v", f"{name}:/data",
        "-p", f"127.0.0.1::{PORT}", *options, name,
    )  # fmt: skip
    deadline = time.monotonic() + 60
    while docker("inspect", "-f", "{{.State.Health.Status}}", name) != "healthy":
        assert time.monotonic() < deadline, docker("logs", name)
        time.sleep(0.5)
    return f"http://{docker('port', name, str(PORT))}"


def call(url: str, method: str = "GET", body: dict | None = None) -> dict:
    request = urllib.request.Request(
        url,
        method=method,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)


def test_standalone_image_keeps_tasks_when_recreated(name: str) -> None:
    docker("build", "-t", name, str(ROOT))
    url = start(name)
    assert call(f"{url}/health") == {"status": "ok"}
    task = call(f"{url}/api/tasks", "POST", {"title": "Smoke test"})
    completed = call(f"{url}/api/tasks/{task['id']}", "PATCH", {"completed": True})
    assert completed["completed"] is True

    docker("rm", "-f", name)
    url = start(name)
    assert call(f"{url}/api/tasks") == {"tasks": [completed]}


def test_home_assistant_image_only_accepts_the_ingress_proxy(name: str) -> None:
    docker("build", "-t", name, str(ROOT / "home-assistant-app"))
    # Becoming healthy proves the app runs and can write to /data.
    url = start(name, "-e", f"HOME_LIFE_PORT={PORT}", "--health-interval", "1s")
    with pytest.raises(urllib.error.HTTPError) as error:
        call(f"{url}/api/tasks")
    assert error.value.code == 403
