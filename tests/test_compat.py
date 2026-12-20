"""Runs the same scenarios through i18next 27.2.15 (Node) and through this library, and
expects the same answer for every call."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

import compat_runner

SCENARIOS = Path(__file__).parent / "fixtures" / "scenarios.json"


def compare(cases: list[dict[str, Any]]) -> int:
    calls = 0
    for case in cases:
        mine = compat_runner.run_case(case)
        for i, want in enumerate(case["results"]):
            calls += 1
            init = {k: v for k, v in case["init"].items() if k != "resources"}
            assert compat_runner.same(want, mine[i]), (
                f"{case.get('name', 'random case')}: {json.dumps(case['calls'][i])}\n"
                f"init: {json.dumps(init)}\ni18next: {json.dumps(want)}\npython:  {json.dumps(mine[i], default=repr)}"
            )
    return calls


@pytest.mark.usefixtures("require_node")
def test_hand_written_scenarios() -> None:
    assert compare(compat_runner.node(str(SCENARIOS))) > 200


@pytest.mark.usefixtures("require_node")
@pytest.mark.parametrize("seed", os.environ.get("I18NEXT_SEEDS", "1,2,3").split(","))
def test_random_scenarios(seed: str) -> None:
    count = os.environ.get("I18NEXT_CASES", "300")
    assert compare(compat_runner.node("--random", seed, count)) > 1000
