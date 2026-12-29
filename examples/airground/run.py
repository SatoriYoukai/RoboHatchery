"""Compare a cart's local ranging with current or outdated overhead aisle checks."""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from robotfoundry.menagerie import REVISION, MODELS, load_scene
from .ground import drive, occupancy, plant

CF = "mj-bitcraze-crazyflie-2"


def survey_flight(model):
    """One repeatable vertical manoeuvre in the upstream scene, from a level hover."""
    data = mj.MjData(model)
    mj.mj_resetDataKeyframe(model, data, 0)
    data.qpos[2] = .4
    samples = []
    endpoints = []
    for target in (1.5, .4):
        for step in range(round(2 / model.opt.timestep)):
            correction = 16 * (target - data.qpos[2]) - 7 * data.qvel[2]
            data.ctrl[0] = np.clip(.027 * (9.81 + correction), 0, .35)
            mj.mj_step(model, data)
            if (step + 1) % 50 == 0:
                samples.append([round(float(data.time), 3), round(float(data.qpos[2]), 6)])
        if (data.warning.number.any() or not np.isfinite(data.qpos).all()
                or np.linalg.norm(data.qpos[:3] - [0, 0, target]) > .01
                or np.linalg.norm(data.qvel[:3]) > .02):
            raise RuntimeError("Survey hover out of tolerance")
        endpoints.append(data.qpos[:3].copy())
    return endpoints[0], dict(duration_s=round(float(data.time), 4),
                              trace_time_s_height_m=samples,
                              return_z_m=round(float(endpoints[1][2]), 6))


def compare(cache=None, fetch=False):
    model = load_scene(CF, cache=cache, fetch=fetch)
    pose, flight = survey_flight(model)
    report = dict(mujoco=mj.__version__, aircraft=CF, revision=REVISION,
                  aircraft_license=MODELS[CF]["license"], flight=flight, trials=[])
    report["occlusion"] = []
    traces = {}
    for blocked in (1, -1, 0):
        for kind, sensor in [("fixed_low", np.array([0., 0., .4])),
                             ("fixed_high", np.array([0., 0., 1.5])), ("flight", pose)]:
            sensed, ranges = occupancy(*plant(blocked, screens=True), sensor)
            report["occlusion"].append(dict(actual_block=blocked, sensor=kind, ranges_m=ranges,
                                             message=sensed, ambiguous=len(sensed) == 2))
        for mode in ("ground", "fresh", "stale", "fixed", "wide"):
            observed, occupied, ranges, delay = None, [], [], 0
            if mode == "fixed":
                observed = blocked
                occupied, ranges = occupancy(*plant(observed), np.array([0., 0., .4]))
            elif mode in ("fresh", "stale"):
                observed = blocked if mode == "fresh" else (-blocked or 1)
                occupied, ranges = occupancy(*plant(observed), pose)
                delay = flight["duration_s"]
            result = drive(*plant(blocked), occupied, offset=1.1) if mode == "wide" else drive(*plant(blocked), occupied)
            traces[f"{blocked}_{mode}"] = result.pop("trace")
            report["trials"].append(dict(
                actual_block=blocked, mode=mode, surveyed_block=observed,
                ranges_north_south_m=ranges, message=occupied, **result,
                total_dock_s=(None if result["dock_s"] is None else round(result["dock_s"] + delay, 3)),
                total_s=round(result["ground_s"] + delay, 3)))
    return report, traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing verified aircraft files")
    parser.add_argument("--cache", type=Path, help="Menagerie cache root")
    parser.add_argument("--out", type=Path, default=Path("runs/airground"))
    args = parser.parse_args()
    report, traces = compare(args.cache, args.fetch)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, rows in [("report", report), ("traces", traces)]:
        (args.out / f"{name}.json").write_text(
            json.dumps(rows, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for row in report["trials"]:
        print(f"{row['actual_block']:2d} {row['mode']:7s} {row['total_s']:5.2f} s "
              f"{row['distance_m']:6.3f} m  pass={row['passed']}")
    if not all(t["passed"] for t in report["trials"]):
        raise SystemExit("Cart commissioning failed. Inspect report.json.")


if __name__ == "__main__":
    main()

