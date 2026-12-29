"""Offline checks for the Panda data, transfer map and evaluation record."""

from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pytest

from examples.experience import __main__ as experiment

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / experiment.ASSETS
EXAMPLE = ROOT / "examples/experience"


def test_panda_movements_and_refit():
    collection = json.loads((EXAMPLE / "collection.json").read_text())
    with np.load(ASSETS / experiment.STEPS, allow_pickle=False) as steps:
        assert len(steps["seed"]) == collection["rows"] == 355
        assert np.max(np.abs(steps["action"])) <= 1
        for i, n in enumerate(collection["lengths"]):
            mask = steps["seed"] == i
            np.testing.assert_array_equal(steps["t"][mask], np.arange(n))
            np.testing.assert_array_equal(steps["end"][mask][:-1], steps["start"][mask][1:])
    with np.load(ASSETS / experiment.WEIGHTS, allow_pickle=False) as data:
        np.testing.assert_allclose(experiment.from_steps(ASSETS), data["weights"], atol=1e-10)
        assert not np.allclose(experiment.from_steps(ASSETS, shuffle=True), data["weights"])


def test_map_and_adapter():
    moves = np.eye(3)
    weights = experiment.inverse(np.zeros_like(moves), moves, 0.05 * moves)
    obs = {"desired_goal": np.array([0.5, 0.025, -0.1]), "achieved_goal": np.zeros(3)}
    np.testing.assert_allclose(experiment.fetch_action(obs, weights), [1, 0.5, -1, 0])
    with pytest.raises(ValueError, match="three axes"):
        experiment.inverse(moves, moves, moves)
    with pytest.raises(ValueError, match="paired"):
        experiment.inverse(moves, moves, moves[0])


def test_paired_reference_results():
    report = json.loads((EXAMPLE / "report.json").read_text())
    for filename, expected in report["sha256"].items():
        assert sha256((ASSETS / filename).read_bytes()).hexdigest() == expected
    expected_counts = {"transfer": 32, "shuffled": 0, "zero": 1, "analytic": 32}
    for name, expected in expected_counts.items():
        result = report["results"][name]
        episodes = result["episodes"]
        assert [e["seed"] for e in episodes] == list(range(500, 532))
        assert result["successes"] == sum(e["success"] for e in episodes) == expected
        assert all((e["final_error_m"] < 0.05) == e["success"] for e in episodes)
    assert any(e["first_success"] for e in report["results"]["shuffled"]["episodes"])


def test_live_transfer(tmp_path):
    pytest.importorskip("gymnasium_robotics")
    result = experiment.evaluate(ASSETS, tmp_path)
    assert result["transfer"]["successes"] == result["analytic"]["successes"] == 32
    assert result["shuffled"]["successes"] < result["transfer"]["successes"]
