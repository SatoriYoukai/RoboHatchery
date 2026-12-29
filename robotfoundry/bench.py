"""Benchmark installed checkpoints without refitting on the evaluation layouts."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

from .policy import Policy
from .sim import FAULTS, run


def _evaluate(spec):
    model_dir, out, level, name, fault, seed, count = spec
    model = Policy.load(model_dir / f"{name}.npz") if name != "teacher" else None
    key = f"level{level}-{name}" + (f"-{fault}" if fault else "")
    episodes = []
    for s in range(seed, seed + count):
        result, _ = run(s, level, pick=model, place=model, stop_after_pick=name == "A",
                        label=name, fault=fault)
        episodes.append(result)
    summary = {
        "level": level, "policy": name, "fault": fault, "seed": seed, "count": count,
        "successes": sum(e["success"] for e in episodes),
        "powered": sum(e["powered"] for e in episodes),
        "failures": dict(Counter(e["failure"] for e in episodes if not e["success"])),
        "max_overlap": max(e["max_overlap"] for e in episodes),
        "max_abs_distance": max(abs(e["distance"]) for e in episodes),
        "positive_goals": sum(e["target"] > 0 for e in episodes),
    }
    if name != "A":
        summary["max_goal_error"] = max(e["goal_error"] for e in episodes)
    (out / f"{key}.json").write_text(json.dumps({**summary, "episodes": episodes},
                                                 indent=2, allow_nan=False) + "\n", encoding="utf8")
    return key, summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--models", type=Path, default=Path("runs/demo"),
                   help="Directory with A, AB, joint and mean .npz checkpoints.")
    p.add_argument("--out", type=Path, default=Path("runs/bench"))
    p.add_argument("--seed", type=int, default=1000)
    p.add_argument("--count", type=int, default=64)
    p.add_argument("--controls", type=int, default=20)
    p.add_argument("--workers", type=int, default=1)
    a = p.parse_args()
    if min(a.count, a.controls, a.workers) < 1 or a.seed < 0:
        p.error("counts/workers must be positive and seed nonnegative")
    a.out.mkdir(exist_ok=True, parents=True)
    specs = [(a.models, a.out, level, policy, None, a.seed, a.count) for level, policy in
             [(2, "AB"), (1, "AB"), (2, "joint"), (2, "teacher"), (2, "mean"), (2, "A")]]
    specs += [(a.models, a.out, 2, "AB", f, a.seed, a.controls) for f in FAULTS]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        results = {}
        for key, summary in pool.map(_evaluate, specs):
            print(f"{key}: {summary['successes']}/{summary['count']}", flush=True)
            results[key] = summary
    (a.out / "summary.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n",
                                        encoding="utf8")


if __name__ == "__main__":
    main()
