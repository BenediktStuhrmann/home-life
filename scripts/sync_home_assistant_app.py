"""Copy the app source into home-assistant-app/app, the Supervisor's build context."""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGET = ROOT / "home-assistant-app" / "app"


def main() -> None:
    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(
        ROOT / "src" / "home_life",
        TARGET / "home_life",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    shutil.copy2(ROOT / "requirements.txt", TARGET)
    print(f"Updated {TARGET.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
