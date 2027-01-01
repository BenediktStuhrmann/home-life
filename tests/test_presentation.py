"""Runs the JavaScript tests of the UI logic."""

import shutil
import subprocess
from pathlib import Path

import pytest

NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="needs Node.js")
def test_presentation_logic() -> None:
    script = Path(__file__).parent / "presentation.test.mjs"
    result = subprocess.run(
        [NODE, "--test", str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
