import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from home_life.settings import Settings
from home_life.web import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))


@pytest.fixture
def wait_for_clock() -> Callable[[], None]:
    """Make the next timestamp differ; the Windows clock can repeat a value."""

    def wait() -> None:
        start = datetime.now(UTC)
        while datetime.now(UTC) <= start:
            time.sleep(0.001)

    return wait
