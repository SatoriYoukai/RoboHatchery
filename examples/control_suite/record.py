"""Record repeatable headless Control Suite probes with no learned policy."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path

import numpy as np


def array_hash(arrays):
    """Hash sorted numeric arrays, independent of ZIP headers."""
    digest = hashlib.sha256()
    for key, arr in sorted(arrays.items()):
        digest.update(json.dumps([key, arr.dtype.str, arr.shape]).encode("ascii"))
        digest.update(arr.tobytes())
    return digest.hexdigest()


def probe(domain, task, seed, steps):
    """Record observation[t], action[t], reward[t+1], observation[t+1]."""
    from dm_control import suite

    if not (1 <= steps <= 10000 and 0 <= seed < 2**32):
        raise ValueError("Use 1..10000 steps and a uint32 seed.")
    env = suite.load(domain, task, task_kwargs={"random": seed})
    try:
        rng = np.random.default_rng(seed)
        spec = env.action_spec()
        ts = env.reset()
        rows = {key: [np.array(value, copy=True)] for key, value in ts.observation.items()}
        actions, rewards, discounts, last = [], [], [], []
        for _ in range(steps):
            action = rng.uniform(spec.minimum, spec.maximum, size=spec.shape).astype(spec.dtype)
            spec.validate(action)
            ts = env.step(action)
            actions.append(action.copy())
            rewards.append(float(ts.reward))
            discounts.append(float(ts.discount))
            last.append(ts.last())
            if ts.observation.keys() != rows.keys():
                raise ValueError("Observation keys changed during a rollout.")
            for key, value in ts.observation.items():
                rows[key].append(np.array(value, copy=True))
            if last[-1]:
                break
        arrays = {"obs_" + key: np.stack(values) for key, values in rows.items()}
        arrays.update(action=np.stack(actions), reward=np.asarray(rewards),
                      discount=np.asarray(discounts), last=np.asarray(last))
        if not all(np.isfinite(a).all() for a in arrays.values()):
            raise ValueError("Nonfinite trace")
        record = {
            "domain": domain, "task": task, "seed": seed, "steps": len(actions),
            "control_dt": float(env.control_timestep()), "return": sum(rewards),
            "shapes": {key: list(arr.shape) for key, arr in arrays.items()},
            "arrays_sha256": array_hash(arrays),
        }
        return arrays, record
    finally:
        env.close()


def main():
    from dm_control import suite

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", choices=sorted(suite.TASKS_BY_DOMAIN))
    parser.add_argument("--task")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=32)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    if args.task and (args.domain, args.task) not in suite.ALL_TASKS:
        parser.error("--task requires a matching --domain")
    args.out.mkdir(parents=True, exist_ok=False)
    report = {
        "versions": {name: version(name) for name in ("dm-control", "mujoco", "numpy")},
        "controller": "seeded uniform random actions within each action spec",
        "requested_steps": args.steps, "records": [],
    }
    for domain, task in sorted(suite.ALL_TASKS):
        if (args.domain and args.domain != domain) or (args.task and args.task != task):
            continue
        arrays, record = probe(domain, task, args.seed, args.steps)
        trace = args.out / f"{domain}-{task}.npz"
        with trace.open("xb") as file:
            np.savez_compressed(file, **arrays)
        with np.load(trace, allow_pickle=False) as loaded:
            if array_hash(loaded) != record["arrays_sha256"]:
                raise ValueError(f"Trace readback failed for {trace.name}")
        report["records"].append(record)
    with (args.out / "report.json").open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2, allow_nan=False)
        file.write("\n")
    print(f"Recorded and read back {len(report['records'])} traces at {args.out}")


if __name__ == "__main__":
    main()
