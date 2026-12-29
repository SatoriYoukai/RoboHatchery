"""Exercise packet timing in a live cart scene without downloading aircraft assets."""

import json
from pathlib import Path

import numpy as np
import pytest

from examples.airground.parallel import trial


ROOT = Path(__file__).resolve().parents[1] / "examples" / "airground"


def test_message_in_motion_and_late_arrival():
    pose = np.array([0., 0., 1.502278])
    first = trial(1, pose, 200, 0)
    late = trial(1, pose, 200, 4000)
    assert first["passed"] and late["passed"]
    assert first["message"] == late["message"] == [1]
    assert first["packet_action"] == "turn_at_fork"
    assert late["packet_action"] == "already_committed"
    assert first["arrival_s"] == 2.0 < late["local_trigger_s"] < late["arrival_s"] == 6.0
    assert first["ground_s"] < late["ground_s"]
    # No route change before the data are available, including the sample tick.
    assert first["trace"][:11] == late["trace"][:11]
    with pytest.raises(ValueError, match="multiple"):
        trial(1, pose, 200, 1)


def test_published_controls_match():
    serial = json.loads((ROOT / "report.json").read_text(encoding="utf-8"))
    parallel = json.loads((ROOT / "parallel.json").read_text(encoding="utf-8"))
    controls = {(t["actual_block"], t["mode"]): t for t in serial["trials"]}
    assert {row["actual_block"] for row in parallel["layouts"]} == {-1, 0, 1}
    for row in parallel["layouts"]:
        block = row["actual_block"]
        assert row["local"]["ground_s"] == controls[block, "ground"]["total_s"]
        assert row["serial_zero_delay_s"] == controls[block, "fresh"]["total_s"]
        assert [t["delay_ms"] for t in row["simultaneous"]] == parallel["delays_ms"]
        for trial_result in row["simultaneous"]:
            assert trial_result["message"] == controls[block, "fresh"]["message"]
            assert trial_result["passed"]
            assert trial_result["arrival_s"] == parallel["sample_s"] + trial_result["delay_ms"] / 1000
            assert trial_result["total_s"] == max(parallel["flight_s"], trial_result["ground_s"])
