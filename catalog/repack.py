"""Recreate the two training tables and one full rollout from CLI traces."""

import argparse
import json
from pathlib import Path

import numpy as np


def pack(folder: Path, dest: Path):
    dest.mkdir(parents=True, exist_ok=True)
    for skill, name in (("A", "pick"), ("B", "place")):
        report = json.loads((folder / f"train-{skill}.json").read_text(encoding="utf-8"))
        data = {key: [] for key in ("obs", "action", "phases", "seed", "part_index", "sample_frame")}
        for seed in report["training_seeds"]:
            with np.load(folder / "traces" / f"train-{skill}" / f"{seed}.npz", allow_pickle=False) as trace:
                mask = (trace["phases"] < 4) if skill == "A" else (trace["phases"] >= 4)
                for key, chunks in data.items():
                    chunks.append(np.full(mask.sum(), seed) if key == "seed" else trace[key][mask])
        table = {key: np.concatenate(chunks) for key, chunks in data.items()}
        if len(table["obs"]) != report["training_rows"]:
            raise ValueError(f"Wrong training row count for {skill}")
        np.savez_compressed(dest / f"{name}.npz", **table)
    (dest / "rollout-500.npz").write_bytes((folder / "traces/eval-AB/500.npz").read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    pack(args.folder, args.destination)
