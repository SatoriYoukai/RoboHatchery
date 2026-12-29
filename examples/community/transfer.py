"""A small external contribution using only the public simulation and policy APIs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

from examples.community.recheck import versions
from robotfoundry.policy import Policy
from robotfoundry.scene import layout_for, make_xml

TRAIN = tuple(range(700, 708))
PROBE = 900
LEVEL = 2
COLUMNS = ("obs", "action", "phases")


def crossed_parts(seed, level):
    """Mirror the supply pads across x=0 while preserving the rover sockets."""
    layout = layout_for(seed, level)
    layout["parts"] = {
        name: (-sx, sy, dx, dy, base, seat)
        for name, (sx, sy, dx, dy, base, seat) in layout["parts"].items()
    }
    return layout


def heavy_gripper(layout):
    """Add 100 g to the gantry palm without changing actuator names or axes."""
    root = ET.fromstring(make_xml(layout))
    palm = root.find(".//geom[@name='palm']")
    if palm is None:
        raise ValueError("Expected the gantry palm")
    palm.set("mass", str(float(palm.attrib["mass"]) + 0.10))
    return ET.tostring(root, encoding="unicode")


def episode(seed, **controllers):
    from robotfoundry.sim import run

    return run(seed, LEVEL, task_factory=crossed_parts, xml_factory=heavy_gripper,
               **controllers)


class Nearest:
    """Retrieve one demonstration row in the same phase. No learned dynamics."""

    def __init__(self, obs, action, phases):
        self.table = {
            p: (obs[phases == p], action[phases == p]) for p in range(8)
        }

    def predict(self, obs, phase):
        x, y = self.table[phase]
        # Weight one full phase of motion like a 10 cm displacement.
        delta = x - obs
        delta[:, 6] *= 0.10
        return y[np.argmin(np.sum(delta**2, axis=1))].copy()


def record(folder):
    """Produce one numeric archive per successful teacher episode."""
    folder.mkdir(parents=True, exist_ok=True)
    for seed in TRAIN:
        report, arrays = episode(seed)
        if not report["success"]:
            raise RuntimeError(f"Teacher failed on seed {seed}: {report['failure']}")
        np.savez_compressed(folder / f"{seed}.npz", seed=seed, level=LEVEL,
                            **{k: arrays[k] for k in COLUMNS})
    return {"train_seeds": TRAIN, "level": LEVEL}


def compare(folder, seed=PROBE):
    """Fit two controllers from disk, then evaluate on the same unseen layout."""
    if seed in TRAIN:
        raise ValueError("Evaluation seed overlaps the training set")
    demos = []
    for i in TRAIN:
        with np.load(folder / f"{i}.npz", allow_pickle=False) as trace:
            if trace["seed"].item() != i or trace["level"].item() != LEVEL:
                raise ValueError(f"Unexpected seed or level in {i}.npz")
            columns = tuple(trace[k] for k in COLUMNS)
            if len({len(column) for column in columns}) != 1 or not len(columns[0]):
                raise ValueError(f"Missing or mismatched rows in {i}.npz")
            demos.append(columns)
    rows = tuple(np.concatenate(column) for column in zip(*demos))
    joint = Policy.fit(*rows)
    if joint.phases != tuple(range(8)):
        raise ValueError("This task requires demonstrations of all eight phases")
    path = folder / "joint.npz"
    joint.save(path)
    policies = {"nearest": Nearest(*rows), "joint": Policy.load(path)}
    results = {}
    for name, policy in policies.items():
        report, arrays = episode(seed, label=name, pick=policy, place=policy)
        trace = f"{name}-{seed}.npz"
        np.savez_compressed(folder / trace, **arrays)
        results[name] = dict(report, trace=trace)
    receipt = {
        "recipe": "community-transfer", "versions": versions(),
        "level": LEVEL, "train_seeds": TRAIN, "training_rows": len(rows[0]),
        "seed": seed,
        "success": {name: bool(result["success"]) for name, result in results.items()},
        "failures": {k: r["failure"] for k, r in results.items() if not r["success"]},
    }
    summary = {"receipt": receipt, "results": results}
    (folder / f"probe-{seed}.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for action in (record, compare):
        cmd = commands.add_parser(action.__name__, help=action.__doc__)
        cmd.set_defaults(func=action)
        cmd.add_argument("folder", type=Path)
        if action is compare:
            cmd.add_argument("--seed", type=int, default=PROBE)
    args = vars(parser.parse_args())
    function = args.pop("func")
    print(json.dumps(function(**args)))
