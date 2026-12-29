"""Recompute feedback labels and paired comparisons from public episode records."""

import argparse
import json
from pathlib import Path

import numpy as np


def verify(folder):
    def read(name):
        return json.loads((folder / name).read_text(encoding="utf-8"))

    attempts, fit, tests = read("attempts.json"), read("fit.json"), read("test.json")
    magnitudes = [2, 5, 8, 11, 14, 17]
    assert fit["kind"] in ("drift", "registration")
    drift = fit["kind"] == "drift"
    start = 921000 if drift else 911000
    pairs = {}
    for i, m in enumerate(magnitudes):
        for s in (-m, m):
            trials = [r for r in attempts if (r["seed"], r["shift_mm"]) == (start + i, s)]
            assert sorted(r["command_mm"] for r in trials) == [-18, -9, 0, 9, 18]
            targets = [r["command_mm"] for r in trials if r["success"]]
            assert targets and len(set(r["measured_mm"] for r in trials)) == 1
            pairs[start + i, s] = (trials[0]["measured_mm"], np.mean(targets))
    assert len(attempts) == 60 and len(fit["labels"]) == len(pairs)
    for row in fit["labels"]:
        assert pairs[row["seed"], row["shift_mm"]] == (row["measured_mm"], row["target_mm"])
    x, y = np.array(list(pairs.values())).T
    slope, intercept = np.polyfit(x, y, 1)
    np.testing.assert_allclose([slope, intercept, y.mean()],
                               [fit["slope"], fit["intercept_mm"], fit["blind_mm"]])
    indexed = {(r["seed"], r["shift_mm"], r["arm"]): r for r in tests}
    assert len(tests) == len(indexed) == 18 * 2 * (8 if drift else 7)
    differences = []
    wins, losses = 0, 0
    for i in range(18):
        seed = start + 1000 + i
        m = magnitudes[i % 6]
        for s in (-m, m):
            nominal = indexed[seed, s, "nominal"]
            other = indexed[seed, -s, "nominal"]
            late, early = nominal["measured_mm"], nominal["early_mm"]
            differences.append(abs(early - late))
            expected = {
                "nominal": 0, "labels_without_sensor": y.mean(),
                "learned": slope * late + intercept, "masked": intercept,
                "swapped": slope * other["measured_mm"] + intercept,
                "geometric": -late, "early": slope * early + intercept,
            }
            if drift:
                np.testing.assert_allclose(early, other["early_mm"], rtol=0, atol=1e-9)
                expected["command_log"] = -slope * nominal["grasp_error_mm"] + intercept
            for arm, command in expected.items():
                row = indexed[seed, s, arm]
                np.testing.assert_allclose([row["measured_mm"], row["early_mm"], row["command_mm"]],
                                           [late, early, command], atol=1e-9, rtol=0)
            learned = indexed[seed, s, "learned"]["success"]
            wins += learned and not nominal["success"]
            losses += nominal["success"] and not learned
    scores = read("scores.json")
    assert set(scores) == set(expected)
    for arm, result in scores.items():
        group = [r for r in tests if r["arm"] == arm]
        assert len(group) == result["total"] == 36
        assert result["passed"] == sum(r["success"] for r in group)
    return dict(matched_cases=36, gains=wins, losses=losses, max_early_late_mm=max(differences))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
