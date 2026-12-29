"""Collect, fit, evaluate and record RoboHatchery policies."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from .policy import Policy
from .sim import FAULTS

_POLICIES = ("teacher", "A", "AB", "joint", "mean")
_OVERWRITE = "Existing files with matching names will be overwritten."


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m robotfoundry", description="RoboHatchery experiments.", epilog=_OVERWRITE,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("train", "Collect demonstrations and fit policies."),
        ("eval", "Evaluate a policy on consecutive seeds."),
        ("demo", "Record one episode as a video."),
    ):
        cmd = commands.add_parser(name, help=description, description=description, epilog=_OVERWRITE)
        cmd.add_argument("--out", type=Path, default=Path("runs/demo"),
                         help="Directory for policies, reports and traces (default runs/demo).")
        cmd.add_argument("--level", type=int, choices=(1, 2), default=1, help="Task level (default 1).")
        seed = 100 if name == "train" else 1000
        cmd.add_argument("--seed", type=int, default=seed, help=f"First scene seed (default {seed}).")
        if name != "demo":
            cmd.add_argument("--count", type=int, default=12, help="Number of episodes (default 12).")
        if name == "train":
            cmd.add_argument("--skill", required=True, choices=("A", "B", "AB"),
                             help="A fits pick. B uses A.npz to fit place and assemble AB. "
                                  "AB fits the joint and mean baselines from teacher episodes.")
        else:
            cmd.add_argument("--policy", choices=_POLICIES, default="teacher",
                             help="A stops after the first pick. Other policies run the full task "
                                  "(default teacher).")
            cmd.add_argument("--fault", choices=FAULTS,
                             help="Inject one simulator fault. skip_controller requires level 2.")
        if name == "eval":
            cmd.add_argument("--traces", action="store_true", help="Save each rollout as a compressed NPZ.")
        if name == "demo":
            cmd.add_argument("--video", type=Path, default=Path("demo.mp4"),
                             help="MP4 file relative to the working directory (default demo.mp4).")
            cmd.add_argument("--gif", type=Path, help="Optional GIF destination.")
    return parser


def _load(out: Path, policy: str) -> Policy:
    path = out / f"{policy}.npz"
    if not path.is_file():
        skill = {"A": "A", "AB": "B", "mean": "AB", "joint": "AB"}[policy]
        raise ValueError(f"Missing {path}. Run train --skill {skill} in this output directory first.")
    return Policy.load(path)


def _controllers(out: Path, policy: str) -> dict:
    if policy == "teacher":
        return {}
    model = _load(out, policy)
    if policy == "A":
        return {"pick": model, "stop_after_pick": True}
    return {"pick": model, "place": model}


def _numpy_json(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"Unsupported report value of type {type(value).__name__}")


def _write_report(path: Path, report: dict) -> None:
    path.write_text(json.dumps(report, indent=2, default=_numpy_json, allow_nan=False) + "\n",
                    encoding="utf-8")
    summary = {k: v for k, v in report.items() if k not in ("episodes", "training_seeds")}
    print(json.dumps({"report": str(path), **summary}, default=_numpy_json, allow_nan=False))


def _fit(skill: str, data: tuple, pick: Policy | None) -> dict[str, Policy]:
    model = Policy.fit(*data)
    if skill == "A":
        return {"A": model}
    if skill == "B":
        return {"B": model, "AB": Policy.merge(pick, model)}
    return {"joint": model, "mean": Policy.fit(*data, mode="mean")}


def _batch(args: argparse.Namespace) -> None:
    from .sim import run

    training = args.command == "train"
    name = args.skill if training else args.policy
    stem = f"{args.command}-{name}"
    report_path = args.out / f"{stem}.json"
    trace_dir = args.out / "traces" / stem
    save_traces = training or args.traces
    if training:
        controllers = {"stop_after_pick": name == "A"}
        label = "teacher"
        if name == "B":
            controllers["pick"] = _load(args.out, "A")
            label = "A+teacher"
        wanted = {"A": range(4), "B": range(4, 8), "AB": range(8)}[name]
    else:
        controllers = _controllers(args.out, name)
        label = name
    if save_traces:
        trace_dir.mkdir(parents=True, exist_ok=True)

    episodes, examples, training_seeds = [], [], []
    for seed in range(args.seed, args.seed + args.count):
        episode, arrays = run(seed, args.level, **controllers, label=label,
                              fault=None if training else args.fault)
        if save_traces:
            trace = trace_dir / f"{seed}.npz"
            np.savez_compressed(trace, allow_pickle=False, **arrays)
            episode["trace"] = trace.relative_to(args.out).as_posix()
        episodes.append(episode)
        if training and episode["success"]:
            rows = np.isin(arrays["phases"], wanted)
            examples.append(tuple(arrays[k][rows] for k in ("obs", "action", "phases")))
            training_seeds.append(seed)

    failures = Counter(ep["failure"] or "unknown" for ep in episodes if not ep["success"])
    successes = args.count - sum(failures.values())
    report = {
        "level": args.level, "seed": args.seed, "count": args.count,
        "skill" if training else "policy": name, "fault": None if training else args.fault,
        "successes": successes, "success_rate": successes / args.count,
        "failures": dict(failures), "episodes": episodes,
    }
    if training:
        data = tuple(np.concatenate(column) for column in zip(*examples))
        counts = Counter(map(int, data[2])) if data else Counter()
        report.update(training_seeds=training_seeds, training_rows=sum(counts.values()),
                      rows_by_phase=dict(counts), models=[])
        missing = sorted(set(wanted) - counts.keys())
        if missing:
            _write_report(report_path, report)
            raise ValueError(f"No successful training examples for phases {missing}. "
                             "No policies written. See the report for details.")
        models = _fit(name, data, controllers.get("pick"))
        for key, model in models.items():
            model.save(args.out / f"{key}.npz")
            report["models"].append(f"{key}.npz")
    _write_report(report_path, report)


def _demo(args: argparse.Namespace) -> None:
    from .sim import run
    try:
        from .video import Recorder
    except ModuleNotFoundError as exc:
        if exc.name not in {"PIL", "imageio_ffmpeg"}:
            raise
        raise ValueError('Install recording support with python -m pip install -e ".[video]"') from exc

    controllers = _controllers(args.out, args.policy)
    recorder = Recorder(args.video, preview=args.gif)
    try:
        episode, _ = run(args.seed, args.level, **controllers, label=args.policy,
                         fault=args.fault, capture=recorder)
    finally:
        recorder.close()
    _write_report(args.out / f"demo-{args.policy}.json", {
        **episode, "policy": args.policy, "fault": args.fault, "video": str(args.video),
        "gif": str(args.gif) if args.gif else None,
    })


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.seed < 0:
        parser.error("--seed must be nonnegative")
    if args.command != "demo" and args.count < 1:
        parser.error("--count must be positive")
    if args.command == "demo":
        if args.video.suffix.lower() != ".mp4":
            parser.error("--video must end in .mp4")
        if args.gif and args.gif.suffix.lower() != ".gif":
            parser.error("--gif must end in .gif")
    try:
        args.out.mkdir(parents=True, exist_ok=True)
        if args.command == "demo":
            _demo(args)
        else:
            _batch(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
