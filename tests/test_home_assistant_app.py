"""Static checks of the packaging; these do not involve a real Supervisor."""

import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
APP = ROOT / "home-assistant-app"
CONFIG = yaml.safe_load((APP / "config.yaml").read_text(encoding="utf-8"))


def read_tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    }


def test_packaged_source_is_in_sync() -> None:
    hint = "run: python scripts/sync_home_assistant_app.py"
    assert read_tree(APP / "app" / "home_life") == read_tree(ROOT / "src" / "home_life"), hint
    packaged_requirements = (APP / "app" / "requirements.txt").read_bytes()
    assert packaged_requirements == (ROOT / "requirements.txt").read_bytes(), hint


def test_ingress_port_matches_app_port() -> None:
    assert CONFIG["ingress"] is True
    assert str(CONFIG["ingress_port"]) == CONFIG["environment"]["HOME_LIFE_PORT"]


def test_versions_match() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert CONFIG["version"] == project["project"]["version"]


def test_repository_metadata_is_at_the_git_root() -> None:
    assert yaml.safe_load((ROOT / "repository.yaml").read_text(encoding="utf-8"))["name"]
