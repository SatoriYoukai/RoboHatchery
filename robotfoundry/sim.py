"""Assembly and commissioning. After initialization, only actuator controls change."""
import mujoco as mj
import numpy as np

from .scene import DROP, HOME, RADIUS, layout_for, make_xml

STAGES = ("approach", "descend", "grasp", "lift", "transfer", "insert", "release", "retreat")
FRAMES = (30, 30, 14, 30, 48, 26, 12, 24)
HOLD = 6
DT = .02
FAULTS = ("open_grip", "no_power", "skip_controller", "wrong_slot", "reverse_drive", "no_friction")


def _smooth(t):
    return t*t*(3 - 2*t)


def _teacher(obs, phase):
    """Used for demonstration only. Learned rollouts do not call this function."""
    sx, sy, dx, dy, zs, zd, t = obs
    safe, opened, closed = HOME[2], HOME[3], .018
    knots = np.array([
        HOME, (sx, sy, safe, opened), (sx, sy, zs, opened), (sx, sy, zs, closed),
        (sx, sy, safe, closed), (dx, dy, safe, closed), (dx, dy, zd, closed),
        (dx, dy, zd, opened), (dx, dy, safe, opened),
    ])
    return knots[phase] + _smooth(t) * (knots[phase+1] - knots[phase])


def _course(pose, phase, policy):
    ts = np.minimum(1, np.arange(1, FRAMES[phase]+HOLD+1) / FRAMES[phase])
    obs = np.column_stack((np.tile(pose, (len(ts), 1)), ts))
    if policy is None:
        actions = [_teacher(o, phase) for o in obs]
    elif hasattr(policy, "predict_batch"):
        actions = policy.predict_batch(obs, np.full(len(obs), phase))
    else:
        actions = [policy.predict(o, phase) for o in obs]
    actions = np.array(actions, dtype=float)
    if actions.shape != (len(obs), 4) or not np.all(np.isfinite(actions)):
        raise ValueError("Each action must be a finite [x, y, z, half_gap] vector")
    return zip(obs, actions)


def _wheel_torque(goal, distance, velocity):
    """Scripted on-board cruise controller. Its only effect is axle torque."""
    desired = np.clip(4 * (goal - distance), -.18, .18)
    return float(np.clip(.10 * (desired - velocity), -.014, .014))


def run(seed: int, level: int, *, pick=None, place=None, stop_after_pick=False,
        capture=None, label="teacher", fault=None, task_factory=None, xml_factory=None):
    """Simulate one layout. Return an outcome and arrays safe to store without pickle.

    The script supplies the clock, fixture geometry and high-clearance home move
    between parts. Set either policy to None to use its teacher.
    """
    if fault is not None and fault not in FAULTS:
        raise ValueError(f"Unknown fault: {fault}")
    if fault == "skip_controller" and level != 2:
        raise ValueError("skip_controller requires level 2")
    layout = (task_factory or layout_for)(seed, level)
    parts = layout["parts"]
    target = float(layout["target"])
    model = mj.MjModel.from_xml_string((xml_factory or make_xml)(layout))
    substeps = round(DT / model.opt.timestep)
    if not np.isclose(substeps * model.opt.timestep, DT):
        raise ValueError("The model timestep must divide 20 ms")
    data = mj.MjData(model)
    parts_ids = {k: model.body(k).id for k in parts}
    packs = {k: model.geom(f"pack_{k}").id for k in parts}
    left, right = (model.geom(f"finger_{k}").id for k in ("left", "right"))
    deck = model.geom("deck").id
    if fault == "no_friction":
        for fid in (left, right):
            model.geom_priority[fid] = 2
            model.geom_friction[fid, :] = 0
    rover = model.body("rover").id
    wrist = model.body("wrist").id
    free = model.body_jntadr[rover]
    vx = model.jnt_dofadr[free]
    wheels = [model.jnt_qposadr[model.joint(f"axle{i}").id] for i in range(4)]
    for j, q in zip(("x", "y", "z", "left", "right"), (*HOME, HOME[3])):
        data.joint(j).qpos[0] = q
    mj.mj_forward(model, data)
    start = data.xpos[rover].copy()
    expected = {k: np.array([p[2], p[3], p[5] - DROP]) - start for k, p in parts.items()}
    report = dict(seed=seed, level=level, target=target, success=False, failure="",
                  lifted=[], seated=[], powered=False, power_time=None, hold_contacts={})
    history = {k: [] for k in ("obs", "action", "phases", "sample_frame", "part_index",
                                "qpos", "qvel", "ctrl", "time", "powered", "seat_count", "stage")}
    distance = max_overlap = 0.
    seated = set()
    powered = False
    touches = set()
    part = next(iter(parts))

    def contacts(a, b):
        return (a, b) in touches or (b, a) in touches

    def held(name):
        return contacts(left, packs[name]) and contacts(right, packs[name])

    def released(name):
        return not contacts(left, packs[name]) and not contacts(right, packs[name])

    def aligned(name, max_z):
        bid = parts_ids[name]
        rot = data.xmat[rover].reshape(3, 3)
        relative = rot.T @ (data.xpos[bid] - data.xpos[rover])
        ex, ey, ez = np.abs(relative - expected[name])
        alignment = np.trace(rot.T @ data.xmat[bid].reshape(3, 3))
        return ex < .007 and ey < .007 and ez < max_z and alignment > 2.98

    def fitted(name):
        return released(name) and contacts(deck, packs[name]) and aligned(name, .005)

    def tick(stage, action, torque=0.):
        nonlocal distance, max_overlap, seated, touches
        data.ctrl[:4] = action
        data.ctrl[4] = action[3]
        data.ctrl[5:] = torque
        mj.mj_step(model, data, nstep=substeps)
        mj.mj_forward(model, data)
        distance = float(data.xpos[rover, 0] - start[0])
        touches = set(map(tuple, data.contact.geom))
        if data.ncon:
            max_overlap = max(max_overlap, float(-np.min(data.contact.dist)))
        seated = {k for k in parts if fitted(k)}
        for name in ("qpos", "qvel", "ctrl"):
            history[name].append(getattr(data, name).copy())
        history["time"].append(float(data.time))
        history["stage"].append(stage)
        history["seat_count"].append(len(seated))
        history["powered"].append(powered)
        if capture and len(history["time"]) % 2 == 0:
            capture(model, data, dict(
                stage=stage, time=float(data.time), distance=distance, target=target, part=part,
                powered=powered, seated=len(seated), required=len(parts), policy=label,
            ))

    def finish(failure=""):
        wheel_travel = float(np.mean(data.qpos[wheels]) * RADIUS)
        if np.any(data.warning.number) or not np.isfinite(data.qpos).all():
            failure = "physics_warning"
        if not failure and max_overlap > .003:
            failure = "deep_contact"
        report.update(success=not failure, failure=failure, seated=sorted(seated),
                      distance=distance, goal_error=abs(distance - target),
                      wheel_travel=wheel_travel, final_speed=float(data.qvel[vx]),
                      max_overlap=max_overlap, duration=float(data.time))
        arrays = {k: np.asarray(v) for k, v in history.items()}
        arrays.update(seed=seed, level=level, target=target, policy=label,
                      fault=fault or "", part_names=np.asarray(list(parts)))
        return report, arrays

    for i, (part, pose) in enumerate(parts.items()):
        if fault == "skip_controller" and part == "controller":
            continue
        opened = False
        observed = list(pose)
        if fault == "wrong_slot":
            observed[2] += .033
        for phase, stage in enumerate(STAGES):
            policy = pick if phase < 4 else place
            if phase == 3:
                hold_count = 0
            for obs, action in _course(observed, phase, policy):
                if fault == "open_grip":
                    action[3] = HOME[3]
                history["obs"].append(obs)
                history["action"].append(action)
                history["phases"].append(phase)
                history["part_index"].append(i)
                history["sample_frame"].append(len(history["time"]))
                tick(stage, action)
                if phase in (4, 5) and not held(part):
                    return finish(f"place_{part}")
                if phase == 6 and not held(part) and not opened:
                    # A lucky drop from above the pocket is not a controlled insertion.
                    if not aligned(part, .010):
                        return finish(f"place_{part}")
                    opened = True
                if phase == 3 and held(part):
                    hold_count += 1
            if phase == 3:
                report["hold_contacts"][part] = hold_count
                if (data.xpos[parts_ids[part], 2] - pose[4] < .12
                        or hold_count < FRAMES[phase] or not held(part)):
                    return finish(f"pick_{part}")
                report["lifted"].append(part)
                if stop_after_pick:
                    return finish()
        if not opened or part not in seated:
            return finish(f"place_{part}")
        if i + 1 < len(parts):
            for t in np.linspace(0, 1, 32):
                tick("retreat", action + _smooth(t) * (np.asarray(HOME) - action))

    # Commission only after 0.4 seconds with BOTH physical clearance and deck contact.
    for _ in range(20):
        tick("settle", action)
        if len(seated) != len(parts):
            return finish("missing_or_unseated")
        if data.xpos[wrist, 2] < .21 or min(data.joint(j).qpos[0] for j in ("left", "right")) < .04:
            return finish("gripper_not_clear")
    if abs(distance) > .01:
        return finish("premature_motion")
    goal = -target if fault == "reverse_drive" else target
    if fault != "no_power":
        report["powered"] = powered = True
        report["power_time"] = float(data.time)
    stable = 0
    for _ in range(200):
        drive = _wheel_torque(goal, distance, data.qvel[vx]) if powered else 0.
        tick("drive", action, drive)
        if len(seated) != len(parts) or data.xmat[rover, 8] < .99:
            return finish("retention")
        if abs(distance-target) < .02 and abs(data.qvel[vx]) < .015:
            stable += 1
        else:
            stable = 0
    if not powered:
        return finish("no_power")
    if stable < 20 or abs(data.xpos[rover, 1] - start[1]) > .04:
        return finish("missed_target")
    if abs(float(np.mean(data.qpos[wheels]))*RADIUS - distance) > .04:
        return finish("wheel_slip")
    return finish()
