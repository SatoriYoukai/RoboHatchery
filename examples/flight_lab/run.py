"""Compare the same warehouse pilot with direct and four-rotor actuation."""

import argparse
from collections import deque
from dataclasses import asdict, dataclass
import csv
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from examples.warehouse import pilot, run, world
from . import motors


@dataclass(frozen=True)
class Case:
    name: str
    direct: bool = False
    hover: bool = False
    tau: float = .072
    crosswind: float = 0.
    delay_ms: int = 0
    limit: float = 1.
    initial_hover: bool = True
    moment_scale: float = 1.


CASES = (
    Case("hold-direct", direct=True, hover=True),
    Case("hold-rotors", hover=True),
    Case("original", direct=True),
    Case("instant", tau=0.),
    Case("lag25", tau=.025),
    Case("lag72"),
    Case("airflow-direct", direct=True, crosswind=.6),
    Case("airflow", crosswind=.6),
    Case("delay-direct", direct=True, delay_ms=40),
    Case("delay", delay_ms=40),
    Case("rpm-limit", limit=.65),
    Case("unspun", initial_hover=False),
    # Follow-ups after the 40 ms delay trial made contact.
    Case("delay20-direct", direct=True, delay_ms=20),
    Case("delay20", delay_ms=20),
    Case("delay40-instant", delay_ms=40, tau=0.),
    Case("delay40-lag25", delay_ms=40, tau=.025),
    Case("delay40-relaxed", delay_ms=40, moment_scale=25.),
)
FIELDS = ("t_s", "x_m", "y_m", "z_m", "error_m", "lateral_m", "fluid_N",
          "request_N", "actual_N", "request_Mx_Nm", "request_My_Nm", "request_Mz_Nm",
          "actual_Mx_Nm", "actual_My_Nm", "actual_Mz_Nm",
          "rpm0", "rpm1", "rpm2", "rpm3", "cmd0", "cmd1", "cmd2", "cmd3")


def addresses(model):
    j = model.body("cf2").jntadr[0]
    return model.jnt_qposadr[j], model.jnt_dofadr[j]


def simulate(case, direct_model, rotor_model, record=None):
    if case.direct and case.moment_scale != 1:
        raise ValueError("The original direct actuators must retain their limits")
    # A diagnostic may alter only the controller buffer's upstream clip.
    axes = [direct_model.actuator(n).id for n in ("x_moment", "y_moment", "z_moment")]
    saved = direct_model.actuator_ctrlrange[axes].copy()
    wind = [m.opt.wind.copy() for m in (direct_model, rotor_model)]
    try:
        direct_model.actuator_ctrlrange[axes] = saved * case.moment_scale
        return _simulate(case, direct_model, rotor_model, record)
    finally:
        direct_model.actuator_ctrlrange[axes] = saved
        for m, w in zip((direct_model, rotor_model), wind):
            m.opt.wind[:] = w


def _simulate(case, direct_model, rotor_model, record):
    model = direct_model if case.direct else rotor_model
    model.opt.wind[:] = [0., case.crosswind, 0.]
    data = mj.MjData(model)
    # The original controller reads pose and velocity from a separate buffer.
    # This buffer is never stepped. The physics state is never overwritten.
    feedback = mj.MjData(direct_model)
    q, v = addresses(model)
    sq, sv = addresses(direct_model)
    dt = model.opt.timestep
    queue = deque(maxlen=1 + round(case.delay_ms * .001 / dt))
    motors_on = None if case.direct else motors.Drive(
        model, tau=case.tau, limit=case.limit, initial_hover=case.initial_hover)
    ids = [direct_model.actuator(n).id for n in ("body_thrust", "x_moment", "y_moment", "z_moment")]
    gears = direct_model.actuator_gear[ids, [2, 3, 4, 5]]
    thrust_low, thrust_high = direct_model.actuator_ctrlrange[ids[0]]
    moment_limits = direct_model.actuator_ctrlrange[ids[1:], 1]
    aircraft = model.body("cf2").id
    saturated = moment_hits = thrust_hits = 0
    contact = sample = end = None
    contact_geoms = []
    cruise = []
    if record is not None:
        record(model, data, motors_on)
    for i in range(1, round(pilot.END_S / dt) + 1):
        queue.append((data.qpos[q:q + 7].copy(), data.qvel[v:v + 6].copy()))
        feedback.qpos[sq:sq + 7], feedback.qvel[sv:sv + 6] = queue[0]
        feedback.time = 0. if case.hover else data.time
        pilot.control(direct_model, feedback)
        request_ctrl = feedback.ctrl[ids]
        requested = request_ctrl * gears
        thrust_hits += int(request_ctrl[0] <= thrust_low or request_ctrl[0] >= thrust_high)
        moment_hits += int(np.any(np.abs(request_ctrl[1:]) >= moment_limits))
        if case.direct:
            data.ctrl[ids] = feedback.ctrl[ids]
            actual = requested
            rpm = command = [None] * 4
        else:
            motors_on.apply(data, requested)
            saturated += int(np.any(motors_on.saturated))
            actual = motors_on.actual
            rpm, command = motors_on.rpm, motors_on.command
        mj.mj_step(model, data)
        if record is not None:
            record(model, data, motors_on)
        if data.warning.number.any() or not np.isfinite(data.qpos).all():
            raise RuntimeError(f"Invalid state in {case.name} at step {i}")
        t = round(data.time, 6)
        pos = data.qpos[q:q + 3]
        target = pilot.START if case.hover else pilot._reference(t)[0]
        error = float(np.linalg.norm(pos - target))
        fluid = float(np.linalg.norm(data.qfrc_fluid[v:v + 3]))
        cruise.append([t, *pos, error, abs(pos[1]), fluid, requested[0], actual[0],
                       *requested[1:], *actual[1:], *rpm, *command])
        # Contact and qfrc_fluid are evaluated at the beginning of this step.
        if any(aircraft in model.geom_bodyid[c.geom] for c in data.contact):
            contact = round(t - dt, 6)
            contact_geoms = sorted({model.geom(b).name for c in data.contact for a, b in (c.geom, c.geom[::-1])
                                    if model.geom_bodyid[a] == aircraft and model.geom_bodyid[b] != aircraft})
            break
        if t in (pilot.SAMPLE_S, pilot.END_S):
            marker = dict(error_m=error, xyz_m=pos.tolist(),
                          speed_m_s=float(np.linalg.norm(data.qvel[v:v+3])))
            if t == pilot.SAMPLE_S:
                sample = marker
                if not case.hover:
                    mj.mj_forward(model, data)
                    sample["observed"], sample["rays"] = run.observe(model, data, data.camera("survey").xpos)
            else:
                end = marker

    array = np.array(cruise, dtype=float)
    flight_ok = contact is None and sample is not None and end is not None
    accepted = flight_ok and sample["error_m"] < .01 and end["error_m"] < .01
    valid_report = sample is not None and sample.get("observed") == [1] if not case.hover else None
    spec = asdict(case)
    if case.direct:
        for field in ("tau", "limit", "initial_hover"):
            spec[field] = None
    report = dict(case=spec, sample=sample, end=end, completed=flight_ok, position_pass=accepted,
                  raw_ray_match=valid_report, first_contact_s=contact, contact_geoms=contact_geoms,
                  contact_step_end_s=t if contact is not None else None,
                  inspection_qualified=(bool(valid_report and sample["error_m"] < .01) if not case.hover else None),
                  steps=len(array), upstream_torque_limit_steps=moment_hits, upstream_thrust_limit_steps=thrust_hits,
                  peak_tracking_error_m=float(array[:, 4].max()),
                  peak_lateral_m=float(array[:, 5].max()),
                  peak_fluid_N=float(array[:, 6].max()),
                  peak_thrust_gap_N=float(np.abs(array[:, 7]-array[:, 8]).max()),
                  peak_torque_gap_Nm=float(np.linalg.norm(array[:, 9:12] - array[:, 12:15], axis=1).max()),
                  saturated_steps=saturated if not case.direct else None)
    if not case.direct:
        report["rpm_min"] = array[:, 15:19].min(axis=0).tolist()
        report["rpm_max"] = array[:, 15:19].max(axis=0).tolist()
    return report, cruise


def evaluate(cache, fetch, out):
    base = world.build(1, cache, fetch)
    rotor = motors.build(1, cache, fetch)
    out.mkdir(exist_ok=True, parents=True)
    info = dict(mujoco=mj.__version__, aircraft_revision=world.REVISION, dt_s=base.opt.timestep,
                kf_N_rpm2=motors.KF, km_Nm_rpm2=motors.KM,
                max_rpm=motors.MAX_RPM, trim_rpm=motors.TRIM_RPM.tolist(),
                mixing_matrix=motors.MIX.tolist(), rows=[])
    for case in CASES:
        report, rows = simulate(case, base, rotor)
        info["rows"].append(report)
        with (out / (case.name + ".csv")).open("w", newline="", encoding="utf-8") as fp:
            writer = csv.writer(fp)
            writer.writerow(FIELDS)
            for row in rows:
                writer.writerow(["" if v is None else f"{v:.10g}" for v in row])
        print(f"{case.name:18}  pass={report['position_pass']}  "
              f"peak={report['peak_tracking_error_m']*1000:8.2f} mm  first contact={report['first_contact_s']}",
              flush=True)
    (out / "results.json").write_text(json.dumps(info, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return info


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("runs/flight-lab"))
    args = parser.parse_args()
    evaluate(args.cache, args.fetch, args.out)


if __name__ == "__main__":
    main()
