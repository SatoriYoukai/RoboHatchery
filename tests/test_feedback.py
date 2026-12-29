"""Include the contributor's checks in the default suite and audit the public counts."""

from collections import Counter
import json
from pathlib import Path

import pytest

from examples.feedback.test_feedback import (
    test_opposite_drift_needs_opposite_actions,
    test_records,
)


@pytest.mark.parametrize(("kind", "start"), [("registration", 911000), ("drift", 921000)])
def test_published_comparisons(kind, start):
    root = Path(__file__).resolve().parents[1] / "examples/feedback/results" / kind

    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    fit, attempts = read("fit.json"), read("attempts.json")
    assert fit["kind"] == kind
    assert {row["seed"] for row in attempts} == set(range(start, start + 6))
    assert sum(row["success"] for row in attempts) == fit["passing_trials"] == 17
    assert len({(row["seed"], row["shift_mm"]) for row in fit["labels"]}) == 12
    for label in fit["labels"]:
        accepted = [r["command_mm"] for r in attempts if r["seed"] == label["seed"]
                    and r["shift_mm"] == label["shift_mm"] and r["success"]]
        assert accepted == label["accepted_mm"]

    scores, trials = read("scores.json"), read("test.json")
    assert {row["seed"] for row in trials} == set(range(start + 1000, start + 1018))
    expected = dict(nominal=12, learned=36, geometric=36, labels_without_sensor=12,
                    masked=12, swapped=6, early=36 if kind == "registration" else 12)
    if kind == "drift":
        expected["command_log"] = 36
    assert {arm: score["passed"] for arm, score in scores.items()} == expected
    for arm, score in scores.items():
        rows = [r for r in trials if r["arm"] == arm]
        assert Counter(r["failure"] for r in rows if not r["success"]) == score["failures"]
        for magnitude, count in score["passes_by_abs_mm"].items():
            assert count == sum(r["success"] for r in rows if abs(r["shift_mm"]) == int(magnitude))

    baseline = {(r["seed"], r["shift_mm"]): r for r in trials if r["arm"] == "nominal"}
    extra = read("no_late.json")
    assert len(extra) == len({(r["seed"], r["shift_mm"]) for r in extra}) == 36
    for r in extra:
        pair = baseline[r["seed"], r["shift_mm"]]
        assert r["success"] and r["measured_mm"] is None
        assert r["command_mm"] == pytest.approx(pair["grasp_error_mm"] - pair["early_mm"])
