from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MqttSettings:
    host: str
    port: int = 1883
    username: str = ""
    password: str = field(default="", repr=False)
    discovery_prefix: str = "homeassistant"
    # Part of the topics and unique IDs, so changing it creates a new device.
    instance_id: str = "home_life"
    device_name: str = "Home Life"

    def __post_init__(self) -> None:
        if not self.host:
            raise ValueError("mqtt_host is empty")
        if not 1 <= self.port <= 65535:
            raise ValueError("mqtt_port must be between 1 and 65535")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*", self.discovery_prefix):
            raise ValueError("mqtt_discovery_prefix is not a valid topic")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", self.instance_id):
            raise ValueError("mqtt_instance_id may only contain letters, digits, _ and -")
        if not self.device_name:
            raise ValueError("mqtt_device_name is empty")

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> MqttSettings | None:
        """Read the mqtt_* options of the Home Assistant App; None if disabled."""
        if options.get("mqtt_enabled") is not True:
            return None

        def text(name: str, default: str = "") -> str:
            value = options.get(name)
            return default if value is None else str(value).strip()

        return cls(
            host=text("mqtt_host"),
            port=int(options.get("mqtt_port", cls.port)),
            username=text("mqtt_username"),
            password=str(options.get("mqtt_password") or ""),
            discovery_prefix=text("mqtt_discovery_prefix", cls.discovery_prefix).strip("/"),
            instance_id=text("mqtt_instance_id", cls.instance_id),
            device_name=text("mqtt_device_name", cls.device_name),
        )


def load_mqtt_settings(options_file: Path) -> MqttSettings | None:
    """MQTT is optional, so wrong options turn it off instead of stopping the app."""
    try:
        options = json.loads(options_file.read_text(encoding="utf-8"))
        if not isinstance(options, dict):
            raise ValueError("expected a JSON object")
        return MqttSettings.from_options(options)
    except (OSError, TypeError, ValueError) as error:
        logger.error("MQTT is off, because its options cannot be used: %s", error)
        return None


@dataclass(frozen=True)
class Settings:
    """Runtime configuration, read from HOME_LIFE_* environment variables."""

    data_dir: Path = Path("data")
    host: str = "127.0.0.1"
    port: int = 8099
    # When set, only these peer addresses (plus loopback) may connect.
    allowed_clients: frozenset[str] = frozenset()
    mqtt: MqttSettings | None = None

    @property
    def database_path(self) -> Path:
        return self.data_dir / "home-life.db"

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        options_file = env.get("HOME_LIFE_OPTIONS_FILE")
        clients = env.get("HOME_LIFE_ALLOWED_CLIENTS", "").split(",")
        return cls(
            data_dir=Path(env.get("HOME_LIFE_DATA_DIR", "data")),
            host=env.get("HOME_LIFE_HOST", "127.0.0.1"),
            port=int(env.get("HOME_LIFE_PORT", "8099")),
            allowed_clients=frozenset(c.strip() for c in clients if c.strip()),
            mqtt=load_mqtt_settings(Path(options_file)) if options_file else None,
        )
