"""Compute acceptance, controlled comparisons and diagnostics from dense logs."""

import argparse
import hashlib
import json
from math import degrees, hypot, acos
from pathlib import Path

import mujoco as mj
import numpy as np

if __package__:
    from .run import DOCK, MODES, Route
else:
    from run import DOCK, MODES, Route


def relative(parent, child):
    """Displacement in the parent body's own coordinate system, millimetres."""
    rot = np.empty(9)
    mj.mju_quat2Mat(rot, np.asarray(parent[3:]))
    return 1000 * (rot.reshape(3, 3).T @ np.subtract(child[:3], parent[:3]))


def tilt(pose):
    """Inclination from vertical, independent of the choice of yaw."""
    q = np.asarray(pose[3:])
    return degrees(acos(max(-1., min(1., 1 - 2 * (q[1]**2 + q[2]**2) / (q @ q)))))


def peak(frames, quantity):
    value, t = max(((quantity(frame), frame["t"]) for frame in frames),
                   key=lambda item: abs(item[0]))
    return dict(t=t, value=round(float(value), 6))


def report(log):
    frames = log["frames"]
    mode = log["mode"]
    end = frames[-1]
    scan = {e["event"]: e for e in log["events"]}
    rest = frames[-251:]  # endpoints 0.500 s apart
    goal = max(hypot(*(DOCK - np.array(f["cart"][:2]))) for f in rest)
    offset = max(hypot(*(DOCK - np.array(f["bin"][:2]))) for f in rest)
    speed = max(f["cart_speed_m_s"] for f in rest)
    height = min(f["bin"][2] for f in rest)
    checks = dict(at_station=end["phase"] == "settle" and goal <= .04 and offset <= .06,
                  stopped=speed < .005, supported=height > .12,
                  contained=log["inspection"]["count"] == 6,
                  no_recorded_incident=not log["hits"])
    summary = dict(end_s=end["t"], phase=end["phase"], accepted=all(checks.values()),
                   checks=checks, final_count=log["inspection"]["count"],
                   max_cart_offset_m=round(goal, 6), max_tote_offset_m=round(offset, 6),
                   max_cart_speed_last_half_s_m_s=round(speed, 6),
                   min_tote_height_m=round(height, 6), first_contacts=log["hits"],
                   event_s={name: event["t"] for name, event in scan.items()})
    rec = [f for f in frames if "request" in scan and
           scan["request"]["t"] <= f["t"] <= scan.get("recheck", {}).get("t", -1)]
    if rec:
        summary["rescan"] = dict(
            wind_m_s=peak(rec, lambda f: f["wind"][1]),
            roll_deg=peak(rec, lambda f: f["cf2_roll_deg"]),
            pos_error_m=peak(rec, lambda f: f["cf2_error_m"]),
            cross_track_y_m=peak(rec, lambda f: f["cf2"][1] - f["target"][1]),
            max_rpm=peak(rec, lambda f: max(f["rpm"])),
            error_at_scan_m=round(rec[-1]["cf2_error_m"], 7))
    zone = [f for f in frames if f["phase"] == "cross" and -.65 <= f["cart"][0] <= .65]
    if zone:
        anchor = zone[0]
        base = relative(anchor["cart"], anchor["bin"])

        def wander(f):
            return np.linalg.norm(relative(f["cart"], f["bin"])[:2] - base[:2])

        def lift(f):
            return relative(f["cart"], f["bin"])[2] - base[2]

        def turning(f):
            # Last two actuators are the two drive wheels.
            return abs(sum(f["ctrl"][-2:])) < 1e-6

        start = next((f["t"] for f in zone if f["crossing_N"]), None)
        peak_n = peak(zone, lambda f: sum(f["crossing_N"].values()))
        summary["zone"] = dict(
            setpoint_m_s=Route(mode).cross_speed, first_s=anchor["t"], last_s=zone[-1]["t"],
            max_speed_m_s=peak(zone, lambda f: f["cart_speed_m_s"]),
            roll_deg=peak(zone, lambda f: f["cart_roll_deg"]),
            cart_tilt_deg=peak(zone, lambda f: tilt(f["cart"])),
            tote_tilt_deg=peak(zone, lambda f: tilt(f["bin"])),
            pitch_deg=peak(zone, lambda f: f["cart_pitch_deg"]),
            az_m_s2=peak(zone, lambda f: f["cart_az_m_s2"]),
            tote_xy_motion_mm=peak(zone, wander),
            tote_z_motion_mm=peak(zone, lift),
            first_plate_contact_s=start, total_plate_normal_N=peak_n if start else None,
            first_turn_only_s=next((f["t"] for f in zone if turning(f)), None))
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=Path, default=Path("runs/mission2"))
    args = parser.parse_args()
    rows = {}
    prefix = {}
    for mode in MODES:
        path = args.runs / (mode + ".json")
        with path.open() as file:
            log = json.load(file)
        if log["mode"] != mode:
            raise ValueError(path)
        rows[mode] = row = report(log)
        if mode == "main":
            observations = [e for e in log["events"] if e["event"] in ("first_scan", "alert", "recheck")]
        if mode not in ("blind", "lost", "no_wind"):
            # Include state at 19.11 s, exclude command at 19.11 s.
            data = np.asarray([f["qpos"] + f["qvel"] for f in log["frames"] if f["t"] <= 19.11],
                              dtype="<f8")
            prefix[mode] = hashlib.sha256(data.tobytes()).hexdigest()
        print(mode, row["accepted"], row["final_count"], flush=True)
        del log
    result = dict(mujoco=mj.__version__, numpy=np.__version__, observations=observations,
                  state_sha256_through_19_11_s=prefix, trials=rows)
    out = args.runs / "results.json"
    out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

