"""Continue the accepted delivery to a contact-triggered motor shutdown."""
import argparse
import json
from math import acos, degrees
from pathlib import Path
from unittest.mock import patch

import mujoco as mj
import numpy as np

if __package__:
    from . import air, rough, shop, world
else:
    import air, rough, shop, world

LAND = np.array([air.START[0], air.START[1], 0.])


def resume(model, frames):
    """Replay every applied input, retaining solver history through the last step."""
    d = mj.MjData(model)
    for i, f in enumerate(frames):
        if f["t"] != i / 500 or not np.array_equal(f["qpos"], d.qpos) or not np.array_equal(f["qvel"], d.qvel):
            raise ValueError(f"Main run replay mismatch at step {i}")
        model.opt.wind[:] = f["wind"]
        d.ctrl[:] = f["ctrl"]
        mj.mj_step(model, d)
    c = air.Controller(model, wind=False)
    c.drive.rpm[:] = frames[-1]["rpm"]
    c.drive.actual[:] = air.motors.MIX @ d.ctrl[c.drive.ids]
    return d, c


def floor_contact(m, d, plane, body):
    loads = {}
    force = np.zeros(6)
    for i, (a, b) in enumerate(d.contact.geom):
        if body not in (m.geom_bodyid[a], m.geom_bodyid[b]):
            continue
        if plane not in (a, b):
            raise RuntimeError("Unexpected aircraft contact")
        g = b if a == plane else a
        name = m.mesh(m.geom_dataid[g]).name
        mj.mj_contactForce(m, d, i, force)
        loads[name] = loads.get(name, 0.) + float(force[0])
    return loads


def land(m, main):
    if main["mode"] != "main" or main["frames"][-1]["phase"] != "settle":
        raise ValueError("Expected the main delivery")
    d, c = resume(m, main["frames"])
    frames = [main["frames"][-1]]
    start = frames[0]["t"]
    events = [dict(t=start, event="continue")]
    names = [m.body(i).name for i in range(1, m.nbody)]
    wheels = [m.joint(s).qposadr[0] for s in ("left", "right")]
    plane, body = m.geom("floor").id, m.body("cf2").id
    cv = m.jnt_dofadr[m.body("cart").jntadr[0]]
    touch = None

    def descent(t, elapsed):
        return air._leg(t - start, 4.5, air.START, LAND)

    with patch.object(air, "_reference", descent):
        for i in range(len(main["frames"]), len(main["frames"]) + 3100):
            t = i / 500
            mj.mj_kinematics(m, d)
            shop.control(m, d)
            if touch is None:
                c.update(d)
                phase = "descend"
            else:
                c.drive.set_rpm(d, np.zeros(4))
                phase = "shutdown"
            q, v = d.qpos.copy(), d.qvel.copy()
            mj.mj_step(m, d)
            loads = floor_contact(m, d, plane, body)
            speed = float(np.linalg.norm(v[c.v:c.v + 3]))
            tilt = degrees(acos(np.clip(d.xmat[body, 8], -1., 1.)))
            if touch is None and sum(loads.values()) > 0:
                touch = t
                events.append(dict(t=t, event="touch", speed_m_s=speed, tilt_deg=tilt,
                                   xyz=d.xpos[body].tolist(), normal_N=sum(loads.values())))
                events.append(dict(t=round(t + .002, 3), event="cut_command"))
            poses = dict(zip(names, np.concatenate([d.xpos[1:], d.xquat[1:]], 1).round(9).tolist()))
            cr, ar = d.body("cart").xmat, d.body("cf2").xmat
            frames.append(dict(t=t, phase=phase, poses=poses, cf2=poses["cf2"],
                               cart=poses["cart"], bin=poses["bin"], wheels=q[wheels].tolist(),
                               qpos=q.tolist(), qvel=v.tolist(), ctrl=d.ctrl.tolist(),
                               rpm=c.drive.rpm.tolist(), wind=m.opt.wind.tolist(),
                               target=c.target.tolist(), crossing_N={}, cf2_floor_N=loads,
                               cf2_speed_m_s=speed, cf2_tilt_deg=tilt,
                               cf2_omega_rad_s=float(np.linalg.norm(v[c.v+3:c.v+6])),
                               cf2_roll_deg=degrees(np.arctan2(ar[7], ar[8])),
                               cf2_error_m=float(np.linalg.norm(d.xpos[body] - c.target)),
                               cart_roll_deg=degrees(np.arctan2(cr[7], cr[8])),
                               cart_pitch_deg=degrees(np.arctan2(-cr[6], np.hypot(cr[7], cr[8]))),
                               cart_speed_m_s=float(np.linalg.norm(v[cv:cv+2])),
                               cart_az_m_s2=float(d.qacc[cv+2])))
    for threshold in (1., .001):
        first = next((f["t"] for f in frames if max(f["rpm"]) < threshold), None)
        events.append(dict(t=first, event="below_rpm", threshold=threshold))
    tail = frames[-251:]
    summary = dict(end_s=tail[-1]["t"], events=events, final_xyz=tail[-1]["cf2"][:3],
                   max_xy_m=max(float(np.linalg.norm(f["cf2"][:2] - LAND[:2])) for f in tail),
                   min_normal_N=min(sum(f["cf2_floor_N"].values()) for f in tail),
                   max_tilt_deg=max(f["cf2_tilt_deg"] for f in tail),
                   max_speed_m_s=max(f["cf2_speed_m_s"] for f in tail),
                   max_omega_rad_s=max(f["cf2_omega_rad_s"] for f in tail),
                   max_rpm=max(max(f["rpm"]) for f in tail),
                   count=rough.inspection(m, d)["count"])
    summary["passed"] = bool(touch is not None and events[1]["speed_m_s"] < .1 and
                             summary["max_xy_m"] < .01 and summary["min_normal_N"] > .2 and
                             summary["max_tilt_deg"] < 5 and summary["max_speed_m_s"] < .005 and
                             summary["max_omega_rad_s"] < .01 and summary["max_rpm"] < .001 and
                             summary["count"] == 6 and not d.warning.number.any())
    return dict(mode="landing", events=events, frames=frames, summary=summary)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--runs", type=Path, default=Path("runs/mission2"))
    args = parser.parse_args()
    m = world.build(args.cache)
    result = land(m, json.loads((args.runs / "main.json").read_bytes()))
    text = json.dumps(result["summary"], indent=2, allow_nan=False)
    print(text)
    (args.runs / "landing_results.json").write_text(text + "\n", encoding="utf-8")
    with (args.runs / "landing.json").open("w") as f:
        json.dump(result, f, separators=(",", ":"), allow_nan=False)


if __name__ == "__main__":
    main()

