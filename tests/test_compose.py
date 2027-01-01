from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent


def test_lan_access_is_the_default_and_can_be_overridden() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert compose["services"]["app"]["ports"] == [
        "${HOME_LIFE_BIND:-0.0.0.0}:${HOME_LIFE_HOST_PORT:-8099}:8099"
    ]
