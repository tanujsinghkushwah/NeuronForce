"""Runs the agent eval scenarios in scripted (deterministic, offline) mode as part of the normal test suite."""

import os
import sys
import tempfile
from pathlib import Path

import pytest

repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from agents.evals import runner
from agents.evals.dataset import SCENARIOS


@pytest.fixture(scope="module")
def eval_env():
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        yield tmp, runner._build_template(tmp)


def test_dataset_is_well_formed():
    ids = [s.id for s in SCENARIOS]
    assert len(ids) == len(set(ids)) >= 25
    assert {s.category for s in SCENARIOS} >= {
        "read",
        "write",
        "email",
        "analysis",
        "memory",
        "clarify",
        "robustness",
    }


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.id for s in SCENARIOS])
def test_scenario(scenario, eval_env):
    tmp, template = eval_env
    result = runner.run_scenario(scenario, template, tmp, live=False)
    assert result.passed, "; ".join(result.failures)
