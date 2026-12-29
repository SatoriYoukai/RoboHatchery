"""The example runs as an external consumer of the public APIs."""

import json

import mujoco
import numpy as np
import pytest

from examples.community import recheck, transfer
from robotfoundry.policy import Policy
from robotfoundry.scene import layout_for, make_xml


def test_external_layout_and_mass():
    original = layout_for(700, 2)
    layout = transfer.crossed_parts(700, 2)
    for name, (x, *rest) in original["parts"].items():
        assert layout["parts"][name] == (-x, *rest)
    base = mujoco.MjModel.from_xml_string(make_xml(layout))
    heavy = mujoco.MjModel.from_xml_string(transfer.heavy_gripper(layout))
    difference = heavy.body("wrist").mass[0] - base.body("wrist").mass[0]
    assert difference == pytest.approx(0.10)


def test_separate_training_and_probe(tmp_path):
    with pytest.raises(ValueError, match="overlaps"):
        transfer.compare(tmp_path, transfer.TRAIN[0])
    np.savez(tmp_path / "700.npz", seed=transfer.PROBE, level=2)
    with pytest.raises(ValueError, match="seed or level"):
        transfer.compare(tmp_path)


def test_external_demonstrations(tmp_path):
    transfer.record(tmp_path)
    receipt = transfer.compare(tmp_path)
    probe = tmp_path / f"probe-{transfer.PROBE}.json"
    report = json.loads(probe.read_text(encoding="utf-8"))
    total = 0
    for seed in transfer.TRAIN:
        with np.load(tmp_path / f"{seed}.npz", allow_pickle=False) as trace:
            total += len(trace["obs"])
    assert total == report["receipt"]["training_rows"] > 0
    assert receipt["success"] == {"nearest": False, "joint": True}
    results = report["results"]
    assert results["joint"]["success"]
    assert not results["nearest"]["success"]
    assert receipt["failures"] == {"nearest": "place_controller"}
    assert results["nearest"]["lifted"] == ["controller"]
    for result in results.values():
        assert result["seed"] == transfer.PROBE
        with np.load(tmp_path / result["trace"], allow_pickle=False) as trace:
            assert trace["action"].shape == (len(trace["obs"]), 4)


def test_recheck_without_local_metadata(tmp_path, monkeypatch):
    monkeypatch.setenv("USER", "private-contributor")
    monkeypatch.setenv("USERNAME", "private-contributor")
    monkeypatch.chdir(tmp_path)
    receipt = recheck.recheck(500, 1)
    assert receipt["recipe"] == "gantry-l2"
    assert receipt["successes"] + len(receipt["failed_seeds"]) == 1
    assert len(receipt["sha256"]) == 64
    assert set(receipt["versions"]) == {"code", "robohatchery", "python", "numpy", "mujoco"}
    serialized = json.dumps(receipt)
    assert "private-contributor" not in serialized
    assert tmp_path.name not in serialized


def test_retrain_from_shared_data():
    """The published demonstrations should explain the published actions."""
    folder = recheck.ROOT / "catalog/assets/gantry-l2"
    heads = []
    seen = set()
    for name in ("pick", "place"):
        with np.load(folder / f"{name}.npz", allow_pickle=False) as demo:
            seeds = set(demo["seed"])
            assert not seen.intersection(seeds)
            seen.update(seeds)
            heads.append(Policy.fit(demo["obs"], demo["action"], demo["phases"]))

    retrained = Policy.merge(*heads)
    published = Policy.load(folder / "AB.npz")
    with np.load(folder / "rollout-500.npz", allow_pickle=False) as rollout:
        assert rollout["seed"].item() == 500 and 500 not in seen
        x, phases = rollout["obs"], rollout["phases"]
        assert len(x) > 0
        for policy in (published, retrained):
            np.testing.assert_allclose(
                policy.predict_batch(x, phases), rollout["action"], rtol=0, atol=1e-8
            )
