"""Four motor channels for the local MuJoCo warehouse simulation.

Keep the Menagerie inertia, collision meshes, air and gravity. Propulsion
coefficients and motor order follow
https://github.com/utiasDSL/gym-pybullet-drones/blob/cb844bf/gym_pybullet_drones/assets/cf2x.urdf
with the thrust-to-weight cap and reaction signs from BaseAviary.py there.
The 72 ms first-order RPM response is a transfer assumption from the CF2.1
fit in https://arxiv.org/pdf/2404.07837 (Eq. 6, Fig. 2). The paper's Fig. 7
gives a different torque/thrust ratio (0.004548 m vs ~0.0251 m here).
These sources do not jointly identify this simulation. No hardware interface.
"""

from math import expm1, isfinite, sqrt
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np

from examples.warehouse import rotors, world


KF = 3.16e-10  # N/RPM^2
KM = 7.94e-12  # N m/RPM^2
WEIGHT = 0.027 * 9.81  # N in this warehouse
HOVER_RPM = sqrt(WEIGHT / (4 * KF))  # nominal equal-load reference only
MAX_RPM = sqrt(2.25 * WEIGHT / (4 * KF))
SITES = tuple(f"cf2_hub_{i}" for i in range(4))
MOTORS = tuple(f"cf2_motor_{i}" for i in range(4))

# OBJ hub bores, in CF2X order (+-), (--), (-+), (++).
# The visual alias in warehouse.rotors is independent of physical RPM.
VISUAL_INDEX = (2, 0, 1, 3)
HUBS = np.array([(*rotors._ROTORS[i][:2], 0.012953) for i in VISUAL_INDEX])
YAW = np.array([-1., 1., -1., 1.]) * (KM / KF)
# Each column maps one upward force [N] to [Fz, Mx, My, Mz] about the COM.
MIX = np.vstack((np.ones(4), HUBS[:, 1], -HUBS[:, 0], YAW))
_INVERSE = np.linalg.inv(MIX)
TRIM_RPM = np.sqrt(_INVERSE[:, 0] * WEIGHT / KF)


def _replace_propulsion(xml):
    body = xml.find("worldbody/body[@name='cf2']")
    actuators = xml.find("actuator")
    for name in ("body_thrust", "x_moment", "y_moment", "z_moment"):
        actuators.remove(actuators.find(f"motor[@name='{name}']"))
    body.remove(body.find("site[@name='actuation']"))
    for site, motor, hub, yaw in zip(SITES, MOTORS, HUBS, YAW):
        ET.SubElement(body, "site", name=site, pos=" ".join(map(str, hub)),
                      size=".001", rgba="0 0 0 0")
        # One native scalar motor per hub. MuJoCo computes the moment arm.
        # Drive limits individual RPM before converting RPM to force.
        ET.SubElement(actuators, "motor", name=motor, site=site,
                      gear=f"0 0 1 0 0 {yaw}")


def build(blocked=1, cache=None, fetch=False):
    """The floor, rack, movable robots and cargo all share the same contact solver."""
    xml, assets = world._aircraft(cache, fetch)
    _replace_propulsion(xml)
    xml.find("compiler").attrib.update(angle="radian", inertiafromgeom="auto")
    xml.find("option").attrib.update(integrator="implicitfast", cone="elliptic", timestep=".002")
    visual = ET.SubElement(xml, "visual")
    ET.SubElement(visual, "global", offwidth="1920", offheight="1080", fovy="42")
    ET.SubElement(visual, "quality", shadowsize="2048", offsamples="4")
    ET.SubElement(visual, "headlight", ambient=".2 .2 .2", diffuse=".3 .3 .3", specular=".1 .1 .1")
    ET.SubElement(visual, "map", znear=".0008", zfar="8", shadowscale="1.1")
    ET.SubElement(xml, "statistic", center="0 0 .45", extent="5")

    for fragment in (world.plant.build(blocked), world.cart.build()):
        for tag in ET.fromstring(fragment):
            section = xml.find(tag.tag)
            if section is None:
                xml.append(tag)
            else:
                section.extend(tag)
    chassis = xml.find(".//body[@name='cart']")
    ET.SubElement(chassis, "camera", name="onboard", pos=".163 0 .09",
                  xyaxes="0 -1 0 .122 0 .9925", fovy="72")
    for image in (world.ROOT / "assets").glob("*.png"):
        assets[f"assets/{image.name}"] = image.read_bytes()
    return mj.MjModel.from_xml_string(ET.tostring(xml, encoding="unicode"), assets=assets)


def _vector(values):
    values = np.asarray(values, dtype=float)
    if values.shape != (4,) or not np.isfinite(values).all():
        raise ValueError("expected four finite values")
    return values


class Drive:
    """Per-rollout state. Call once before each mj_step, reset by recreating."""

    def __init__(self, model, tau=.072, limit=1., initial_hover=False):
        if not isfinite(tau) or tau < 0 or not isfinite(limit) or limit < 0:
            raise ValueError("tau and limit must be finite and nonnegative")
        self.ids = np.array([model.actuator(name).id for name in MOTORS])
        self.max_rpm = MAX_RPM * limit
        self.tau = tau
        self.alpha = 1. if tau == 0 else -expm1(-model.opt.timestep / tau)
        initial = TRIM_RPM if initial_hover else np.zeros(4)
        self.rpm = np.minimum(initial, self.max_rpm)
        self.command = self.rpm.copy()
        self.saturated = initial > self.max_rpm
        self.actual = MIX @ (KF * self.rpm**2)

    def apply(self, data, wrench):
        """Allocate body [Fz, Mx, My, Mz] in N and N m, clipping each motor."""
        force = _INVERSE @ _vector(wrench)
        # Roundoff in the inverse mix must not report clipping when a
        # feasible single-rotor command lies exactly on a boundary.
        cap = KF * self.max_rpm**2
        tol = 16 * np.finfo(float).eps * max(cap, np.max(np.abs(force)))
        force[np.abs(force) <= tol] = 0.
        requested = np.sqrt(np.maximum(force, 0.) / KF)
        requested[np.abs(force - cap) <= tol] = self.max_rpm
        self.set_rpm(data, requested)
        self.saturated |= force < 0.

    def set_rpm(self, data, command):
        """Advance the RPM filter exactly for one held setpoint, then apply N."""
        command = _vector(command)
        self.saturated[:] = (command < 0.) | (command > self.max_rpm)
        np.clip(command, 0., self.max_rpm, out=self.command)
        if self.tau == 0:
            self.rpm[:] = self.command
        else:
            self.rpm += self.alpha * (self.command - self.rpm)
        force = KF * self.rpm**2
        data.ctrl[self.ids] = force
        self.actual[:] = MIX @ force
