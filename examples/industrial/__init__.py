"""MuJoCo insertion rig using dimensions from NIST IR 8198.

Only the peg and bore dimensions, tool mounting concept, and 17 N reference
come from that experiment. This is an independent simulator sensitivity test.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from math import cos, pi, sin, tan

import mujoco
import numpy as np


PEG_MM = 12.675
CHAMFER_MM = 1.27
FORCE_N = 17.0


@dataclass(frozen=True)
class Setup:
    bore_mm: float = 12.700
    faces: int = 256
    dt_us: int = 100
    friction: float = 0.2
    contact_ms: float = 0.5
    lateral_n_mm: float = 180.
    mass_kg: float = .05
    stroke_mm: float = 8.
    tilt_deg: float = 0.

    @property
    def radial_um(self):
        return (self.bore_mm - PEG_MM) * 500

    @property
    def geometry_um(self):
        c = cos(pi / self.faces)
        return 500 * (PEG_MM * (1 - c) + self.bore_mm * (1 / c - 1))

    def validate(self):
        if not (self.radial_um > 0 and 32 <= self.faces <= 512 and
                20 <= self.dt_us <= 200 and self.contact_ms * 1000 >= 2 * self.dt_us and
                0 < self.friction <= 1.5 and 0 < self.lateral_n_mm <= 1000 and
                0 < self.stroke_mm <= 10 and abs(self.tilt_deg) < 2 and
                .025 <= self.mass_kg <= .5):
            raise ValueError("Outside the rig's supported range")


def xml(s: Setup) -> str:
    """A chamfered convex peg against a ring of tangent box faces."""
    s.validate()
    radius = PEG_MM / 2000
    lead = CHAMFER_MM / 1000
    bore = s.bore_mm / 2000
    angles = [2 * pi * k / s.faces for k in range(s.faces)]
    vertices = [
        f"{r*cos(a):.14g} {r*sin(a):.14g} {z:.14g}"
        for r, z in ((radius-lead, 0.), (radius, lead), (radius, .026)) for a in angles
    ]
    outer_radius = .028575 / 2
    half = (outer_radius - bore) / 2
    width = outer_radius * tan(pi / s.faces)
    ring = "".join(
        f'<geom type="box" size="{half} {width} .006" '
        f'pos="{(bore+half)*cos(a)} {(bore+half)*sin(a)} -.006" euler="0 0 {a}"/>'
        for a in angles
    )
    k = s.lateral_n_mm * 1000
    d = 2 * np.sqrt(k * s.mass_kg)
    return f"""<mujoco model="Contact insertion">
      <compiler angle="radian"/>
      <option timestep="{s.dt_us*1e-6}" integrator="implicitfast" cone="elliptic"
              gravity="0 0 0" iterations="50" tolerance="1e-10" ccd_tolerance="1e-10"/>
      <default>
        <geom solref="{s.contact_ms*.001} 1" solimp=".98 .999 .00002"
              friction="{s.friction} .001 .0001" rgba=".21 .33 .46 1"/>
      </default>
      <asset><mesh name="pin" vertex="{' '.join(vertices)}"/></asset>
      <worldbody>
        {ring}
        <body name="tool">
          <joint name="x" type="slide" axis="1 0 0"/>
          <joint name="y" type="slide" axis="0 1 0"/>
          <joint name="z" type="slide" axis="0 0 1"/>
          <inertial pos="0 0 .015" mass="{s.mass_kg}" diaginertia=".0002 .0002 .0002"/>
          <geom name="pin" type="mesh" mesh="pin" rgba=".91 .61 .08 1"
                euler="0 {s.tilt_deg*pi/180} 0"/>
        </body>
      </worldbody>
      <actuator>
        <position joint="x" kp="{k}" kv="{d}"/>
        <position joint="y" kp="{k}" kv="{d}"/>
        <position joint="z" kp="30000" kv="{2*np.sqrt(30000*s.mass_kg)}"/>
      </actuator>
    </mujoco>"""


def run(setup: Setup, offset_um: float, *, angle_deg=0., retract=True):
    """One prescribed stroke, recording the state and contact load at every physics step."""
    if not (0 <= offset_um <= 2500 and np.isfinite(angle_deg)):
        raise ValueError("Use a nonnegative offset up to 2500 micrometres and a finite angle")
    m = mujoco.MjModel.from_xml_string(xml(setup))
    d = mujoco.MjData(m)
    a = angle_deg * pi / 180
    d.qpos[:] = [offset_um*1e-6*cos(a), offset_um*1e-6*sin(a), .001]
    d.ctrl[:] = d.qpos
    dt = m.opt.timestep
    t = np.arange(round(.70 / dt)) * dt
    progress = np.clip(np.minimum(t, .66 - t) / .30 if retract else t / .30, 0., 1.)
    command = .001 - (setup.stroke_mm + 1) * .001 * progress**2 * (3 - 2 * progress)
    trace = np.empty((len(t), 12))
    wrench = np.empty(6)
    for i, z in enumerate(command):
        d.ctrl[2] = z
        mujoco.mj_step(m, d)
        # qfrc_constraint corresponds to the pre-integration state in xpos.
        # The three translational axes have no limits or other constraint forces.
        x, y, h = d.xpos[1]
        fx, fy, fz = d.qfrc_constraint
        force = (fx*fx + fy*fy + fz*fz)**.5
        overlap = max(0., -np.min(d.contact.dist))*1e6 if d.ncon else 0.
        normal_sum = 0.
        for j in range(d.ncon):
            mujoco.mj_contactForce(m, d, j, wrench)
            normal_sum += wrench[0]
        trace[i] = (t[i], z*1e3, x*1e6, y*1e6, h*1e3, fx, fy, fz, force, overlap, d.ncon, normal_sum)
        if force >= FORCE_N:
            trace = trace[:i+1]
            break
    if np.any(d.warning.number) or not np.isfinite(trace).all():
        raise FloatingPointError("Invalid physics result")
    peak = float(trace[:, 8].max())
    penetration = float(trace[:, 9].max())
    depth = float(-trace[:, 4].min())
    seated = (trace[:, 0] >= .34) & (trace[:, 0] < .36)
    returned = (trace[:, 0] >= .68)
    hit_goal = bool(seated.any() and np.all(-trace[seated, 4] >= 7.8))
    extracted = bool(returned.any() and np.all(trace[returned, 4] > .8)
                     and np.all(trace[returned, 10] == 0))
    outcome = ("force_limit" if peak >= FORCE_N else "short_stroke" if not hit_goal else
               "not_extracted" if not extracted else "completed")
    return dict(setup=asdict(setup), offset_um=offset_um, angle_deg=angle_deg,
                retract=retract, peak_normal_sum_N=float(trace[:, 11].max()),
                radial_um=round(setup.radial_um, 8), geometry_bound_um=setup.geometry_um,
                overlap_um=penetration, overlap_fraction=penetration/setup.radial_um,
                resolution_flag=bool((setup.geometry_um + penetration) > setup.radial_um / 4),
                peak_N=peak, peak_axial_N=float(np.abs(trace[:, 7]).max()),
                contact_steps=int(np.count_nonzero(trace[:, 10])), depth_mm=depth,
                final_height_mm=float(trace[-1, 4]), outcome=outcome), trace
