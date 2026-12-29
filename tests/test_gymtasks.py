"""Check the published trial ledger offline, then exercise optional simulators."""

import json
from pathlib import Path

import numpy as np
import pytest

from examples.gymtasks import run


ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_catalog_and_trials_agree():
    data = read("examples/gymtasks/results.json")
    group = read("catalog/collections/gymnasium.json")
    cards = {r["id"]: {**group["defaults"], **r} for r in group["resources"]}
    cards["fetch-pick"] = read("catalog/resources/fetch-pick.json")
    assert set(cards) == set(run.TASKS) | {"gymtasks-baseline"}
    assert set(data["records"]) == set(run.TASKS)
    assert data["seeds"] == list(range(run.SEED, run.SEED + run.COUNT))
    for name, record in data["records"].items():
        assert record["environment"] == run.TASKS[name]
        assert cards[name]["version"] == data["versions"]["gymnasium-robotics"]
        assert cards[name]["verification"] == "evaluated"
        assert cards[name]["evidence"] == "examples/gymtasks/results.json"
        assert ("feedback" in record) == (name in run.FEEDBACK)
        for kind in ("random", "feedback"):
            if kind not in record:
                continue
            trials = record[kind]["episodes"]
            assert [t["seed"] for t in trials] == data["seeds"]
            assert sum(t["final_success"] for t in trials) == record[kind]["successes"]
            for trial in trials:
                assert trial["terminated"] or trial["truncated"]
                assert 0 < trial["steps"] <= record["horizon"]
                assert np.isfinite(trial["return"])


def test_intermediate_hits_do_not_count_as_final_success():
    data = read("examples/gymtasks/results.json")
    slide = data["records"]["fetch-slide"]["feedback"]
    assert sum(t["first_hit_step"] is not None for t in slide["episodes"]) == 3
    assert slide["successes"] == 0
    assert not run.successful("franka-kitchen", {"tasks_to_complete": ["kettle"]})
    assert run.successful("franka-kitchen", {"tasks_to_complete": []})


def test_optional_pick_rollout():
    pytest.importorskip("gymnasium_robotics")
    report = run.run(["fetch-pick"], range(120, 121))
    pick = report["records"]["fetch-pick"]
    assert pick["action"] == [4]
    assert pick["random"]["successes"] == 0
    assert pick["feedback"]["successes"] == 1
    assert pick["feedback"]["episodes"][0]["steps"] == 50
