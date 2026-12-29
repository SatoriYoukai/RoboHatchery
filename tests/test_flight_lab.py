"""Independent rotor checks against the compiled MuJoCo generalized forces."""

import os
from pathlib import Path

import mujoco as mj
import numpy as np
import pytest

from examples.flight_lab import motors
from robotfoundry.menagerie import REVISION


# Hub bore centres from the original OBJ, in cf2x quadrant order.
HUB_XY = np.array([[.0320175, -.033362], [-.0332985, -.0333615],
                   [-.0332985, .031954], [.0320175, .031956]])
SIGNS = np.array([-1., 1., -1., 1.])
KF, KM = 3.16e-10, 7.94e-12
WEIGHT = .027 * 9.81
RATED = np.sqrt(2.25 * WEIGHT / (4 * KF))


@pytest.fixture(scope="module")
def model():
    root = Path(os.environ.get("ROBOHATCHERY_CACHE", Path.home() / ".cache" / "robotfoundry"))
    if not (root / REVISION / "bitcraze_crazyflie_2" / "cf2.xml").is_file():
        pytest.skip("Cache the aircraft and set ROBOHATCHERY_CACHE for offline tests")
    return motors.build(blocked=1, cache=root)


def expected(model, rpm):
    """Sum r cross F plus shaft reactions without using the allocator."""
    rpm2 = np.square(rpm)
    force = np.zeros((4, 3))
    force[:, 2] = KF * rpm2
    arm = np.array([model.site(name).pos for name in motors.SITES]) - model.body("cf2").ipos
    torque = np.cross(arm, force).sum(axis=0)
    torque[2] += KM * (rpm2 @ SIGNS)
    return np.r_[force.sum(axis=0), torque]


def measured(model, data):
    mj.mj_forward(model, data)
    assert not data.xfrc_applied.any() and not data.qfrc_applied.any()
    j = model.body("cf2").jntadr[0]
    v = model.jnt_dofadr[j]
    wrench = data.qfrc_actuator[v:v + 6].copy()
    # A MuJoCo free joint uses world translation and body rotation coordinates.
    wrench[:3] = data.body("cf2").xmat.reshape(3, 3).T @ wrench[:3]
    return wrench


def test_only_four_shaft_actuators_and_two_wheels(model):
    assert model.nu == 6
    assert len(set(motors.SITES)) == len(set(motors.MOTORS)) == 4
    names = {model.actuator(i).name for i in range(model.nu)}
    assert names == set(motors.MOTORS) | {"left_speed", "right_speed"}
    assert names.isdisjoint({"body_thrust", "x_moment", "y_moment", "z_moment"})
    for site, motor, xy in zip(motors.SITES, motors.MOTORS, HUB_XY):
        s, a = model.site(site), model.actuator(motor)
        assert s.bodyid[0] == model.body("cf2").id
        assert a.trntype[0] == mj.mjtTrn.mjTRN_SITE and a.trnid[0] == s.id
        np.testing.assert_allclose(s.pos[:2], xy, rtol=0, atol=4e-6)
        assert s.pos[2] == pytest.approx(.012953, abs=4e-6)
    assert motors.MAX_RPM == pytest.approx(RATED)
    assert model.opt.density == pytest.approx(1.225)
    assert model.opt.viscosity == pytest.approx(1.8e-5)


@pytest.mark.parametrize("rpm", [*np.eye(4) * 11000, np.array([9000, 12000, 10500, 17000])])
def test_individual_and_combined_wrenches_when_tilted(model, rpm):
    d = mj.MjData(model)
    q = model.jnt_qposadr[model.body("cf2").jntadr[0]]
    d.qpos[q + 3:q + 7] = [.8, -.1, .3, .5]
    mj.mj_normalizeQuat(model, d.qpos)
    drive = motors.Drive(model, tau=0., initial_hover=False)
    drive.set_rpm(d, rpm)
    ref = expected(model, rpm)
    np.testing.assert_allclose(measured(model, d), ref, rtol=1e-9, atol=1e-12)
    np.testing.assert_allclose(drive.actual, ref[2:], rtol=1e-9, atol=1e-12)


def test_hover_trim_compensates_for_offset_shafts(model):
    d = mj.MjData(model)
    drive = motors.Drive(model, initial_hover=True)
    target = np.array([WEIGHT, 0., 0., 0.])
    drive.apply(d, target)
    assert not drive.saturated.any()
    np.testing.assert_allclose(measured(model, d), np.r_[0., 0., target], atol=1e-11)
    assert np.ptp(drive.rpm) > 100.
    mj.mj_step(model, d, nstep=50)
    v = model.jnt_dofadr[model.body("cf2").jntadr[0]]
    np.testing.assert_allclose(d.qvel[v:v + 6], 0., atol=1e-9)


def test_mixed_saturation_applies_before_forces(model):
    d = mj.MjData(model)
    drive = motors.Drive(model, tau=0., limit=.75, initial_hover=False)
    # Include one negative and one excessive thrust while leaving the other two feasible.
    desired = np.array([-.01, .04, .06, .25])
    arm = np.array([model.site(s).pos for s in motors.SITES]) - model.body("cf2").ipos
    target = np.array([desired.sum(), desired @ arm[:, 1], -desired @ arm[:, 0],
                       (KM / KF) * (desired @ SIGNS)])
    drive.apply(d, target)
    rpm = np.sqrt(np.clip(desired / KF, 0., (.75 * RATED)**2))
    np.testing.assert_array_equal(drive.saturated, [True, False, False, True])
    np.testing.assert_allclose(drive.command, rpm, atol=1e-8)
    np.testing.assert_allclose(measured(model, d), expected(model, rpm), atol=1e-11)


def test_motor_step_and_coast_down_are_exponential_in_speed(model):
    d = mj.MjData(model)
    tau = .072
    drive = motors.Drive(model, tau=tau, initial_hover=False)
    count = round(tau / model.opt.timestep)
    for command in (np.full(4, 13000.), np.zeros(4)):
        initial = drive.rpm.copy()
        for k in range(1, count + 1):
            drive.set_rpm(d, command)
            decay = np.exp(-k * model.opt.timestep / tau)
            ref = command + (initial - command) * decay
            np.testing.assert_allclose(drive.rpm, ref, rtol=1e-10, atol=1e-9)
            np.testing.assert_allclose(measured(model, d), expected(model, ref), atol=1e-11)
            mj.mj_step(model, d)


def test_exact_command_boundary_is_feasible(model):
    d = mj.MjData(model)
    drive = motors.Drive(model, tau=0.)
    for speed in np.eye(4) * RATED:
        target = expected(model, speed)
        drive.apply(d, target[2:])
        assert not drive.saturated.any()
        np.testing.assert_allclose(measured(model, d), target, atol=1e-11)


@pytest.mark.parametrize("delay_ms,scale", [(20, 1.), (40, 1.), (40, 25.)])
def test_feedback_age_and_physical_model(model, monkeypatch, delay_ms, scale):
    """Trace the first 250 ms without relying on the runner's counters."""
    from examples.flight_lab import run
    from examples.warehouse import pilot, world

    base = world.build(cache=Path(os.environ.get(
        "ROBOHATCHERY_CACHE", Path.home() / ".cache" / "robotfoundry")))
    saved = base.actuator_ctrlrange.copy()
    q = model.jnt_qposadr[model.body("cf2").jntadr[0]]
    v = model.jnt_dofadr[model.body("cf2").jntadr[0]]
    history = [np.r_[model.qpos0[q:q + 7], np.zeros(6)]]
    lag = round(delay_ms * .001 / model.opt.timestep)
    step, control = mj.mj_step, pilot.control

    def check_age(m, d):
        np.testing.assert_array_equal(np.r_[d.qpos[q:q + 7], d.qvel[v:v + 6]],
                                      history[max(0, len(history) - 1 - lag)])
        np.testing.assert_array_equal(m.actuator("x_moment").ctrlrange, [-scale, scale])
        np.testing.assert_array_equal(m.actuator("body_thrust").ctrlrange, [0., .35])
        control(m, d)

    def check_step(m, d):
        assert m is model
        np.testing.assert_array_equal(np.r_[d.qpos[q:q + 7], d.qvel[v:v + 6]], history[-1])
        assert not d.xfrc_applied.any() and not d.qfrc_applied.any()
        step(m, d)
        history.append(np.r_[d.qpos[q:q + 7], d.qvel[v:v + 6]])

    monkeypatch.setattr(pilot, "END_S", .25)
    monkeypatch.setattr(pilot, "control", check_age)
    monkeypatch.setattr(mj, "mj_step", check_step)
    run.simulate(run.Case("audit", delay_ms=delay_ms, moment_scale=scale), base, model)
    assert len(history) == 126
    np.testing.assert_array_equal(base.actuator_ctrlrange, saved)
