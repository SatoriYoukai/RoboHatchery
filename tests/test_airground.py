"""Offline checks for the aisle trials and the independent map example."""

import json
from pathlib import Path

import numpy as np
import pytest

from examples.airground.depot import plan, scan
from examples.airground.ground import drive, occupancy, plant

ROOT = Path(__file__).parents[1] / "examples" / "airground"


@pytest.mark.parametrize("block", [1, -1, 0])
def test_known_pose_ranging_and_screen_occlusion(block):
    actual = [block] if block else []
    unobstructed = plant(block)
    screened = plant(block, screens=True)
    low, high = np.array([0., 0., .4]), np.array([0., 0., 1.5])
    assert occupancy(*unobstructed, low)[0] == actual
    assert occupancy(*screened, low)[0] == [1, -1]
    assert occupancy(*screened, high)[0] == actual


def test_no_delivery_before_departure():
    trial = drive(*plant(1), [], timeout=.1)
    assert trial["dock_s"] is None
    assert not trial["passed"]


def test_cart_recovers_after_late_observation():
    result = drive(*plant(1), [])
    assert result["passed"] and result["replanned"]
    assert result["dock_s"] < result["ground_s"]
    assert result["distance_m"] > 10 and result["obstacle_contacts"] == 0


def test_recorded_layouts_and_costs():
    report = json.loads((ROOT / "report.json").read_text(encoding="utf-8"))
    rows = {(r["actual_block"], r["mode"]): r for r in report["trials"]}
    assert len(rows) == len(report["trials"]) == 15
    for (block, mode), row in rows.items():
        assert row["passed"]
        wait = report["flight"]["duration_s"] if mode in ("fresh", "stale") else 0
        for total, motion in (("total_s", "ground_s"), ("total_dock_s", "dock_s")):
            assert row[total] == pytest.approx(row[motion] + wait)
        if mode == "fresh":
            assert row["message"] == rows[block, "fixed"]["message"]
            assert row["total_s"] > rows[block, "wide"]["total_s"]
            assert row["total_s"] - rows[block, "ground"]["total_s"] == pytest.approx(
                -7.53 if block == 1 else 4)


def test_map_planner_avoids_unknown_and_beams_stop_at_walls():
    grid = np.full((11, 11), 254, dtype=np.uint8)
    grid[3:8, 5] = 205
    path = plan(grid, (2, 5), (8, 5), radius=1)
    assert len(path) > 7
    assert all(grid[y, x] == 254 for x, y in path)
    grid[:, 5] = 0
    with pytest.raises(ValueError, match="No route"):
        plan(grid, (2, 5), (8, 5), radius=1)
    seen = scan(grid, [(2, 5)])
    assert seen[5, 5] == 0 and np.all(seen[:, 6:] == 205)

