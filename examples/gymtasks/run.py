"""Score fixed-seed Gymnasium-Robotics episodes on CPU."""

import argparse
from collections.abc import Mapping
import json
from pathlib import Path

import numpy as np

from .feedback import Feedback


TASKS = {
    "fetch-reach": "FetchReach-v4",
    "fetch-push": "FetchPush-v4",
    "fetch-pick": "FetchPickAndPlace-v4",
    "fetch-slide": "FetchSlide-v4",
    "shadow-reach": "HandReach-v3",
    "shadow-block": "HandManipulateBlock_ContinuousTouchSensors-v1",
    "shadow-egg": "HandManipulateEgg-v1",
    "shadow-pen": "HandManipulatePen-v1",
    "adroit-door": "AdroitHandDoor-v2",
    "adroit-hammer": "AdroitHandHammer-v2",
    "adroit-pen": "AdroitHandPen-v2",
    "adroit-relocate": "AdroitHandRelocate-v2",
    "franka-kitchen": "FrankaKitchen-v1",
    "point-maze": "PointMaze_UMaze-v3",
    "ant-maze": "AntMaze_UMaze-v5",
}
FEEDBACK = {"fetch-reach", "fetch-push", "fetch-pick", "fetch-slide", "point-maze"}
SEED, COUNT = 120, 8


def layout(obs):
    if isinstance(obs, Mapping):
        return {k: layout(v) for k, v in obs.items()}
    return list(obs.shape)


def finite(obs):
    if isinstance(obs, Mapping):
        return all(map(finite, obs.values()))
    return np.isfinite(obs).all()


def successful(task, info):
    if task == "franka-kitchen":
        return not info["tasks_to_complete"]
    if task.startswith(("fetch-", "shadow-")):
        return bool(info["is_success"])
    return bool(info["success"])


def episode(env, task, seed, factory=None):
    """factory(task, initial) returns an observation + step -> action callable."""
    obs, _ = env.reset(seed=seed)
    if not env.observation_space.contains(obs) or not finite(obs):
        raise ValueError(f"{task} invalid reset for seed {seed}")
    space = env.action_space
    rng = np.random.default_rng(10_000 + seed)
    controller = factory(task, obs) if factory else None
    rewards, first_hit = [], None
    for step in range(env.spec.max_episode_steps):
        action = controller(obs, step) if controller else rng.uniform(space.low, space.high)
        action = np.asarray(action, dtype=space.dtype)
        if not space.contains(action):
            raise ValueError(f"{task} invalid action for seed {seed}, step {step}")
        obs, reward, done, timeout, info = env.step(action)
        if not env.observation_space.contains(obs) or not finite(obs) or not np.isfinite(reward):
            raise ValueError(f"{task} invalid transition for seed {seed}, step {step}")
        rewards.append(float(reward))
        hit = successful(task, info)
        if hit and first_hit is None:
            first_hit = step + 1
        if done or timeout:
            break
    else:
        raise RuntimeError(f"{task} exceeded its registered horizon")
    record = {
        "seed": seed, "steps": len(rewards), "return": round(sum(rewards), 6),
        "terminated": bool(done), "truncated": bool(timeout),
        "first_hit_step": first_hit, "final_success": hit,
    }
    if task == "franka-kitchen":
        record["completed"] = sorted(info["episode_task_completions"])
    if task.startswith("fetch-") or task.endswith("-maze"):
        error = np.linalg.norm(obs["achieved_goal"] - obs["desired_goal"])
        record["final_goal_distance"] = round(float(error), 6)
    return record


def make(task, **options):
    import gymnasium as gym
    import gymnasium_robotics

    gym.register_envs(gymnasium_robotics)
    if task.endswith("-maze"):
        options["continuing_task"] = False
    return gym.make(TASKS[task], **options)


def evaluate(task, seeds, factory=None):
    """Use a fresh environment per policy. Record complete trials including failures."""
    with make(task) as env:
        episodes = [episode(env, task, seed, factory) for seed in seeds]
        result = {
            "successes": sum(x["final_success"] for x in episodes),
            "episodes": episodes,
        }
        spec = {
            "environment": TASKS[task], "horizon": env.spec.max_episode_steps,
            "observation": layout(env.observation_space),
            "action": list(env.action_space.shape), "dtype": str(env.action_space.dtype),
        }
    return spec, result


def run(tasks, seeds):
    from importlib.metadata import version

    versions = {p: version(p) for p in ("gymnasium-robotics", "gymnasium", "mujoco", "numpy")}
    records = {}
    for task in tasks:
        spec, random = evaluate(task, seeds)
        records[task] = {**spec, "random": random}
        if task in FEEDBACK:
            _, records[task]["feedback"] = evaluate(task, seeds, Feedback)
    return {"versions": versions, "seeds": list(seeds), "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=TASKS, help="Run a single task by catalog ID")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--count", type=int, default=COUNT)
    parser.add_argument("--report", type=Path, help="Save complete per-episode JSON")
    args = parser.parse_args()
    if args.seed < 0 or args.count < 1:
        parser.error("Use a nonnegative seed and a positive episode count")
    if args.report and args.report.suffix.lower() != ".json":
        parser.error("Use a JSON report path")
    try:
        tasks = [args.task] if args.task else TASKS
        report = run(tasks, range(args.seed, args.seed + args.count))
    except (ImportError, ModuleNotFoundError) as exc:
        parser.error(f'{exc}. Install .[gymtasks] with Python 3.11 or 3.12')
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Final successes per task")
    for name, row in report["records"].items():
        print(f"{name:18}", "    ".join(
            f"{kind} {row[kind]['successes']}/{args.count}"
            for kind in ("random", "feedback") if kind in row
        ))


if __name__ == "__main__":
    main()
