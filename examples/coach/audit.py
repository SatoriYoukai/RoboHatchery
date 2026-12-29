"""Audit a B round using only its saved training traces and checkpoints."""

import argparse
import json
from pathlib import Path

import numpy as np

from robotfoundry.policy import Policy


def _rows(folder, skill):
    """Yield the training row subset for each retained scene."""
    report = json.loads((folder / f"train-{skill}.json").read_text(encoding="utf-8"))
    count = 0
    for episode in report["episodes"]:
        if not episode["success"]:
            continue
        with np.load(folder / episode["trace"], allow_pickle=False) as trace:
            phases = trace["phases"]
            keep = {"A": phases < 4, "B": phases >= 4, "AB": phases >= 0}[skill]
            count += int(keep.sum())
            yield episode["seed"], tuple(
                trace[k][keep] for k in ("obs", "action", "phases", "part_index")
            )
    if count != report["training_rows"]:
        raise ValueError(f"Unexpected number of fitted rows for {skill}")


def verify_subset(a_folder, b_folder, direct_folder):
    """Match staged rows exactly by seed, part, phase and row order."""
    direct = dict(_rows(direct_folder, "AB"))
    matched = 0
    for skill, folder in (("A", a_folder), ("B", b_folder)):
        for seed, rows in _rows(folder, skill):
            full = direct[seed]
            phases, parts = full[2:]
            keep = (phases < 4) & (parts == 0) if skill == "A" else phases >= 4
            for staged, reference in zip(rows, full):
                np.testing.assert_array_equal(staged, reference[keep])
            matched += len(rows[0])
    return matched


def audit(folder, direct=None):
    decision = json.loads((folder / "decision.json").read_text(encoding="utf-8"))
    if decision["choice"]["skill"] != "B":
        raise ValueError("Pass a B round directory")
    parent = folder.parent / f"round-{decision['choice']['parent']:03d}" / "A.npz"
    a = Policy.load(parent)
    ab = Policy.load(folder / "AB.npz")
    training = json.loads((folder / "train-B.json").read_text(encoding="utf-8"))
    examples = []
    picks = 0
    for episode in training["episodes"]:
        with np.load(folder / episode["trace"], allow_pickle=False) as trace:
            x, y, phases = (trace[key] for key in ("obs", "action", "phases"))
        pick = phases < 4
        predicted = a.predict_batch(x[pick], phases[pick])
        np.testing.assert_allclose(y[pick], predicted, atol=1e-9, rtol=0)
        np.testing.assert_array_equal(ab.predict_batch(x[pick], phases[pick]), predicted)
        picks += int(pick.sum())
        if episode["success"]:
            examples.append((x[~pick], y[~pick], phases[~pick]))
    if not picks or not examples:
        raise ValueError("Need both pick actions and successful placement examples")
    x, y, phases = (np.concatenate(column) for column in zip(*examples))
    if len(x) != training["training_rows"]:
        raise ValueError("Reported row count does not match the successful placement rows")
    b = Policy.fit(x, y, phases)
    np.testing.assert_allclose(
        ab.predict_batch(x, phases), b.predict_batch(x, phases), atol=1e-9, rtol=0,
    )
    result = {"verified_pick_rows": picks, "refitted_placement_rows": len(x)}
    if direct is not None:
        result["exact_joint_subset_rows"] = verify_subset(parent.parent, folder, direct)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--direct", type=Path, help="Compare with the full teacher round")
    args = parser.parse_args()
    print(json.dumps(audit(args.folder, args.direct), indent=2))
