"""Learn a Cartesian inverse map from Panda exploration and test it on Fetch."""

from __future__ import annotations

import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import numpy as np

ASSETS = Path("catalog/assets/experience")
STEPS = "panda-steps.npz"
WEIGHTS = "panda-inverse.npz"
SOURCE = "PandaReach-v3"
TARGET = "FetchReach-v4"
SHUFFLE_SEED = 31


def collect(assets):
    import gymnasium as gym
    import panda_gym  # noqa: F401  registers the task

    assets.mkdir(parents=True, exist_ok=True)
    rows = []
    env = gym.make(SOURCE, render_mode="rgb_array")
    try:
        for seed in range(16):
            rng = np.random.default_rng(100 + seed)
            obs, _ = env.reset(seed=seed)
            for t in range(25):
                # Exploration ignores the goal and reward, including failed moves.
                action = rng.uniform(-1, 1, 3).astype(np.float32)
                start = obs["achieved_goal"].copy()
                obs, _, done, truncated, _ = env.step(action.copy())
                rows.append((seed, t, start, action, obs["achieved_goal"].copy()))
                if done or truncated:
                    break
    finally:
        env.close()

    names = ("seed", "t", "start", "action", "end")
    np.savez_compressed(assets / STEPS, **dict(zip(names, zip(*rows))))
    return {"source": SOURCE, "rows": len(rows), "versions": {
        pkg: version(pkg) for pkg in ("numpy", "gymnasium", "panda-gym", "pybullet")
    }}


def inverse(start, action, end, *, shuffle=False):
    """Least squares from measured world displacement (metres) to XYZ command."""
    start = np.asarray(start, dtype=float)
    end = np.asarray(end, dtype=float)
    action = np.asarray(action, dtype=float)
    if start.ndim != 2 or start.shape[1] != 3 or action.shape != start.shape or end.shape != start.shape:
        raise ValueError("Expected paired XYZ rows")
    dx = end - start
    if not (np.isfinite(dx).all() and np.isfinite(action).all()):
        raise ValueError("Expected finite rows")
    if shuffle:
        action = np.random.default_rng(SHUFFLE_SEED).permutation(action)
    weights, _, rank, _ = np.linalg.lstsq(dx, action, rcond=None)
    if rank != 3:
        raise ValueError("Exploration must span all three axes")
    return weights


def from_steps(assets, *, shuffle=False):
    with np.load(assets / STEPS, allow_pickle=False) as data:
        return inverse(data["start"], data["action"], data["end"], shuffle=shuffle)


def fit(assets):
    weights = from_steps(assets)
    np.savez_compressed(assets / WEIGHTS, weights=weights)
    return {"weights": weights.tolist()}


def fetch_action(obs, weights):
    error = obs["desired_goal"] - obs["achieved_goal"]
    xyz = np.clip(error @ weights, -1, 1)
    # FetchReach exposes a fourth channel for its blocked gripper.
    return np.array([*xyz, 0], dtype=np.float32)


def episode(env, weights, seed):
    obs, _ = env.reset(seed=seed)
    first = None
    for step in range(1, 51):
        obs, _, done, truncated, info = env.step(fetch_action(obs, weights))
        success = bool(info["is_success"])
        if success and first is None:
            first = step
        if done or truncated:
            break
    if step != 50:
        raise ValueError("Expected the 50-step FetchReach horizon")
    error = np.linalg.norm(obs["desired_goal"] - obs["achieved_goal"])
    return dict(seed=seed, success=success, first_success=first, final_error_m=float(error))


def evaluate(assets, out):
    import gymnasium as gym
    import gymnasium_robotics

    gym.register_envs(gymnasium_robotics)
    with np.load(assets / WEIGHTS, allow_pickle=False) as data:
        learned = data["weights"]
    if learned.shape != (3, 3) or not np.allclose(learned, from_steps(assets)):
        raise ValueError("Weights disagree with a fresh fit on the exploration data")
    controllers = {
        "transfer": learned,
        "shuffled": from_steps(assets, shuffle=True),
        "zero": np.zeros((3, 3)),
        "analytic": np.eye(3) / 0.05,  # Fetch's nominal 5 cm command scale
    }
    report = {
        "source": SOURCE, "target": TARGET, "horizon": 50, "shuffle_seed": SHUFFLE_SEED,
        "sha256": {f: hashlib.sha256((assets / f).read_bytes()).hexdigest()
                   for f in (STEPS, WEIGHTS)},
        "versions": {pkg: version(pkg) for pkg in
                     ("gymnasium", "gymnasium-robotics", "mujoco", "numpy")},
        "results": {},
    }
    env = gym.make(TARGET)
    try:
        for name, weights in controllers.items():
            episodes = [episode(env, weights, seed) for seed in range(500, 532)]
            hits = [e["first_success"] for e in episodes if e["first_success"] is not None]
            report["results"][name] = {
                "count": len(episodes), "successes": sum(e["success"] for e in episodes),
                "median_steps_to_success": float(np.median(hits)) if hits else None,
                "episodes": episodes,
            }
    finally:
        env.close()
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return {k: {f: v for f, v in r.items() if f != "episodes"}
            for k, r in report["results"].items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for operation in (collect, fit, evaluate):
        command = commands.add_parser(operation.__name__)
        command.set_defaults(func=operation)
        command.add_argument("--assets", type=Path,
                             default=ASSETS if operation is evaluate else Path("runs/panda"))
        if operation is evaluate:
            command.add_argument("--out", type=Path, default=Path("runs/transfer"))
    args = vars(parser.parse_args())
    fn = args.pop("func")
    print(json.dumps(fn(**args), indent=2))
