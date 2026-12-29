"""Measure the role of passive fluid forces in one closed-loop warehouse flight."""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from . import pilot, run, world


def flight(model):
    """Drive the aircraft only. Wheel commands remain zero in both runs."""
    d = mj.MjData(model)
    dt = model.opt.timestep
    j = model.body("cf2").jntadr[0]
    q, v = model.jnt_qposadr[j], model.jnt_dofadr[j]
    xyz = d.qpos[q:q + 3]
    samples = [xyz.copy()]
    peak_force = peak_torque = 0.
    result = dict(density_kg_m3=model.opt.density, viscosity_Pa_s=model.opt.viscosity)
    for i in range(1, round(pilot.END_S / dt) + 1):
        pilot.control(model, d)
        mj.mj_step(model, d)
        samples.append(xyz.copy())
        # The free joint's first three generalized forces are forces, the rest moments.
        fluid = d.qfrc_fluid[v:v + 6]
        peak_force = max(peak_force, np.linalg.norm(fluid[:3]))
        peak_torque = max(peak_torque, np.linalg.norm(fluid[3:]))
        if i == round(pilot.SAMPLE_S / dt):
            mj.mj_forward(model, d)
            origin = d.camera("survey").xpos
            lanes, readings = run.observe(model, d, origin)
            result.update(sample_xyz_m=xyz.tolist(), ray_origin_m=origin.tolist(),
                          blocked=lanes, readings=readings)
    if d.warning.number.any() or not np.isfinite(samples).all():
        raise RuntimeError("Invalid flight trajectory")
    result.update(return_xyz_m=xyz.tolist(), peak_fluid_force_N=float(peak_force),
                  peak_fluid_torque_Nm=float(peak_torque))
    return result, np.array(samples)


def measure(cache=None, fetch=False):
    model = world.build(blocked=1, cache=cache, fetch=fetch)
    dt = model.opt.timestep
    aircraft = model.body("cf2")
    report = dict(mujoco=mj.__version__, aircraft=world.CF, revision=world.REVISION,
                  timestep_s=dt, sample_s=pilot.SAMPLE_S, duration_s=pilot.END_S,
                  wind_m_s=model.opt.wind.tolist(), mass_kg=float(aircraft.mass[0]),
                  geom_fluid_nonzero_entries=int(np.count_nonzero(model.geom_fluid)),
                  aircraft_geom_fluid_nonzero_entries=int(np.count_nonzero(
                      model.geom_fluid[model.geom_bodyid == aircraft.id])),
                  aircraft_gear={name: model.actuator(name).gear.tolist() for name in
                                 ("body_thrust", "x_moment", "y_moment", "z_moment")})
    # Independent start with all actuator commands zero, before any impact.
    d = mj.MjData(model)
    z = model.jnt_qposadr[aircraft.jntadr[0]] + 2
    start = d.qpos[z]
    d.ctrl[:] = 0.
    mj.mj_step(model, d, nstep=round(.1 / dt))
    report["unpowered_drop_100ms_m"] = float(start - d.qpos[z])
    report["default"], air = flight(model)
    # Keep the direct thrust / torque actuators active and change only passive forces.
    model.opt.density = model.opt.viscosity = 0.
    report["fluid_off"], off = flight(model)
    delta = np.linalg.norm(air - off, axis=1)
    peak = int(delta.argmax())
    report["position_difference_m"] = dict(
        maximum=float(delta[peak]), at_time_s=round(peak * dt, 6),
        sample=float(delta[round(pilot.SAMPLE_S / dt)]), end=float(delta[-1]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing verified aircraft files")
    parser.add_argument("--out", type=Path, default=Path("runs/warehouse/aircheck.json"))
    args = parser.parse_args()
    evidence = measure(args.cache, args.fetch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(evidence, indent=2, allow_nan=False)
    args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
