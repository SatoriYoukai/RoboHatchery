"""Compare one pinned G1 ONNX policy on two MuJoCo bodies and two servo settings."""

import argparse
import json
from pathlib import Path

import mujoco as mj
import numpy as np

from robotfoundry import bodies
from . import assets


DT = 0.02
SUBSTEPS = 10
TICKS = 300
EXPECTED = {"reference": True, "stock": False, "adapted": True, "fast": False}


def open_session(weights: bytes):
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    session = ort.InferenceSession(weights, sess_options=opts, providers=["CPUExecutionProvider"])
    actual = [(s.name, s.type, s.shape) for s in session.get_inputs() + session.get_outputs()]
    if actual != [("obs", "tensor(float)", [1, 103]), ("continuous_actions", "tensor(float)", [1, 29])]:
        raise ValueError(f"Unexpected policy interface {actual}")
    return session


def mapping(reference, model):
    """Map by name, never by slicing the first 29 actuators of the target."""
    if reference.nu != 29 or model.nu not in (29, 43) or model.opt.timestep != DT / SUBSTEPS:
        raise ValueError("Unexpected G1 model or timestep")
    names = [reference.actuator(i).name for i in range(reference.nu)]
    act = np.array([model.actuator(name).id for name in names])
    joints = model.actuator_trnid[act, 0]
    if names != [model.joint(i).name for i in joints] or len(set(joints)) != 29:
        raise ValueError("Policy joint mapping is not one to one")
    return act, model.jnt_qposadr[joints], model.jnt_dofadr[joints]


def tune(reference, model):
    """Set only the mapped servos. Emulate reference viscous damping in the derivative term."""
    act, _, _ = mapping(reference, model)
    ref_act, _, ref_vel = mapping(reference, reference)
    kp = reference.actuator_gainprm[ref_act, 0]
    kd = reference.dof_damping[ref_vel]
    model.actuator_gainprm[act, 0] = kp
    model.actuator_biasprm[act, 1] = -kp
    model.actuator_biasprm[act, 2] = -kd


def evaluate(reference, model, policy, speed):
    """Drive position targets only. Log the free pelvis and foot sites every 20 ms."""
    act, q, v = mapping(reference, model)
    key = reference.key("knees_bent").qpos
    neutral = key[mapping(reference, reference)[1]]
    data = mj.MjData(model)
    if model.nu == 43:
        mj.mj_resetDataKeyframe(model, data, model.key("stand").id)
        # Keep the fourteen finger targets at rest. Clip the two rounded thumb values.
        data.ctrl[:] = np.clip(data.ctrl, *model.actuator_ctrlrange.T)
        data.qpos[model.jnt_qposadr[model.actuator_trnid[:, 0]]] = data.ctrl
    data.qpos[:7] = key[:7]
    data.qpos[q] = data.ctrl[act] = neutral
    previous = np.zeros(29)
    imu = model.site("imu_in_pelvis").id
    feet = [model.site(f"{side}_foot").id for side in ("left", "right")]
    frames, foot_z = [], []
    for tick in range(TICKS + 1):
        mj.mj_forward(model, data)
        if (np.any(data.warning.number) or not np.isfinite(data.qpos).all()
                or not np.isfinite(data.qvel).all() or abs(data.time - tick * DT) > 1e-8):
            raise RuntimeError(f"Invalid simulation state at tick {tick}")
        frames.append(data.qpos.copy())
        foot_z.append(data.site_xpos[feet, 2])
        if data.qpos[2] < 0.5 or tick == TICKS:
            break
        phase = tick * DT * 1.5 * 2 * np.pi
        c, s = np.cos(phase), np.sin(phase)
        obs = np.concatenate([
            data.sensor("local_linvel_pelvis").data,
            data.sensor("gyro_pelvis").data,
            -data.site_xmat[imu, 6:9],  # World down vector in the pelvis IMU frame.
            [speed, 0, 0], data.qpos[q] - neutral, data.qvel[v], previous, [c, -c, s, -s],
        ]).astype(np.float32)
        previous = policy.run(["continuous_actions"], {"obs": obs[None]})[0][0]
        if not np.isfinite(previous).all():
            raise RuntimeError("Nonfinite action")
        data.ctrl[act] = neutral + 0.5 * previous
        mj.mj_step(model, data, nstep=SUBSTEPS)
    path = np.asarray(frames)
    return score(path, foot_z, speed), path


def score(path, foot_z, speed):
    # Hysteresis on ankle-site height counts lifts followed by a return to stance.
    lifted = np.zeros(2, dtype=bool)
    returns = np.zeros(2, dtype=int)
    for heights in foot_z:
        lifted |= heights >= 0.08
        returns += lifted & (heights <= 0.05)
        lifted &= heights > 0.05
    x, y, z = path[:, :3].T
    distance = x[-1] - x[0]
    target = TICKS * DT * speed
    lateral = np.abs(y - y[0]).max()
    checks = {
        "upright": bool(len(path) == TICKS + 1 and z.min() >= 0.50),
        "distance": bool(abs(distance - target) <= 0.25 * target),
        "lane": bool(lateral <= 0.75),
        "foot_motion": bool(returns.min() >= 3),
    }
    return {
        "command_m_s": speed, "seconds": round((len(path) - 1) * DT, 2),
        "forward_m": round(float(distance), 5), "target_m": target,
        "max_abs_lateral_m": round(float(lateral), 5),
        "min_pelvis_z_m": round(float(z.min()), 5),
        "foot_returns_left_right": returns.tolist(),
        "checks": checks, "passed": all(checks.values()),
        "pelvis_xyz_each_second_m": path[::50, :3].round(4).tolist(),
    }


def run(args):
    import onnxruntime as ort

    ref, target, weights = assets.load(args.cache, args.fetch, args.policy)
    policy = open_session(weights)
    results = {}
    results["reference"], _ = evaluate(ref, ref, policy, 0.5)
    results["stock"], stock = evaluate(ref, target, policy, 0.5)
    tune(ref, target)
    results["adapted"], adapted = evaluate(ref, target, policy, 0.5)
    results["fast"], _ = evaluate(ref, target, policy, 1.5)
    if args.video or args.poster:
        from .render import render
        render(target, stock, adapted, results, args.video, args.poster)
    return {
        "task": "g1-bridge", "playground": assets.PLAYGROUND,
        "menagerie": bodies.REVISION, "policy_sha256": assets.SHA256,
        "runtime": {"mujoco": mj.__version__, "numpy": np.__version__,
                    "onnxruntime": ort.__version__, "provider": policy.get_providers()},
        "reference_actuators": ref.nu, "target_actuators": target.nu,
        "policy_order": [ref.actuator(i).name for i in range(ref.nu)],
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing or corrupt inputs")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "robotfoundry")
    parser.add_argument("--policy", type=Path, help="Already downloaded, pinned g1_policy.onnx")
    parser.add_argument("--report", type=Path, help="Save complete JSON results")
    parser.add_argument("--video", type=Path, help="Render an MP4 from the two 43-axis trials")
    parser.add_argument("--poster", type=Path, help="Render a comparison still")
    parser.add_argument("--check", action="store_true", help="Fail if trial outcomes differ")
    args = parser.parse_args()
    outputs = [(args.video, (".mp4",)), (args.poster, (".jpg", ".jpeg", ".png")),
               (args.report, (".json",))]
    for path, formats in outputs:
        if path and path.suffix.lower() not in formats:
            parser.error(f"Expected an output ending in {' or '.join(formats)}")
        if path and args.policy and path.resolve() == args.policy.resolve():
            parser.error("Use different paths for outputs and the policy input")
    try:
        report = run(args)
    except ImportError as exc:
        parser.error(f'{exc}. Install python -m pip install -e ".[bridge,video]"')
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))
    payload = json.dumps(report, indent=2, allow_nan=False)
    print(payload)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(payload + "\n", encoding="utf-8")
    trials = report["results"]
    passed = {k: result["passed"] for k, result in trials.items()}
    if args.check and (passed != EXPECTED or trials["stock"]["checks"]["upright"]
                       or not trials["fast"]["checks"]["upright"] or trials["fast"]["checks"]["lane"]):
        parser.error("Outcomes changed. Inspect per-trial checks in the report.")


if __name__ == "__main__":
    main()
