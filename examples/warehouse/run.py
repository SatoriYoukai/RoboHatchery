"""Evaluate sensor timing in a shared 3D warehouse. All motion comes from MuJoCo."""

import argparse
import json
from math import atan2, cos, sin, hypot
from pathlib import Path

import mujoco as mj
import numpy as np

from examples.airground.ground import HOME, DOCK, route, LANE, TRACK, RADIUS
from . import pilot, world

STEP = .002
TICK = .01


def ray(model, data, origin, target, exclude):
    """Use scene geometry, excluding the sensor platform itself."""
    direction = np.subtract(target, origin, dtype=float)
    direction /= np.linalg.norm(direction)
    obj = np.zeros(1, dtype=np.int32)
    distance = mj.mj_ray(model, data, np.array(origin, dtype=float), direction, np.array([1, 0, 0, 0, 0, 0], np.uint8),
                         True, model.body(exclude).id, obj)
    hit = model.geom(int(obj[0])).name if obj[0] >= 0 else None
    return distance, hit


def observe(model, data, origin):
    blocked, readings = [], []
    for side in (1, -1):
        target = (0, LANE * side, 0)
        distance, hit = ray(model, data, origin, target, "cf2")
        if distance < 0:
            raise RuntimeError("Missing floor return")
        if distance < np.linalg.norm(target - origin) - .08:
            blocked.append(side)
        readings.append({"side": side, "range_m": round(distance, 5), "hit": hit})
    return blocked, readings


def _frame(data, t):
    frame = {"t": t}
    for name in ("cf2", "cart", "bin"):
        body = data.body(name)
        frame[name] = np.r_[body.xpos, body.xquat].round(8).tolist()
    frame["wheels"] = [round(float(data.joint(n).qpos[0]), 8) for n in ("left", "right")]
    return frame


def trial(model, mode="fresh"):
    data = mj.MjData(model)
    mj.mj_forward(model, data)
    events, frames = [], []
    waypoints = None
    side = 1
    detour = visited = False
    rest = contacts = 0
    distance = slip = 0.
    previous = np.asarray(HOME)
    hazards = {i for i in range(model.ngeom)
               if model.geom(i).name.startswith(("rack_", "pallet_"))}
    fixed, fixed_ranges = observe(model, data, np.array([0., 0., 1.5]))
    low, low_ranges = observe(model, data, np.array([0., 0., .7]))
    departed = 0 if mode != "fresh" else pilot.SAMPLE_S
    readings, message = [], []
    check = {}
    for tick in range(5500):
        t = round(tick * TICK, 2)
        mj.mj_forward(model, data)
        cart = data.body("cart")
        xy = cart.xpos[:2]
        x, y = xy
        yaw = atan2(cart.xmat[3], cart.xmat[0])
        cargo = data.body("bin").xpos
        slip = max(slip, hypot(*(cargo[:2] - xy)))
        distance += hypot(*(xy - previous))
        previous = xy.copy()
        if tick % 2 == 0:
            frames.append(_frame(data, t))
        if t == pilot.SAMPLE_S:
            message, readings = observe(model, data, data.camera("survey").xpos)
            check["survey_error_m"] = round(float(np.linalg.norm(data.body("cf2").xpos - pilot.TARGET)), 6)
            events.append(dict(t=t, event="sample", blocked=message))
        if t == pilot.END_S:
            check["return_error_m"] = round(float(np.linalg.norm(data.body("cf2").xpos - pilot.START)), 6)
        if t == departed:
            info = {"fresh": message, "fixed": fixed, "local": []}[mode]
            side = -1 if info == [1] else 1
            waypoints = route(side)
            events.append(dict(t=t, event="depart", lane=side))
        if waypoints and hypot(*(waypoints[0] - xy)) < .035:
            reached = waypoints.pop(0)
            if reached == DOCK:
                events.append(dict(t=t, event="dock"))
                dock_error = round(hypot(*(cargo[:2] - DOCK)), 5)
                dock_height = round(float(cargo[2]), 5)
                dock_speed = round(float(np.linalg.norm(cart.cvel[3:])), 5)
                visited = dock_error < .065 and dock_height > .11
        speed = turn = 0.
        if waypoints:
            dx, dy = waypoints[0] - xy
            error = atan2(sin(atan2(dy, dx) - yaw), cos(atan2(dy, dx) - yaw))
            turn = max(-2., min(2., 4 * error))
            if abs(error) < .15:
                speed = min(.48, 2.5 * hypot(dx, dy))
                origin = [x + .161 * cos(yaw), y + .161 * sin(yaw), .1]
                target = np.add(origin, [cos(yaw), sin(yaw), 0])
                reading, hit = ray(model, data, origin, target, "cart")
                if 0 < reading < .45 and not detour and not visited:
                    events.append(dict(t=t, event="detour", distance_m=round(reading, 5), hit=hit))
                    detour = True
                    waypoints = [(HOME[0], side * LANE), HOME] + route(-side, LANE)
                    speed = turn = 0.
        elif waypoints == []:
            rest += 1
            if rest >= 50:
                events.append(dict(t=t, event="stop"))
                break
        data.actuator("left_speed").ctrl[0] = (speed - turn * TRACK / 2) / RADIUS
        data.actuator("right_speed").ctrl[0] = (speed + turn * TRACK / 2) / RADIUS
        for _ in range(round(TICK / STEP)):
            pilot.control(model, data)
            mj.mj_step(model, data)
            contacts += sum(bool(hazards.intersection(c.geom)) for c in data.contact)
    if data.warning.number.any() or not np.isfinite(data.qpos).all():
        raise RuntimeError("Physics failure")
    if frames[-1]["t"] != t:
        frames.append(_frame(data, t))
    error = hypot(*(xy - HOME))
    speed = float(np.linalg.norm(cart.cvel[3:]))
    passed = bool(visited and rest >= 50 and error < .05 and speed < .02 and contacts == 0
                  and slip < .05 and cargo[2] > .11 and max(check.values()) < .01)
    return dict(mode=mode, sample_s=pilot.SAMPLE_S, flight_s=pilot.END_S, total_s=t,
                events=events, passed=passed, drone=readings, low=low_ranges, high=fixed_ranges,
                low_message=low, high_message=fixed, message=message, flight=check,
                distance_m=round(distance, 4), home_error_m=round(error, 4),
                final_speed_m_s=round(speed, 5), contacts=contacts, peak_bin_offset_m=round(slip, 5),
                dock_speed_m_s=dock_speed if visited else None,
                dock_bin_height_m=dock_height if visited else None,
                dock_bin_error_m=dock_error if visited else None, frames=frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Retrieve missing verified aircraft files")
    parser.add_argument("--out", type=Path, default=Path("runs/warehouse"))
    parser.add_argument("--film-only", action="store_true", help="Run just the two filmed trials")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    summary = dict(mujoco=mj.__version__, aircraft=world.CF, revision=world.REVISION, trials=[])
    for block in ([1] if args.film_only else [1, -1, 0]):
        model = world.build(block, cache=args.cache, fetch=args.fetch)
        for mode in (["fresh", "local"] if args.film_only else ["fresh", "local", "fixed"]):
            result = trial(model, mode)
            result["blocked"] = block
            name = mode + {1: "", -1: "-south", 0: "-clear"}[block]
            (args.out / f"{name}.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
            result.pop("frames")
            summary["trials"].append(result)
            print(f"{name:14s}  {result['total_s']:5.2f} s  pass={result['passed']}", flush=True)
    output = "film.json" if args.film_only else "results.json"
    (args.out / output).write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not all(t["passed"] for t in summary["trials"]):
        raise SystemExit("Check the trial diagnostics before rendering.")


if __name__ == "__main__":
    main()
