"""Local sensitivity check for the stress run. No images or network access."""

import argparse
import json
from math import acos, degrees, hypot
from pathlib import Path
from unittest.mock import patch

import mujoco as mj
import numpy as np

from . import rough, run, shop, world

START_MS, END_MS = 19420, 21400
ORIGINAL = run.drive_to


def keep_speed(dx, dy, yaw, limit, reverse=False):
    """Keep steering and remove only the speed cut in the fast crossing."""
    speed, turn = ORIGINAL(dx, dy, yaw, limit, reverse)
    if limit == 1.8 and speed == 0.0:
        speed = min(limit, 2.5 * hypot(dx, dy))
    return speed, turn


def restore(model, data, f):
    data.time = f["t"]
    data.qpos[:] = f["qpos"]
    data.qvel[:] = f["qvel"]
    data.ctrl[:] = f["ctrl"]
    model.opt.wind[:] = f["wind"]


def samples(model, frames, dt_ms, keep):
    """Yield pre-integration geometry. The recorded case never integrates."""
    d = mj.MjData(model)
    clip = frames[START_MS // 2:END_MS // 2 + 1]
    if clip[0]["t"] != START_MS / 1000 or clip[-1]["t"] != END_MS / 1000:
        raise ValueError("Expected the full 2 ms log")
    if dt_ms is None:
        for f in clip:
            restore(model, d, f)
            mj.mj_forward(model, d)
            yield f["t"], d
        return
    # Restart with no solver warm start. Only the aircraft motor commands
    # and wind are held from the log. The cart and trolley use feedback.
    model.opt.timestep = dt_ms / 1000
    restore(model, d, clip[0])
    route = run.Route("stress")
    route.phase = clip[0]["phase"]
    if route.phase != "cross" or route.cross_speed != 1.8:
        raise ValueError("Expected the 1.8 m/s crossing")
    motors = [model.actuator(f"cf2_motor_{i}").id for i in range(4)]
    with patch.object(run, "drive_to", keep_speed if keep else ORIGINAL):
        for i in range(round((END_MS - START_MS) / dt_ms) + 1):
            t = (START_MS + i * dt_ms) / 1000
            f = clip[int(i * dt_ms / 2)]
            mj.mj_kinematics(model, d)
            if i % round(10 / dt_ms) == 0:
                mj.mj_forward(model, d)
                route.update(model, d, t)
            shop.control(model, d)
            d.ctrl[motors] = np.asarray(f["ctrl"])[motors]
            model.opt.wind[:] = f["wind"]
            mj.mj_step(model, d)
            # Derived poses, contacts and controls are for t. Never read
            # post-step qpos, qvel or time in the statistics below.
            yield t, d


def measure(model, frames, dt_ms=None, keep=False):
    names = [model.geom(i).name for i in range(model.ngeom)]
    bodies = [model.body(i).name for i in model.geom_bodyid]
    tote = model.body("bin").id
    cart = model.body("cart").id
    pieces = [model.body(b).id for b in rough.BEARINGS]
    peak, first = {}, {}
    floor, outside = {}, {}
    sizes = [model.geom(b + "_case").size[:2] * 1000 for b in rough.BEARINGS]

    def record(key, value):
        if key not in peak or value > peak[key][0]:
            peak[key] = (float(value), t)

    for t, d in samples(model, frames, dt_ms, keep):
        for label, ident in (("cart", cart), ("bin", tote)):
            angle = degrees(acos(np.clip(d.xmat[ident, 8], -1, 1)))
            record(label + "_tilt_deg", angle)
            if angle > 90:
                first.setdefault(label + "_past_90_s", t)
        speed = d.actuator("left_speed").ctrl[0] + d.actuator("right_speed").ctrl[0]
        if abs(speed) < 1e-6 and -.95 <= d.xpos[cart, 0] < .8:
            first.setdefault("zero_forward_command_s", t)
        axes = d.xmat[tote].reshape(3, 3)
        center = (d.xpos[pieces] - d.xpos[tote]) @ axes * 1000
        for k, (x, y, z) in enumerate(center):
            name = rough.BEARINGS[k]
            if (abs(x) > 65 or abs(y) > 50) and name not in outside:
                dot = abs(d.xmat[pieces[k]].reshape(3, 3)[:, 2] @ axes[:, 2])
                r, h = sizes[k]
                lower = z - h * dot - r * np.sqrt(max(0., 1 - dot**2))
                outside[name] = dict(t_s=t, bottom_above_lip_mm=round(float(lower - 35), 4))
        for (a, b), dist in zip(d.contact.geom, d.contact.dist):
            A, B = bodies[a], bodies[b]
            depth = max(0., -dist * 1000)
            if A.startswith("bearing_") and B.startswith("bearing_"):
                record("part_part_mm", depth)
                continue
            if B.startswith("bearing_"):
                A, B, a, b = B, A, b, a
            if A.startswith("bearing_"):
                if names[b] == "floor":
                    floor.setdefault(A, t)
                    record("part_floor_mm", depth)
                if B == "bin":
                    record("part_base_mm" if names[b] == "tote_base" else "part_wall_mm", depth)
            elif (A.startswith("cart") or B.startswith("cart")) and "floor" in (names[a], names[b]):
                record("cart_floor_mm", depth)
            elif "bin" in (A, B) and "floor" in (names[a], names[b]):
                record("bin_floor_mm", depth)
            elif (A.startswith("cart_") and names[b].startswith("crossing_") or
                  B.startswith("cart_") and names[a].startswith("crossing_")):
                first.setdefault("wheel_plate_s", t)
                record("wheel_plate_mm", depth)

    return dict(source="branch" if dt_ms else "recorded", dt_ms=dt_ms or 2,
                keep_speed=keep, first=first, first_part_floor_s=floor,
                first_center_outside=outside,
                peaks={k: dict(value=round(v, 5), t_s=t) for k, (v, t) in peak.items()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--runs", type=Path, default=Path("runs/mission2"))
    args = parser.parse_args()
    log = json.loads((args.runs / "stress.json").read_bytes())
    if log["mode"] != "stress":
        raise ValueError("Expected stress mode")
    rows = []
    for dt, keep in [(None, False)] + [(d, k) for k in (False, True) for d in (2, 1, .5)]:
        rows.append(measure(world.build(args.cache, False), log["frames"], dt, keep))
    print(json.dumps(dict(mujoco=mj.__version__, interval_ms=[START_MS, END_MS], cases=rows),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
