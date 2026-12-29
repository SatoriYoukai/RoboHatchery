"""Offline physics checks. Set ROBOHATCHERY_CACHE to the verified Menagerie cache."""

import os
from pathlib import Path
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np
import pytest

from examples.warehouse import pilot, plant
from examples.warehouse.world import build
from robotfoundry.menagerie import REVISION


@pytest.mark.parametrize("blocked", [1, -1, 0])
def test_static_sight_lines(blocked):
    """Test the visible geometry, including trim. No aircraft download required."""
    xml = ET.fromstring(plant.build(blocked))
    ET.SubElement(xml, "compiler", angle="radian")
    root = Path(plant.__file__).parent
    assets = {t.get("file"): (root / t.get("file")).read_bytes()
              for t in xml.findall("asset/texture[@file]")}
    m = mj.MjModel.from_xml_string(ET.tostring(xml, encoding="unicode"), assets=assets)
    d = mj.MjData(m)
    mj.mj_forward(m, d)
    for side, direction in ((1, "north"), (-1, "south")):
        for height in (.70, 1.50):
            start = np.array([0., 0., height])
            ray = np.array([0., side * .7, 0.]) - start
            expected = np.linalg.norm(ray)
            hit = np.empty(1, np.int32)
            dist = mj.mj_ray(m, d, start, ray / expected, None, True, -1, hit)
            assert dist > 0
            if height == .70:
                assert m.geom(hit[0]).name == "rack_" + direction
            elif blocked == side:
                assert expected - dist > .08
                assert abs((start + ray * dist / expected)[2] - .36) < .01
            else:
                assert dist == pytest.approx(expected, abs=.005)


@pytest.fixture(scope="module")
def cache():
    root = Path(os.environ.get("ROBOHATCHERY_CACHE", Path.home() / ".cache" / "robotfoundry"))
    if not (root / REVISION / "bitcraze_crazyflie_2" / "cf2.xml").is_file():
        pytest.skip("Set ROBOHATCHERY_CACHE after caching the Crazyflie. No downloads in tests.")
    return root


@pytest.fixture(scope="module")
def model(cache):
    return build(blocked=1, cache=cache)


def test_unpowered_aircraft_and_unconstrained_payload(model):
    """No hovering without thrust, no welded cargo and no moving reference bodies."""
    assert model.nmocap == 0
    for name in ("cf2", "cart", "bin"):
        body = model.body(name)
        assert body.parentid[0] == 0
        assert model.jnt_type[body.jntadr[0]] == mj.mjtJoint.mjJNT_FREE
    assert model.body("bin").mass[0] == pytest.approx(.25)
    assert model.body("cf2").mass[0] == pytest.approx(.027)
    data = mj.MjData(model)
    # Apply a one-time lateral velocity to the loose load, then release it.
    v = model.jnt_dofadr[model.body("bin").jntadr[0]]
    data.qvel[v + 1] = 1.5
    mj.mj_forward(model, data)
    start = data.body("cf2").xpos.copy()
    mj.mj_step(model, data, nstep=round(.1 / model.opt.timestep))
    mj.mj_forward(model, data)
    assert data.body("cf2").xpos[2] == pytest.approx(
        start[2] + .5 * model.opt.gravity[2] * data.time**2, abs=.003)
    assert data.body("bin").xpos[1] - data.body("cart").xpos[1] > .05


def test_aircraft_and_payload_share_contact_solver(model):
    """Counterfactual initial condition only. The two normal trials avoid contact."""
    d = mj.MjData(model)
    aircraft, cargo = model.body("cf2"), model.body("bin")
    q = model.jnt_qposadr[aircraft.jntadr[0]]
    d.qpos[q:q + 3] = cargo.pos + [0, 0, .11]
    force = np.zeros(6)
    for _ in range(round(.2 / model.opt.timestep)):
        mj.mj_step(model, d)
        for i, c in enumerate(d.contact):
            if set(model.geom_bodyid[c.geom]) == {aircraft.id, cargo.id}:
                mj.mj_contactForce(model, d, i, force)
                if force[0] > 0:
                    assert .05 < d.time < .2
                    return
    pytest.fail("No normal reaction between the free-falling aircraft and the bin")


def test_pitch_and_thrust_drive_the_survey(model):
    """Integrate the pilot from rest without the trial or its replay writer."""
    data = mj.MjData(model)
    for goal, t in ((pilot.TARGET, pilot.SAMPLE_S), (pilot.START, pilot.END_S)):
        for _ in range(round((t - data.time) / model.opt.timestep)):
            pilot.control(model, data)
            mj.mj_step(model, data)
        mj.mj_forward(model, data)
        assert np.linalg.norm(data.body("cf2").xpos - goal) < .01
        assert np.linalg.norm(data.body("cf2").cvel[3:]) < .02
        assert not data.warning.number.any()


def test_wheel_braking_takes_time(model):
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    start = data.body("cart").xpos[0]
    wheels = model.actuator_trntype == mj.mjtTrn.mjTRN_JOINT
    assert wheels.sum() == 2
    data.ctrl[wheels] = 6.
    data.ctrl[model.actuator("body_thrust").id] = -.027 * model.opt.gravity[2]
    mj.mj_step(model, data, nstep=round(.5 / model.opt.timestep))
    mj.mj_forward(model, data)
    x = data.body("cart").xpos[0]
    speed = data.body("cart").cvel[3]
    assert x > start + .1
    assert abs(data.body("bin").xpos[0] - x) < .05
    data.ctrl[wheels] = 0
    mj.mj_step(model, data, nstep=round(.01 / model.opt.timestep))
    mj.mj_forward(model, data)
    assert data.body("cart").xpos[0] > x
    assert 0 < data.body("cart").cvel[3] < speed


@pytest.mark.parametrize("mode", ["fresh", "local"])
def test_recorded_poses_are_physics_states(model, mode, monkeypatch):
    """Observe integration directly, independently of the replay writer."""
    from examples.warehouse.run import trial

    step = mj.mj_step
    dt = model.opt.timestep
    states = [model.qpos0.copy()]
    previous_v = np.zeros(model.nv)

    def observe(m, d, nstep=1):
        assert m is model
        assert np.array_equal(d.qpos, states[-1])
        assert np.array_equal(d.qvel, previous_v)
        assert not (d.qfrc_applied.any() or d.xfrc_applied.any())
        for _ in range(nstep):
            step(m, d)
            states.append(d.qpos.copy())
        previous_v[:] = d.qvel

    monkeypatch.setattr(mj, "mj_step", observe)
    result = trial(model, mode=mode)
    assert result["passed"] and result["contacts"] == 0
    assert result["low_message"] == [1, -1]
    assert result["message"] == result["high_message"] == [1]
    frames = result["frames"]
    times = np.array([row["t"] for row in frames])
    indices = np.rint(times / dt).astype(int)
    assert indices[0] == 0 and indices[-1] == len(states) - 1
    assert np.all(np.diff(indices) > 0)
    np.testing.assert_allclose(times, indices * dt, atol=1e-7)
    actual = np.asarray(states)[indices]
    for name in ("cart", "bin", "cf2"):
        q = model.jnt_qposadr[model.body(name).jntadr[0]]
        np.testing.assert_allclose([row[name] for row in frames], actual[:, q:q + 7],
                                   rtol=0, atol=1e-6)
    wheels = [model.joint(s).qposadr[0] for s in ("left", "right")]
    np.testing.assert_allclose([row["wheels"] for row in frames], actual[:, wheels],
                               rtol=0, atol=1e-6)
    cart = np.array([row["cart"][:2] for row in frames])
    cargo = np.array([row["bin"][:3] for row in frames])
    assert np.max(np.linalg.norm(cargo[:, :2] - cart, axis=1)) < .05
    assert np.min(cargo[:, 2]) > .11
    assert np.min(np.linalg.norm(cargo[:, :2] - [1.45, 0], axis=1)) < .065
    assert np.linalg.norm(cart[-1] - cart[0]) < .05
    events = {item["event"]: item["t"] for item in result["events"]}
    assert events["dock"] < events["stop"] == times[-1] == result["total_s"]
    before = cart[times <= pilot.SAMPLE_S]
    if mode == "fresh":
        assert events["depart"] == events["sample"] == pilot.SAMPLE_S
        assert np.max(np.linalg.norm(before - cart[0], axis=1)) < .005
        assert "detour" not in events
    else:
        assert events["depart"] == 0
        assert before[:, 1].max() > .5
        assert 0 < events["detour"] < events["dock"]
