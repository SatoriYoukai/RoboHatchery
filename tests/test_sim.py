"""Exercise physical controls, the learning boundary and the commissioning interlock."""
import mujoco as mj
import numpy as np
import pytest

from robotfoundry import sim
from robotfoundry.policy import Policy
from robotfoundry.scene import HOME, layout_for, make_xml


def test_replay_controls_without_policy_or_state_corrections():
    result, trace = sim.run(500, 2)
    assert result["success"]
    assert result["lifted"] == ["controller", "battery"]
    assert trace["powered"].sum() == 200
    np.testing.assert_array_equal(trace["seat_count"][trace["powered"]], 2)
    np.testing.assert_array_equal(trace["ctrl"][~trace["powered"], 5:], 0)
    assert np.any(trace["ctrl"][trace["powered"], 5:])
    assert abs(result["wheel_travel"] - result["distance"]) < .001

    model = mj.MjModel.from_xml_string(make_xml(layout_for(500, 2)))
    assert model.neq == model.nmocap == 0
    for body in ("controller", "battery", "rover"):
        assert model.jnt_type[model.body(body).jntadr[0]] == mj.mjtJoint.mjJNT_FREE
    data = mj.MjData(model)
    data.qpos[:5] = (HOME[1], HOME[0], HOME[2], HOME[3], HOME[3])
    mj.mj_forward(model, data)
    qpos, qvel = [], []
    for ctrl in trace["ctrl"]:
        data.ctrl[:] = ctrl
        mj.mj_step(model, data, nstep=10)
        mj.mj_forward(model, data)
        qpos.append(data.qpos.copy())
        qvel.append(data.qvel.copy())
    np.testing.assert_allclose(qpos, trace["qpos"], atol=1e-10, rtol=0)
    np.testing.assert_allclose(qvel, trace["qvel"], atol=1e-10, rtol=0)


@pytest.mark.parametrize("fault,reason", [
    ("open_grip", "pick_controller"),
    ("no_friction", "pick_controller"),
    ("skip_controller", "missing_or_unseated"),
    ("wrong_slot", "place_controller"),
    ("no_power", "no_power"),
    ("reverse_drive", "missed_target"),
])
def test_failures_are_observable(fault, reason):
    report, trace = sim.run(500, 2, fault=fault)
    assert report["success"] is False
    assert report["failure"] == reason
    if fault == "reverse_drive":
        assert report["powered"]
        assert report["target"] * report["distance"] < 0
    else:
        assert not report["powered"]
        assert not np.any(trace["ctrl"][:, 5:])
    if fault == "no_power":
        assert len(report["seated"]) == 2 and abs(report["distance"]) < .001


def test_assembled_policy_never_calls_teacher(monkeypatch):
    traces = [sim.run(seed, 1)[1] for seed in range(100, 108)]
    model = Policy.fit(*(np.concatenate([t[key] for t in traces])
                         for key in ("obs", "action", "phases")))

    def forbidden(*args):
        pytest.fail("Teacher called during learned evaluation")

    monkeypatch.setattr(sim, "_teacher", forbidden)
    report, arrays = sim.run(501, 1, pick=model, place=model, label="joint")
    assert report["success"]
    np.testing.assert_allclose(arrays["action"], arrays["ctrl"][arrays["sample_frame"], :4])


def test_high_drop_and_disconnected_motors_cannot_pass():
    from pathlib import Path

    weights = Path(__file__).resolve().parents[1] / "catalog/assets/gantry-l2/AB.npz"
    model = Policy.load(weights)

    class HighDrop:
        def predict_batch(self, obs, phases):
            corrupted = obs.copy()
            corrupted[:, 5] += .115
            return model.predict_batch(corrupted, phases)

    bad, _ = sim.run(500, 2, pick=model, place=HighDrop())
    assert not bad["success"] and bad["failure"] == "place_controller"
    assert bad["lifted"] == ["controller"] and not bad["powered"]

    def disconnected(layout):
        return make_xml(layout).replace("<motor ", '<motor gear="0" ')

    stuck, trace = sim.run(500, 2, pick=model, place=model, xml_factory=disconnected)
    assert np.any(trace["ctrl"][:, 5:]) and stuck["powered"]
    assert abs(stuck["distance"]) < .001
    assert not stuck["success"] and stuck["failure"] == "missed_target"
