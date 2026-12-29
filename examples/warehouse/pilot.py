"""Low-speed shelf inspection using the Crazyflie site thrust and moments."""

from math import asin, atan2, cos

import numpy as np
from numpy.polynomial import Polynomial


START = (-1.1, 0.0, 0.82)
TARGET = (0.0, 0.0, 1.5)
SAMPLE_S = 4.2
END_S = 9.2
_LEG = 3.75
_RETURN = 5.0

# A rest-to-rest path with zero velocity, acceleration, jerk and snap at
# both ends. The last two derivatives determine pitch rate and moment.
_S = Polynomial([0] * 5 + [126, -420, 540, -315, 70])
_PATH = tuple(_S.deriv(k) / _LEG**k for k in range(5))
_TRAVEL = np.subtract(TARGET, START)


def _reference(t):
    returning = t >= _RETURN
    u = min(1.0, max(0.0, (t - (_RETURN if returning else 0.0)) / _LEG))
    travel = -_TRAVEL if returning else _TRAVEL
    pos, vel, acc, jerk, snap = (travel * p(u) for p in _PATH)
    return pos + (TARGET if returning else START), vel, acc, jerk, snap


def control(model, data):
    """Set only cf2 actuator commands. Start level and facing world +X."""
    body = model.body("cf2")
    joint = body.jntadr[0]
    q = model.jnt_qposadr[joint]
    v = model.jnt_dofadr[joint]
    pos = data.qpos[q:q + 3]
    vel = data.qvel[v:v + 3]
    omega = data.qvel[v + 3:v + 6]
    w, x, y, z = data.qpos[q + 3:q + 7]
    roll = atan2(2 * (w*x + y*z), 1 - 2 * (x*x + y*y))
    pitch = asin(min(1.0, max(-1.0, 2 * (w*y - z*x))))
    yaw = atan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z))

    target, speed, accel, jerk, snap = _reference(data.time)
    force = accel - model.opt.gravity
    command = force + 4 * (target - pos) + 4 * (speed - vel)
    thrust = body.mass[0] * command[2] / (cos(roll) * cos(pitch))
    tilt = np.array([-atan2(command[1], command[2]), atan2(command[0], command[2]), 0])

    # Differentiate the nominal atan2(ax, az - gz) twice so that the
    # craft starts braking before reaching the shelf.
    norm2 = force @ force
    rate = (force[2] * jerk[0] - force[0] * jerk[2]) / norm2
    angular_acc = (force[2] * snap[0] - force[0] * snap[2] - 2 * rate * (force @ jerk)) / norm2
    alpha = 144 * (tilt - (roll, pitch, yaw)) - 24 * omega
    alpha[1] += angular_acc + 24 * rate
    moments = body.inertia * alpha

    for name, axis, value in zip(
        ("body_thrust", "x_moment", "y_moment", "z_moment"), (2, 3, 4, 5), (thrust, *moments)
    ):
        motor = model.actuator(name)
        low, high = motor.ctrlrange
        data.ctrl[motor.id] = max(low, min(high, value / motor.gear[axis]))
