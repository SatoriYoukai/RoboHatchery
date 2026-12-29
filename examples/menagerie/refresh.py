"""Build a review bundle of fresh catalog entries without editing the live catalog."""

from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

from robotfoundry.menagerie import MODELS, REVISION, verify


UPSTREAM = "https://github.com/google-deepmind/mujoco_menagerie"
DEFAULTS = {
    "kind": "robot", "maker": "MuJoCo Menagerie", "version": REVISION, "status": "tested",
    "verification": "stepped", "requires": ["mujoco"], "pins": {"mujoco": "3.3.7"},
    "artifacts": [], "evidence": "docs/menagerie.json",
}
TYPES_ZH = {
    "humanoid": "人形机器人", "quadruped": "四足机器人", "biped": "双足机器人",
    "robot-foot": "机器人足部", "dual-arm": "双臂机器人", "mobile-manipulator": "移动操作机器人",
    "drone": "无人机", "arm": "机械臂", "end-effector": "末端执行器", "mobile-base": "移动底盘",
}


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _entry(name, spec, data):
    folder, kind, license_id = spec["folder"], spec["category"], spec["license"]
    controls, seconds = data["nu"], data["seconds"]
    common = {
        "title": spec["title"], "source": f"{UPSTREAM}/tree/{REVISION}/{folder}",
        "license_url": f"{UPSTREAM}/blob/{REVISION}/{folder}/LICENSE",
    }
    record = {
        **data, **common, "model_provider": "Google DeepMind and MuJoCo Menagerie contributors",
        "license_notice": f"docs/licenses/menagerie/{folder}.txt",
        "license_sha256": spec["files"]["LICENSE"],
        "files": len(spec["files"]), "download_bytes": spec["bytes"],
    }
    if license_id == "BSD-3-Clause-Clear":
        license_id = "LicenseRef-BSD-3-Clause-Clear"
    card = {
        "id": name, **common, "license": license_id,
        "tags": ["mujoco", "menagerie", "simulated", kind],
        "compatibility": ["menagerie-" + name.removeprefix("mj-")],
        "commands": [f"python -m robotfoundry.menagerie {name} --fetch"],
        "summary": (
            f"{kind.capitalize().replace('-', ' ')} with {controls} controls. "
            f"Ran {data['steps']} physics steps ({seconds:g} s) from the upstream initial state. "
            "No task or policy evaluated."
        ),
        "summary_zh": (
            f"{TYPES_ZH[kind]}，{controls} 个控制量。从上游初始状态运行 {data['steps']} 个物理步"
            f"（{seconds:g} 秒），未评测任务或策略。"
        ),
    }
    if "license_note" in spec:
        record["license_note"] = spec["license_note"]
        card["summary"] += " " + spec["license_note"]
        card["summary_zh"] += " 上游同时附 Apache 2.0 和 BSD 三条声明，未逐文件说明适用范围。"
    return card, record


def refresh(names, dest, *, cache, fetch=False, preview=False):
    """Emit cards only for successful scenes. Return failures for a nonzero CLI exit."""
    dest.mkdir(parents=True, exist_ok=False)
    resources, records, failures = [], {}, {}
    for name in dict.fromkeys(names):
        spec = MODELS[name]
        png = None
        if preview and spec["license"] in {
            "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "LicenseRef-Apache-BSD-Notices",
        }:
            png = dest / "docs/media" / f"{name}.png"
        try:
            data = verify(name, cache=cache, fetch=fetch, output=png)
            card, record = _entry(name, spec, data)
            notice = dest / record["license_notice"]
            notice.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(cache / REVISION / spec["folder"] / "LICENSE", notice)
            if png:
                card["preview"] = record["preview"] = png.relative_to(dest).as_posix()
                record["preview_sha256"] = sha256(png.read_bytes()).hexdigest()
            resources.append(card)
            records[name] = record
        except (ValueError, OSError, RuntimeError) as exc:
            failures[name] = type(exc).__name__
            print(f"{name} failed. {exc}")
    if resources:
        _write(dest / "catalog/collections/menagerie.json",
               {"defaults": DEFAULTS, "resources": resources})
    _write(dest / "docs/menagerie.json", {
        "revision": REVISION, "verification": "stepped", "records": records, "failures": failures,
    })
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--all", action="store_true", help="Check every scene in the lock")
    parser.add_argument("--out", required=True, type=Path, help="A new directory for the review bundle")
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "robotfoundry")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--preview", action="store_true", help="Render supported initial poses")
    args = parser.parse_args()
    if args.all == bool(args.names) or any(name not in MODELS for name in args.names):
        parser.error("Choose known scene IDs or --all.")
    if args.out.exists():
        parser.error("Use a new output directory.")
    names = MODELS if args.all else args.names
    failures = refresh(names, args.out, cache=args.cache, fetch=args.fetch, preview=args.preview)
    print(f"{len(set(names)) - len(failures)} verified, {len(failures)} failed.")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
