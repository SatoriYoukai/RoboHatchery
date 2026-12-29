"""Run the PLUMB-Bench replay probe on CPU. See README.md for the isolated environment."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

COMMIT = "da0f152da1b1da321adb6c48c5244ac048b2b662"
ARCHIVE = f"https://codeload.github.com/Physical-Super-Intelligence/PLUMB_Bench/zip/{COMMIT}"
ARCHIVE_BYTES = 14_522_218
DIGEST = "acb32e8b935d3ddbc629f6bf4b9d7e08a340735ca9310e34c05922af7411bf5c"
TASKS = (1, 151, 155)


def extract(archive, root):
    """Only unpack verified source, model inputs and notices, in a fresh directory."""
    with archive.open("rb") as stream:
        payload = stream.read(ARCHIVE_BYTES + 1)
    if len(payload) != ARCHIVE_BYTES or sha256(payload).hexdigest() != DIGEST:
        raise ValueError(f"Expected {ARCHIVE_BYTES} bytes with PLUMB-Bench SHA-256 {DIGEST}")
    prefix = f"PLUMB_Bench-{COMMIT}/"
    with ZipFile(BytesIO(payload)) as z:
        for name in z.namelist():
            rel = name.removeprefix(prefix)
            if not name.startswith(prefix) or name.endswith("/"):
                continue
            if not (rel in {"LICENSE", "scripts/diagnostic_probes.py", "configs/prompts_augmented.yaml"}
                    or rel.startswith("afford_pro/") and rel.endswith(
                        (".py", ".obj", ".stl", "NOTICE.md", "LICENSE", "_bench.xml"))):
                continue
            path = (root / rel).resolve()
            if not path.is_relative_to(root.resolve()):
                raise ValueError("unexpected archive path")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(z.read(name))


def with_goals(telemetry):
    """Add final predicates without changing control, scoring or force sampling."""
    class GoalTelemetry(telemetry):
        def record(self):
            env = self.env
            reports = []
            for i, goal in enumerate(env.task_spec.goals):
                item = env.goal_report(i)
                item["holds"] = bool(item["holds"])
                item["first_step"] = env.first_true.get(i)
                if item["goal"] == "On":
                    contacts = env.body_contacts(env.body_ids[goal.body])
                    item["supported"] = bool(contacts - env.finger_body_ids - env.robot_body_ids)
                elif item["goal"] == "Closed":
                    item["slider"] = goal.slider
                    item["gap_mm"] = round(float(env.slider_position(goal.slider)) * 1000, 2)
                elif item["goal"] == "Pressed":
                    item["button"] = goal.button
                    item["press_mm"] = round(float(env.button_depth(goal.button)) * 1000, 2)
                reports.append(item)
            return {**super().record(), "goal_reports": reports,
                    "start_fallback": bool(env.start_fallback)}

    return GoalTelemetry


def run(archive, tasks, pairs):
    import mujoco
    import numpy as np

    if mujoco.__version__ != "3.5.0" or np.__version__ != "2.2.6":
        raise RuntimeError("Use the separate PLUMB-Bench environment in README.md")
    if "afford_pro" in sys.modules:
        raise RuntimeError("Run in a fresh interpreter to avoid another afford_pro version")
    with TemporaryDirectory() as directory:
        root = Path(directory)
        extract(archive, root)
        spec = spec_from_file_location("probes", root / "scripts" / "diagnostic_probes.py")
        probes = module_from_spec(spec)
        old_path = sys.path.copy()
        try:
            spec.loader.exec_module(probes)
            probes.Telemetry = with_goals(probes.Telemetry)
            rows = []
            for number in tasks:
                row = probes.replay_task((number, pairs))
                if "error" in row:
                    raise RuntimeError(f"task {number}: {row['error']}")
                row.pop("seconds")
                rows.append(row)
                print(row["task_id"], flush=True)
        finally:
            sys.path[:] = old_path
    return {"source": ARCHIVE, "sha256": DIGEST, "commit": COMMIT, "probe": "replay",
            "python": sys.version.split()[0], "mujoco": mujoco.__version__, "numpy": np.__version__,
            "pairs_per_task": pairs, "tasks": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help=ARCHIVE)
    parser.add_argument("--tasks", type=int, nargs="+", choices=TASKS, default=TASKS)
    parser.add_argument("--pairs", type=int, choices=range(1, 101), default=1, metavar="1..100")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if len(set(args.tasks)) != len(args.tasks):
        parser.error("repeated task numbers")
    if args.out.resolve() == args.archive.resolve():
        parser.error("output and archive must be separate")
    result = run(args.archive, args.tasks, args.pairs)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
