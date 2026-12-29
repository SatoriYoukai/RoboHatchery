"""Recheck the published gantry-l2 policy and print a small, shareable result."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import mujoco
import numpy as np

import robotfoundry
from robotfoundry.policy import Policy

ROOT = Path(__file__).resolve().parents[2]


def versions():
    package = Path(robotfoundry.__file__).parent
    files = [package / name for name in ("sim.py", "scene.py", "policy.py")]
    files.extend((Path(__file__), Path(__file__).with_name("transfer.py")))
    code = "\0".join(f.read_text(encoding="utf-8") for f in files)
    return {
        "code": sha256(code.encode()).hexdigest()[:16],
        "robohatchery": robotfoundry.__version__,
        "python": ".".join(map(str, sys.version_info[:3])),
        "mujoco": mujoco.__version__, "numpy": np.__version__,
    }


def recheck(seed=500, count=16):
    from robotfoundry.sim import run

    if seed < 0 or count < 1:
        raise ValueError("Expected a nonnegative start seed and a positive count")
    catalog = ROOT / "catalog"
    card = json.loads((catalog / "resources/gantry-ab.json").read_text(encoding="utf-8"))
    path = catalog / "assets/gantry-l2/AB.npz"
    digest = sha256(path.read_bytes()).hexdigest()
    if digest != card["artifacts"][0]["sha256"]:
        raise ValueError("AB weights do not match the catalog entry")
    policy = Policy.load(path)
    failed = []
    for i in range(seed, seed + count):
        report, _ = run(i, 2, label="AB", pick=policy, place=policy)
        if not report["success"]:
            failed.append(i)

    # Use a fixed list of fields. Never forward logs, paths or environment variables.
    return {
        "recipe": "gantry-l2", "versions": versions(),
        "weights": "gantry-ab", "sha256": digest,
        "level": 2, "first_seed": seed, "count": count,
        "successes": count - len(failed), "failed_seeds": failed,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=500)
    parser.add_argument("--count", type=int, default=16)
    args = parser.parse_args()
    print(json.dumps(recheck(args.seed, args.count)))
