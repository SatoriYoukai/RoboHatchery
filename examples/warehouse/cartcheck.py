"""CPU-only traction and cargo checks on the filmed north-blocked local trial."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import mujoco as mj
import numpy as np

from examples.warehouse import run


def rolling_check(frames):
    """Compare signed wheel arcs with each axle end's planar travel at 50 Hz."""
    path = np.array([row["cart"] for row in frames])
    angles = np.array([row["wheels"] for row in frames])
    w, x, y, z = path[:, 3:].T
    yaw = np.unwrap(np.arctan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z)))
    middle = (yaw[1:] + yaw[:-1]) / 2
    dx, dy = np.diff(path[:, :2], axis=0).T
    forward = dx * np.cos(middle) + dy * np.sin(middle)
    turn = np.diff(yaw) * run.TRACK / 2
    expected = np.column_stack([forward - turn, forward + turn])
    error = np.diff(angles, axis=0) * run.RADIUS - expected
    return dict(absolute_yaw_deg=round(float(np.degrees(np.abs(np.diff(yaw)).sum())), 3),
                rolling_error_m=round(float(np.abs(error).sum()/2), 4))


def check(case, cache):
    m = run.world.build(blocked=1, cache=cache)
    floor = m.geom("floor").id
    cart, cargo = (m.body(name).id for name in ("cart", "bin"))
    wheels = [m.joint(n).bodyid.item() for n in ("left", "right")]
    motors = [m.actuator(n + "_speed").id for n in ("left", "right")]

    def collider(body, shape):
        index, = np.where((m.geom_bodyid == body) & (m.geom_type == shape) & (m.geom_contype > 0))[0]
        return int(index)

    assert m.body_mass[cargo] == .25 and m.neq == 0
    for body in (cart, cargo):
        assert m.jnt_type[m.body_jntadr[body]] == mj.mjtJoint.mjJNT_FREE
    box = mj.mjtGeom.mjGEOM_BOX
    deck, tote = collider(cart, box), collider(cargo, box)
    tires = [collider(w, mj.mjtGeom.mjGEOM_CYLINDER) for w in wheels]
    if case == "no_torque":
        m.actuator_forcerange[motors] = 0
    elif case in ("tires_only", "low_traction"):
        m.geom_friction[tires, 0] = .001
        if case == "low_traction":
            m.geom_friction[floor, 0] = .001
    elif case == "slippery_deck":
        m.geom_friction[[deck, tote], 0] = .005

    # Observe the original loop, including its failure paths and time limit.
    step, ray = mj.mj_step, run.ray
    effective = {}
    hits = set()
    peak_torque = rim = force = depth = 0.
    floor_time = first_slip = None
    worst_pair = None
    wheel_dofs = m.jnt_dofadr[m.actuator_trnid[motors, 0]]
    chassis_dof = m.body_dofadr[cart]
    checks = {frozenset((floor, t)): str(i) for i, t in enumerate(tires)}
    checks[frozenset((deck, tote))] = "cargo"
    skids = set(np.where((m.geom_bodyid == cart) & (m.geom_contype > 0))[0]) - {deck}
    for skid in skids:
        checks[frozenset((floor, skid))] = "skid"
    obstacles = {i: m.geom(i).name for i in range(m.ngeom)
                 if m.geom(i).name.startswith(("rack_", "pallet_"))}
    wrench = np.empty(6)

    def observe(model, d):
        nonlocal peak_torque, rim, force, depth, floor_time
        nonlocal first_slip, worst_pair
        if case == "straight":
            d.ctrl[motors] = 5.0 if d.time < 1.5 else 0.
        # Contact and xpos are from the pre-integration evaluation.
        # d.time labels the end of this 2 ms step. No impact interpolation.
        step(model, d)
        assert not d.qfrc_actuator[chassis_dof:chassis_dof + 6].any()
        peak_torque = max(peak_torque, *abs(d.actuator_force[motors]))
        rim += sum(abs(d.qvel[wheel_dofs])) * run.RADIUS * m.opt.timestep / 2
        if first_slip is None and np.linalg.norm(d.xpos[cargo, :2] - d.xpos[cart, :2]) > .05:
            first_slip = round(float(d.time), 3)
        for index, c in enumerate(d.contact):
            pair = frozenset(c.geom)
            if -c.dist > depth:
                depth = -c.dist
                worst_pair = [m.geom(g).name or m.body(m.geom_bodyid[g]).name or "wheel" for g in c.geom]
            key = checks.get(pair)
            if key:
                effective.setdefault(key, set()).add(round(float(c.friction[0]), 7))
                if key in ("0", "1"):
                    mj.mj_contactForce(model, d, index, wrench)
                    force = max(force, float(np.hypot(wrench[1], wrench[2])))
            if floor_time is None and floor in pair and tote in pair:
                floor_time = round(float(d.time), 3)
            if deck in pair:
                hits.update(obstacles[g] for g in pair if g in obstacles)

    def sensor(model, data, origin, target, exclude):
        if case == "blind" and exclude == "cart":
            return -1., None
        return ray(model, data, origin, target, exclude)

    with patch.object(run.mj, "mj_step", observe), patch.object(run, "ray", sensor):
        report = run.trial(m, mode="local")
    assert all(len(effective[key]) == 1 for key in ("0", "1", "cargo", "skid"))
    assert effective["0"] == effective["1"]
    return dict(case=case, **rolling_check(report["frames"]),
                first_5cm_step_end_s=first_slip, worst_overlap_pair=worst_pair, passed=report["passed"], last_tick_s=report["total_s"],
                docked_with_bin=report["dock_bin_height_m"] is not None,
                path_m=report["distance_m"], wheel_rim_m=round(float(rim), 4),
                peak_offset_m=report["peak_bin_offset_m"], floor_contact_step_end_s=floor_time,
                chassis_hits=sorted(hits), wheel_floor_mu=min(effective["0"]),
                deck_bin_mu=min(effective["cargo"]), skid_floor_mu=min(effective["skid"]),
                peak_torque_Nm=round(float(peak_torque), 6),
                peak_tire_tangent_N=round(force, 5), max_overlap_mm=round(float(depth * 1000), 4))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--out", type=Path, default=Path("runs/warehouse/cartcheck.json"))
    args = parser.parse_args()
    args.out.parent.mkdir(exist_ok=True, parents=True)
    rows = []
    for name in ("original", "no_torque", "tires_only", "low_traction", "slippery_deck", "blind", "straight"):
        result = check(name, args.cache)
        print(json.dumps(result), flush=True)
        rows.append(result)
    assert rows[0]["passed"] and not rows[1]["passed"]
    args.out.write_text(json.dumps(rows, indent=2, allow_nan=False) + "\n", encoding="utf-8")
