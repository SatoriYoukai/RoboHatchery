"""Bridge regression checks. Only the opt-in test needs downloaded data."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from examples.bridge import assets, walk
from robotfoundry import bodies


ROOT = Path(__file__).resolve().parents[1]


def test_policy_pins_match_catalog():
    card = json.loads((ROOT / "catalog/resources/g1-policy.json").read_text(encoding="utf-8"))
    artifact, = card["artifacts"]
    assert card["version"] == assets.PLAYGROUND
    assert artifact["sha256"] == assets.SHA256
    assert artifact["url"].endswith(f"/{assets.PLAYGROUND}/{assets.POLICY}")


def test_no_implicit_download(monkeypatch, tmp_path):
    monkeypatch.setattr(bodies, "urlopen", lambda *a, **kw: pytest.fail("Network access"))
    with pytest.raises(FileNotFoundError, match="--fetch"):
        assets.load(tmp_path, False)


def test_lane_and_foot_motion_are_independent_checks():
    path = np.zeros((301, 3))
    path[:, 0] = np.linspace(0, 3, 301)
    path[:, 2] = 0.74
    feet = np.full((301, 2), 0.04)
    assert not walk.score(path, feet, 0.5)["checks"]["foot_motion"]
    feet[10::30, 0] = 0.10
    feet[25::30, 1] = 0.10
    assert walk.score(path, feet, 0.5)["passed"]
    path[100, 1] = -0.76
    assert not walk.score(path, feet, 0.5)["checks"]["lane"]
    path[100, 2] = 0.49
    assert not walk.score(path, feet, 0.5)["checks"]["upright"]


@pytest.mark.skipif("ROBOTFOUNDRY_BRIDGE_CACHE" not in os.environ, reason="optional bridge cache")
def test_mapped_servo_transfer(monkeypatch, tmp_path):
    monkeypatch.setattr(bodies, "urlopen", lambda *a, **kw: pytest.fail("Network access"))
    cache = Path(os.environ["ROBOTFOUNDRY_BRIDGE_CACHE"])
    bad = tmp_path / "bad.onnx"
    bad.write_bytes(b"wrong policy")
    with pytest.raises(ValueError, match="SHA-256"):
        assets.load(cache, False, bad)
    ref, target, weights = assets.load(cache, False)
    act, _, _ = walk.mapping(ref, target)
    fingers = sorted(set(range(target.nu)) - set(act))
    assert len(fingers) == 14 and all("hand" in target.actuator(i).name for i in fingers)
    assert target.neq == 0
    fields = ("body_mass", "body_inertia", "dof_frictionloss", "dof_armature", "dof_damping",
              "geom_contype", "geom_conaffinity", "actuator_forcerange", "actuator_ctrlrange",
              "actuator_gainprm", "actuator_biasprm")
    original = {key: getattr(target, key).copy() for key in fields}
    policy = walk.open_session(weights)
    stock, _ = walk.evaluate(ref, target, policy, 0.5)
    walk.tune(ref, target)
    for key, prior in original.items():
        rows = fingers if key in ("actuator_gainprm", "actuator_biasprm") else slice(None)
        np.testing.assert_array_equal(prior[rows], getattr(target, key)[rows])
    adapted, _ = walk.evaluate(ref, target, policy, 0.5)
    assert not stock["checks"]["upright"]
    assert adapted["passed"]
