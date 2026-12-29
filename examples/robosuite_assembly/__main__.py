"""Run paired insertion checks on robosuite's unmodified task."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
from importlib.metadata import version

import numpy as np

from . import CENTER, fit

STEPS = 100
HOLD = 10
SEEDS = (2, 7, 11)
OFFSETS_MM = (0, 45, 90)
FILES = (
    "environments/manipulation/two_arm_peg_in_hole.py",
    "models/assets/objects/plate-with-hole.xml",
    "models/assets/robots/panda/robot.xml",
    "controllers/config/robots/default_panda.json",
)


def action(env, step, offset_mm):
    from scipy.spatial.transform import Rotation

    # Orient the peg downwards and turn the plate horizontal. After settling,
    # lower the peg wrist by 170 mm. Targets are world-frame wrist poses.
    height = 1.29 - 0.17 * np.clip((step - 54) / 33, 0, 1)
    # Keep the arms apart while the plate swings into position.
    staging = step < 22
    targets = (
        ([offset_mm / 1000, -0.20 if staging else -0.06, height], np.diag([-1, 1, -1])),
        ([-0.17, 0.12 if staging else -0.06, 0.94], np.array([[0, 0, 1], [0, -1, 0], [1, 0, 0]])),
    )
    command = []
    for robot, (pos, rot) in zip(env.robots, targets):
        c = robot.part_controllers["right"]
        # Panda OSC_POSE consumes normalised base-frame deltas.
        dp = c.origin_ori.T @ (pos - c.ref_pos)
        dr = c.origin_ori.T @ Rotation.from_matrix(rot @ c.ref_ori_mat.T).as_rotvec()
        command.extend(np.r_[dp / 0.05, dr / 0.5])
    return np.clip(command, *env.action_spec)


def contact(env):
    import mujoco

    m, d = env.sim.model._model, env.sim.data._data
    pairs = {env.peg_body_id, env.hole_body_id}
    total = 0.0
    count = 0
    wrench = np.zeros(6)
    for i, c in enumerate(d.contact):
        if set(m.geom_bodyid[c.geom]) == pairs:
            count += 1
            mujoco.mj_contactForce(m, d, i, wrench)
            total += float(wrench[0])
    return count, total


def snapshot(env, step, reward):
    d = env.sim.data
    peg, plate = env.peg_body_id, env.hole_body_id
    world_to_plate = d.body_xmat[plate].reshape(3, 3).T
    center = world_to_plate @ (d.body_xpos[peg] - d.body_xpos[plate]) - CENTER
    axis = world_to_plate @ d.body_xmat[peg].reshape(3, 3)[:, 2]
    t, radial, cosine = env._compute_orientation()
    official = bool(env._check_success())
    if reward != float(official):
        raise RuntimeError("sparse reward disagrees with the upstream success flag")
    count, force = contact(env)
    margins = fit(center, axis, *env.peg.size) if axis[2] > 0 else None
    return {
        "step": step, "reward": float(reward), "official": official,
        "t_mm": float(1000 * t), "d_mm": float(1000 * radial), "cosine": float(cosine),
        "peg_plate_contacts": count, "normal_sum_N": force,
        "tip_beyond_far_face_mm": None if margins is None else 1000 * margins[0],
        "base_before_near_face_mm": None if margins is None else 1000 * margins[1],
        "side_margin_mm": None if margins is None else 1000 * margins[2],
        "through": margins is not None and min(margins) > 0,
    }


def trial(suite, seed, offset_mm, trace_dir):
    env = suite.make(
        "TwoArmPegInHole", robots=["Panda", "Panda"], env_configuration="opposed",
        has_renderer=False, has_offscreen_renderer=False, use_camera_obs=False,
        initialization_noise=None, seed=seed, hard_reset=False, control_freq=20,
        horizon=STEPS, reward_shaping=False,
    )
    try:
        env.reset()
        samples = []
        for i in range(STEPS):
            cmd = action(env, i, offset_mm)
            _, reward, done, _ = env.step(cmd)
            if done != (i + 1 == STEPS):
                raise RuntimeError("unexpected episode horizon")
            state = snapshot(env, i + 1, reward)
            samples.append(state | {"action": cmd.tolist()})
        if trace_dir:
            save(trace_dir / f"seed-{seed}-offset-{offset_mm}.json", samples)
        return {
            "seed": seed, "offset_mm": offset_mm,
            "peg_radius_mm": float(env.peg.size[0] * 1000),
            "first_official_step": next((s["step"] for s in samples if s["official"]), None),
            "official_last_10": all(s["official"] for s in samples[-HOLD:]),
            "through_last_10": all(s["through"] for s in samples[-HOLD:]),
            "contact_samples": sum(s["peg_plate_contacts"] > 0 for s in samples),
            "peak_sampled_normal_sum_N": max(s["normal_sum_N"] for s in samples),
            "final": state,
        }
    finally:
        env.close()


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("runs/robosuite-insertion/report.json"))
    parser.add_argument("--traces", type=Path, help="save all actions and measurements")
    parser.add_argument("--seed", type=int, help="limit the check to one seed")
    args = parser.parse_args()
    os.environ.setdefault("NUMBA_DISABLE_JIT", "1")
    import robosuite as suite

    root = Path(suite.__file__).parent
    results = []
    for seed in SEEDS if args.seed is None else [args.seed]:
        for offset in OFFSETS_MM:
            row = trial(suite, seed, offset, args.traces)
            results.append(row)
            print(seed, offset, row["official_last_10"], row["through_last_10"],
                  row["contact_samples"], flush=True)
    save(args.out, {
        "task": "TwoArmPegInHole", "robots": ["Panda", "Panda"], "controller": "OSC_POSE",
        "python": platform.python_version(), "system": platform.system(),
        "versions": {p: version(p) for p in ("robosuite", "mujoco", "numpy", "scipy", "mink")},
        "file_sha256": {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in FILES},
        "control_hz": 20, "steps": STEPS, "hold_samples": HOLD,
        "initialization_noise": None, "trials": results,
    })


if __name__ == "__main__":
    main()
