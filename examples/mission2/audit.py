"""Independent replay with controls and wind only, without mission controllers."""
import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

if __package__:
    from . import world
else:
    import world


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cast(m, d, origin, target, source, logged=None):
    direction = np.subtract(target, origin)
    length = float(np.linalg.norm(direction))
    if logged is not None:
        require(np.allclose(logged["origin"], origin, atol=1e-8, rtol=0), "beam origin")
        require(np.allclose(logged["target"], target, atol=1e-8, rtol=0), "beam target")
    hit = np.zeros(1, np.int32)

    def ray(groups):
        r = mj.mj_ray(m, d, origin, direction / length, groups, True, m.body(source).id, hit)
        return r, m.geom(hit[0]).name if hit[0] >= 0 else None

    measured, name = ray(np.array([1, 0, 0, 0, 0, 0], np.uint8))
    if logged is not None:
        require(abs(measured - logged["range_m"]) < 1e-8 and name == logged["hit"], "range mismatch")
    visible, front = ray(None)
    result = dict(hit=name, range_m=measured, visible_hit=front, visible_range_m=visible)
    if source == "cf2":
        result["blocked"] = bool(length - measured > .08)
        if logged is None:
            return result
        cam = d.camera("survey").xmat.reshape(3, 3).T @ direction
        ratio = np.tan(np.deg2rad(m.camera("survey").fovy[0] / 2))
        result.update(target_in_16_9_frustum=bool(
            cam[2] < 0 and abs(cam[1]) < -cam[2] * ratio and abs(cam[0]) < -cam[2] * ratio * 16 / 9))
    return result


def inspect_load(m, d):
    tote = d.body("bin")
    axes = tote.xmat.reshape(3, 3).T
    parts = []
    for i in range(6):
        name = f"bearing_{i}"
        b, g = d.body(name), m.geom(name + "_case")
        require(m.jnt_type[m.body(name).jntadr[0]] == mj.mjtJoint.mjJNT_FREE, name)
        pos = axes @ (b.xpos - tote.xpos)
        basis = axes @ b.xmat.reshape(3, 3)
        disc = np.linalg.norm(basis[:, :2], axis=1) * g.size[0]
        reach = disc + np.abs(basis[:, 2]) * g.size[1]
        clearance = np.array([.065, .05]) - np.abs(pos[:2]) - reach[:2]
        bottom, top = pos[2] - reach[2], pos[2] + reach[2]
        inside = bool(min(clearance) >= -.002 and 0 <= bottom <= .004 and top <= .037)
        parts.append(dict(name=name, inside=inside, bottom_mm=1000*bottom, top_mm=1000*top,
                          min_wall_mm=1000*min(clearance)))
    return parts

def x_bounds(m, d, indices):
    """Exact interval occupied along world x by the contact primitives."""
    low, high = np.inf, -np.inf
    for i in indices:
        axis = d.geom_xmat[i, :3]
        size = m.geom_size[i]
        if m.geom_type[i] == mj.mjtGeom.mjGEOM_CYLINDER:
            extent = size[0] * np.linalg.norm(axis[:2]) + size[1] * abs(axis[2])
        elif m.geom_type[i] == mj.mjtGeom.mjGEOM_BOX:
            extent = size @ np.abs(axis)
        else:
            require(m.geom_type[i] == mj.mjtGeom.mjGEOM_SPHERE, "unsupported shape")
            extent = size[0]
        x = d.geom_xpos[i, 0]
        low, high = min(low, x - extent), max(high, x + extent)
    return low, high


def replay(log, m):
    frames = log["frames"]
    require(m.opt.timestep == .002 and m.nu == 10 and m.nmocap == 0, "model configuration")
    d = mj.MjData(m)
    events = {e["event"]: e for e in log["events"]}
    stamp = {k: e["t"] for k, e in events.items()}
    readings = {b["t"]: b for b in log["beams"]}
    scans = {stamp[k]: k for k in ("first_scan", "recheck") if k in stamp}
    motors = [m.actuator(f"cf2_motor_{j}").id for j in range(4)]
    v = m.jnt_dofadr[m.body("cf2").jntadr[0]]
    cv = m.jnt_dofadr[m.body("cart").jntadr[0]]
    names = [m.body(i).name for i in range(1, m.nbody)]
    body = [m.body(b).name for b in m.geom_bodyid]
    geom = [m.geom(i).name for i in range(m.ngeom)]
    cart = {i for i, n in enumerate(body) if n.startswith("cart") and m.geom_contype[i]}
    other = {i for i, n in enumerate(body) if n.startswith("intruder") and m.geom_contype[i]}
    gap, when = np.inf, None
    peak_q = peak_v = peak_pose = peak_air = peak_az = motor_error = 0.
    first_alert, first_contact = None, None
    checked, floor, plates = {}, {}, {}
    front_samples = 0
    for i, row in enumerate(frames):
        t = row["t"]
        require(t == i / 500, f"timestamp at step {i}")
        peak_q = max(peak_q, np.max(np.abs(d.qpos - row["qpos"])))
        peak_v = max(peak_v, np.max(np.abs(d.qvel - row["qvel"])))
        require(peak_q < 1e-8 and peak_v < 1e-7, f"state drift at {t}")
        m.opt.wind[:] = row["wind"]
        d.ctrl[:] = row["ctrl"]
        rpm = np.array(row["rpm"])
        motor_error = max(motor_error, np.max(np.abs(d.ctrl[motors] - 3.16e-10 * rpm**2)))
        mj.mj_step(m, d)
        # Derived fields describe the beginning of this step.
        actual = np.hstack((d.xpos[1:], d.xquat[1:]))
        expected = np.array([row["poses"][n] for n in names])
        peak_pose = max(peak_pose, np.max(np.abs(actual - expected)))
        require(peak_pose < 1e-8, f"pose drift at {t}")
        peak_air = max(peak_air, np.linalg.norm(d.qfrc_fluid[v:v + 3]))
        if t in scans:
            label = scans[t]
            checked[label] = [cast(m, d, d.camera("survey").xpos, [0., y, 0.], "cf2", b)
                              for y, b in zip((.7, -.7), events[label]["beams"])]
            occupied = [s for s, b in zip((1, -1), checked[label]) if b["blocked"]]
            require(len(checked[label]) == 2 and occupied == events[label]["blocked"], label)
            if label == "recheck":
                # Same current scene and ray mask, virtual sensor at the first measured origin.
                first = np.asarray(events["first_scan"]["beams"][0]["origin"])
                checked["recheck_from_first_origin"] = [
                    cast(m, d, first, [0., y, 0.], "cf2") for y in (.7, -.7)]
        if t in readings:
            car = d.body("cart")
            heading = np.array([car.xmat[0], car.xmat[3], 0.])
            heading /= np.linalg.norm(heading)
            origin = np.r_[car.xpos[:2], .10] + .161 * heading
            result = cast(m, d, origin, origin + heading, "cart", readings[t])
            if first_alert is None and 0 < result["range_m"] < .40:
                first_alert = t
                checked["alert"] = result
            front_samples += 1
        if 4.2 <= t <= stamp.get("transfer", frames[-1]["t"]):
            distance = x_bounds(m, d, other)[0] - x_bounds(m, d, cart)[1]
            if distance < gap:
                gap, when = distance, t
        for a, b in d.contact.geom:
            if a in other and b in cart or b in other and a in cart:
                if first_contact is None:
                    first_contact = t
            for g, h in ((a, b), (b, a)):
                if geom[g] == "floor" and body[h].startswith(("bin", "bearing_")):
                    floor.setdefault(body[h], t)
                if h in cart and geom[g].startswith("crossing_"):
                    plates.setdefault(geom[g].split("_")[1], t)
                require(body[h] != "cf2", f"air contact at {t}")
        if row["phase"] == "cross":
            peak_az = max(peak_az, abs(d.qacc[cv + 2]))
    require(first_alert == stamp.get("alert"), "alert not at first short reading")
    require(front_samples == len(log["beams"]), "missing forward readings")
    require(motor_error < 1e-10 and not d.warning.number.any(), "invalid propulsion or state")
    parts = inspect_load(m, d)
    t = stamp
    require(t["first_scan"] == t["choose_north"] < t["alert"] == t["request"], "request timing")
    if log["mode"] != "blind":
        require(t["alert"] == t["brake"] < t["stopped"] < t["recheck"] == t["packet"], "braking")
        require(frames[round(500 * t["stopped"])]["cart_speed_m_s"] < .005, "stop threshold")
        require(all(f["ctrl"][-2:] == [0., 0.] for f in
                    frames[round(500 * t["brake"]):round(500 * t["packet"])]), "brake command")
        if log["mode"] == "lost":
            require(events["packet"]["blocked"] is None and "hold" in t, "missing packet")
        else:
            require(events["packet"]["blocked"] == [1] and t["packet"] == t["choose_south"]
                    < t["transfer"] < t["cross"], "route choice")
    last = frames[-251:]
    cart_xy = np.array([f["cart"][:2] for f in last])
    tote = np.array([f["bin"][:3] for f in last])
    accepted = (last[-1]["phase"] == "settle" and not floor and not log["hits"]
                and np.linalg.norm(cart_xy - [1.45, 0.], axis=1).max() <= .04
                and np.linalg.norm(tote[:, :2] - [1.45, 0.], axis=1).max() <= .06
                and max(f["cart_speed_m_s"] for f in last) < .005 and min(tote[:, 2]) > .12
                and all(p["inside"] for p in parts) and first_contact is None)
    return dict(mode=log["mode"], frames=len(frames), end_s=frames[-1]["t"], events=stamp,
                max_qpos_error=peak_q, max_qvel_error=peak_v, max_pose_error=peak_pose,
                max_motor_error_N=motor_error, peak_drone_fluid_N=peak_air,
                max_wind_m_s=max(row["wind"][1] for row in frames), scans=checked,
                front_checks=front_samples, min_north_x_gap_m=gap, min_gap_s=when,
                cart_trolley_contact_s=first_contact, floor_s=floor, plate_s=plates,
                peak_crossing_cart_abs_az_m_s2=peak_az,
                peak_speed_m_s=max(row["cart_speed_m_s"] for row in frames),
                final_cart_error_m=np.linalg.norm(d.body("cart").xpos[:2] - [1.45, 0]),
                final_speed_m_s=frames[-1]["cart_speed_m_s"], parts=parts,
                inside=sum(p["inside"] for p in parts), station_accepted=bool(accepted))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    log = json.loads(args.record.read_text(encoding="utf8"))
    m = world.build(cache=args.cache, flat=log["mode"].startswith("flat"))
    text = json.dumps(replay(log, m), indent=2, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()

