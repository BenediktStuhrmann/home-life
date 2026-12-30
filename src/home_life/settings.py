from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    """Runtime configuration, read from HOME_LIFE_* environment variables."""

    data_dir: Path = Path("data")
    host: str = "127.0.0.1"
    port: int = 8099
    # When set, only these peer addresses (plus loopback) may connect.
    allowed_clients: frozenset[str] = frozenset()

    @property
    def database_path(self) -> Path:
        return self.data_dir / "home-life.db"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        clients = env.get("HOME_LIFE_ALLOWED_CLIENTS", "").split(",")
        return cls(
            data_dir=Path(env.get("HOME_LIFE_DATA_DIR", "data")),
            host=env.get("HOME_LIFE_HOST", "127.0.0.1"),
            port=int(env.get("HOME_LIFE_PORT", "8099")),
            allowed_clients=frozenset(c.strip() for c in clients if c.strip()),
        )
