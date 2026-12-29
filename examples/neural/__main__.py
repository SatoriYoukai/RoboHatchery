"""Train from first-recipe demonstrations or recheck the bundled joint model."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import mujoco
import numpy as np

from robotfoundry.sim import run

from . import BUNDLED, NeuralPolicy
from .train import STEPS, read_skill, variants


def evaluate(path, seeds, out=None):
    policy = NeuralPolicy.load(path)
    failures, passed = {}, []
    for seed in seeds:
        episode, trace = run(seed, 2, pick=policy, place=policy, label="neural")
        if episode["success"]:
            passed.append(seed)
        else:
            failures[seed] = episode["failure"]
            if out:
                np.savez_compressed(out / f"failed-{path.stem}-{seed}.npz", **trace)
    return dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                parameters=policy.nets.size + policy.heads.size,
                successes=len(passed), passed=passed, failures=failures,
                failure_counts=dict(Counter(failures.values())))


def compare(data, out, seeds):
    a, a_info = read_skill(data, "A")
    b, b_info = read_skill(data, "B")
    if set(seeds).intersection(a_info["attempts"] + b_info["attempts"]):
        raise ValueError("Evaluation seeds overlap with training attempts")
    out.mkdir(parents=True, exist_ok=True)
    result = dict(training=dict(A=a_info, B=b_info, steps_per_fit=STEPS), models={})
    for name, model in variants(a, b):
        path = out / f"{name}.npz"
        model.save(path)
        metrics = evaluate(path, seeds, out)
        restored = NeuralPolicy.load(path)
        for skill, blocks in (("A", a), ("B", b)):
            residuals = np.concatenate([
                restored.predict_batch(x, np.full(len(x), p)) - y
                for p, (x, y, _, _) in blocks.items()
            ])
            metrics[f"train_{skill}_rmse_mm"] = round(float(np.mean(residuals**2)**.5 * 1000), 6)
        result["models"][name] = metrics
        print(name, metrics["successes"], "/", len(seeds), flush=True)
    # Score command fidelity offline on the same, complete teacher sequences.
    # This separate diagnostic never supplies setpoints to a model rollout.
    reference = []
    for seed in seeds:
        episode, trace = run(seed, 2)
        if not episode["success"]:
            raise ValueError(f"Reference trajectory incomplete on seed {seed}")
        reference.append(tuple(trace[k] for k in ("obs", "action", "phases")))
    x, y, ids = [np.concatenate(col) for col in zip(*reference)]
    for name, metrics in result["models"].items():
        model = NeuralPolicy.load(out / f"{name}.npz")
        error = (model.predict_batch(x, ids) - y) * 1000
        for skill, mask in (("A", ids < 4), ("B", ids >= 4)):
            metrics[f"dev_{skill}_rmse_mm"] = round(float(np.mean(error[mask]**2)**.5), 6)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "train"))
    parser.add_argument("--data", type=Path, default=BUNDLED.parent.parent / "gantry-l2")
    parser.add_argument("--out", type=Path, default=Path("runs/neural"))
    parser.add_argument("--seed", type=int, default=500)
    parser.add_argument("--count", type=int, default=16)
    args = parser.parse_args()
    if args.seed < 0 or args.count < 1:
        parser.error("Expected nonnegative seed and positive count")
    seeds = range(args.seed, args.seed + args.count)
    report = dict(level=2, seeds=list(seeds), numpy=np.__version__, mujoco=mujoco.__version__)
    if args.command == "check":
        if set(seeds).intersection(range(100, 148)):
            parser.error("Evaluation seeds overlap with bundled model training")
        report.update(joint=evaluate(BUNDLED, seeds))
    else:
        report.update(compare(args.data, args.out, seeds))
        (args.out / "report.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
