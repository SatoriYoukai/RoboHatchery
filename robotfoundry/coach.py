"""An external agent chooses each experiment. Only the simulator scores it."""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import tempfile


# No arbitrary seed or evaluation-file input in the coaching loop.
DEV = (500, 16)
TRAIN = {"A": (100, 24), "B": (124, 24), "AB": (100, 48)}
CANDIDATES = {"A": ("A",), "B": ("AB",), "AB": ("joint", "mean")}


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _run(folder, level, span, *command):
    from .__main__ import main

    # Hide temporary paths. Only the committed round summary belongs on stdout.
    with redirect_stdout(io.StringIO()):
        code = main([*command, "--out", str(folder), "--level", str(level),
                     "--seed", str(span[0]), "--count", str(span[1])])
    if code:
        raise ValueError(f"Simulator failed with exit status {code}")


def _score(report):
    score = {key: report[key] for key in ("seed", "count", "successes", "failures")}
    score["failed_seeds"] = [
        report["seed"] + i for i, episode in enumerate(report["episodes"]) if not episode["success"]
    ]
    return score


def _round(out, number):
    return out / f"round-{number:03d}"


def _history(out):
    history = []
    while (folder := _round(out, len(history) + 1)).exists():
        history.append(_read(folder / "decision.json"))
    return history


def _decision(out, note):
    if (out / "frozen").exists():
        raise ValueError("Already frozen. Start a new directory for a new experiment.")
    if not isinstance(note, str) or not note.strip() or len(note) > 240 or "\n" in note or "\r" in note:
        raise ValueError("Supply one short public note (1..240 characters)")
    return _history(out)


def step(out, *, skill, level, count, note, parent=None):
    history = _decision(out, note)
    if skill not in TRAIN or type(level) is not int or level not in (1, 2):
        raise ValueError("Expected skill A, B or AB and level 1 or 2")
    seed, limit = TRAIN[skill]
    if type(count) is not int or not 1 <= count <= limit:
        raise ValueError(f"Use 1..{limit} training episodes for {skill}")
    if skill == "B":
        if type(parent) is not int or not 1 <= parent <= len(history):
            raise ValueError("B requires --parent NUMBER pointing to an earlier A round")
        if "A" not in history[parent - 1]["dev"]:
            raise ValueError("Parent must have produced an A policy")
        prior = history[parent - 1]["choice"]
        if prior["level"] != level:
            raise ValueError("Parent must be an A round at the same level")
    elif parent is not None:
        raise ValueError("Only B takes --parent")

    number = len(history) + 1
    choice = dict(skill=skill, level=level, count=count, note=note, parent=parent)
    out.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        if parent is not None:
            shutil.copyfile(_round(out, parent) / "A.npz", folder / "A.npz")
        train_path = folder / f"train-{skill}.json"
        try:
            _run(folder, level, (seed, count), "train", "--skill", skill)
        except SystemExit as exc:
            if exc.code != 2 or not train_path.exists() or _read(train_path)["successes"]:
                raise
        report = _read(train_path)
        training = _score(report)
        training.update(training_rows=report["training_rows"], rows_by_phase=report["rows_by_phase"])
        scores = {}
        if training["successes"]:
            for policy in CANDIDATES[skill]:
                _run(folder, level, DEV, "eval", "--policy", policy)
                scores[policy] = _score(_read(folder / f"eval-{policy}.json"))
        result = dict(round=number, choice=choice, train=training, dev=scores)
        _write(folder / "decision.json", result)
        folder.rename(_round(out, number))
    return result


def freeze(out, *, number, policy, note):
    history = _decision(out, note)
    if type(number) is not int or not 1 <= number <= len(history):
        raise ValueError("Select an existing round")
    chosen = history[number - 1]
    if policy == "A" or policy not in chosen["dev"]:
        raise ValueError("Select a complete policy scored in that round")
    selection = dict(number=number, policy=policy, note=note)
    record = dict(version=1, rounds=history, selection=selection)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp) / "data"
        folder.mkdir()
        name = f"{policy}.npz"
        shutil.copyfile(_round(out, number) / name, folder / name)
        _write(folder / "recipe.json", record)
        folder.rename(out / "frozen")
    return selection


def replay(out, recipe):
    if out.exists() and any(out.iterdir()):
        raise ValueError("Replay needs an empty output directory")
    saved = _read(recipe)
    if saved["version"] != 1:
        raise ValueError("Unsupported recipe version")
    for item in saved["rounds"]:
        observed = step(out, **item["choice"])
        if observed != item:
            raise ValueError(f"Different metrics in round {observed['round']}. Inspect {out}.")
    return freeze(out, **saved["selection"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="One directory per session")
    commands = parser.add_subparsers(dest="action", required=True)
    trial = commands.add_parser("step", help="Train once, then score on development scenes")
    trial.add_argument("--skill", choices=TRAIN, required=True, help="A pick, B extend A, AB direct")
    trial.add_argument("--level", type=int, choices=(1, 2), default=1)
    trial.add_argument("--count", type=int, required=True, help="1..24 for A or B, 1..48 for AB")
    trial.add_argument("--parent", type=int, help="Earlier A round, required for B")
    lock = commands.add_parser("freeze", help="Export a selected complete policy and recipe")
    lock.add_argument("--round", dest="number", type=int, required=True)
    lock.add_argument("--policy", choices=("AB", "joint", "mean"), required=True)
    for sub in (trial, lock):
        sub.add_argument("--note", required=True, help="Public decision or objective, one short line")
    commands.add_parser("history", help="Print all choices and development metrics")
    repeat = commands.add_parser("replay", help="Rebuild a recipe and compare metrics")
    repeat.add_argument("recipe", type=Path)
    args = vars(parser.parse_args(argv))
    action = args.pop("action")
    try:
        result = {"step": step, "freeze": freeze, "history": _history, "replay": replay}[action](**args)
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
