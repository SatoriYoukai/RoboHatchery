"""Event-triggered warehouse inspection using four individually driven rotors."""

from math import asin, atan2, cos, pi, sin

import numpy as np

from examples.flight_lab import motors
from examples.warehouse import pilot


START = np.array(pilot.START)
CENTER = np.array(pilot.TARGET)
NORTH = np.array([.28, .35, 1.40])
SOUTH = np.array([.0, -.50, .77])
# All three times are relative to the first request.
RECHECK_S = 4.2
SOUTH_S = 12.5
HOME_S = 22.5
GUST_MPS = 4.5


def _leg(t, duration, a, b):
    """Smooth rest-to-rest position, velocity, acceleration and jerk."""
    u = min(1., max(0., t / duration))
    h = u * (1. - u)
    p = u**4 * (35. + u * (-84. + u * (70. - 20. * u)))
    v = 140. * h**3 / duration
    acc = 420. * h**2 * (1. - 2. * u) / duration**2
    jerk = 840. * h * (1. - 5. * h) / duration**3
    delta = b - a
    return a + p * delta, v * delta, acc * delta, jerk * delta


def _reference(t, elapsed):
    if elapsed is None:
        return _leg(t, 3.6, START, CENTER)
    if elapsed < 6.5:
        return _leg(elapsed, 3.2, CENTER, NORTH)
    if elapsed < 17.5:
        return _leg(elapsed - 6.5, 4.8, NORTH, SOUTH)
    return _leg(elapsed - 17.5, 4.2, SOUTH, START)


class Controller:
    """One stateful controller per simulation. Call once before each mj_step."""

    def __init__(self, model, wind=True):
        self.model = model
        self.wind = wind
        self.drive = motors.Drive(model, tau=.072, initial_hover=True)
        self.requested_at = None
        self.target = START.copy()
        body = model.body("cf2")
        joint = body.jntadr[0]
        self.q = model.jnt_qposadr[joint]
        self.v = model.jnt_dofadr[joint]
        self.mass = body.mass[0]
        self.inertia = body.inertia.copy()

    def update(self, data, request=False):
        if request and self.requested_at is None:
            self.requested_at = data.time
        elapsed = None if self.requested_at is None else data.time - self.requested_at
        self.target, speed, accel, jerk = _reference(data.time, elapsed)
        # A warehouse-wide crosswind acts only through MuJoCo's fluid model.
        gust = 0.
        if self.wind and elapsed is not None and .2 < elapsed < 1.6:
            gust = GUST_MPS * sin(pi * (elapsed - .2) / 1.4)**2
        self.model.opt.wind[:] = (0., gust, 0.)

        q, v = self.q, self.v
        pos = data.qpos[q:q + 3]
        vel = data.qvel[v:v + 3]
        omega = data.qvel[v + 3:v + 6]
        w, x, y, z = data.qpos[q + 3:q + 7]
        roll = atan2(2 * (w*x + y*z), 1 - 2 * (x*x + y*y))
        pitch = asin(min(1., max(-1., 2 * (w*y - z*x))))
        yaw = atan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z))

        nominal = accel - self.model.opt.gravity
        demand = nominal + 9. * (self.target - pos) + 5. * (speed - vel)
        thrust = self.mass * demand[2] / max(.65, cos(roll) * cos(pitch))
        tilt = np.array([-atan2(demand[1], demand[2]), atan2(demand[0], demand[2]), 0.])
        rate = np.array([-jerk[1], jerk[0], 0.]) / nominal[2]
        # Around hover, the moment has approximately the same first-order
        # lag as RPM. Use the previous motor moment to damp the third pole.
        k = 22.
        tau = self.drive.tau
        angle_error = tilt - (roll, pitch, yaw)
        alpha = tau * (k**3 * angle_error + 3. * k**2 * (rate - omega))
        torque = self.inertia * alpha + (1. - 3. * k * tau) * self.drive.actual[1:]
        self.drive.apply(data, [thrust, *torque])


