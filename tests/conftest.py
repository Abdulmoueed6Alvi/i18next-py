from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import compat_runner  # noqa: E402


@pytest.fixture
def require_node() -> None:
    """Comparison tests need Node.js and `npm install` in tests/js. They are skipped
    without them, unless I18NEXT_REQUIRE_JS=1 (as in CI), which makes them fail."""
    if compat_runner.node_available():
        return
    if os.environ.get("I18NEXT_REQUIRE_JS") == "1":
        pytest.fail("Node.js and tests/js/node_modules are required (I18NEXT_REQUIRE_JS=1)")
    pytest.skip("Node.js or tests/js/node_modules missing")


def node_json(script: str, *args: str) -> Any:
    out = subprocess.run(
        ["node", str(compat_runner.JS_DIR / script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if out.returncode != 0:
        raise RuntimeError(f"{script} failed: {out.stderr}")
    return json.loads(out.stdout)
