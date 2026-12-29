"""Offline integrity and dependency checks. No imports from contributed resources."""

from __future__ import annotations

import json
from pathlib import Path
import re
import stat

from .payload import validate_artifact, verify

ROOT = Path(__file__).resolve().parents[1]
KINDS = ("simulator", "robot", "architecture", "weights", "dataset", "task", "benchmark", "recipe")
STATUSES = ("bundled", "tested", "upstream")
LICENSES = (
    "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "CC0-1.0",
    "CC-BY-4.0", "CC-BY-SA-4.0", "GPL-3.0-only", "GPL-3.0-or-later", "LGPL-3.0-only",
    "GPL-2.0-only", "GPL-2.0-or-later", "AGPL-3.0-only", "ODC-By-1.0", "ODbL-1.0",
)
SLUG = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
VERSION = r"[A-Za-z0-9][a-zA-Z0-9._+-]{0,79}"
COMMAND = r"python -m (?:robotfoundry|examples|catalog)(?:\.[a-z0-9_]+)*(?: [A-Za-z0-9_./=-]+)*"
REQUIRED = {
    "id", "kind", "title", "summary", "version", "license", "source", "status", "maker",
    "tags", "compatibility", "requires", "commands", "artifacts",
}
MEDIA = {"preview": r"png|jpg|webp", "video": "mp4"}
OPTIONAL = {"evidence", "license_url", "pins", "interface", "title_zh", "summary_zh", *MEDIA}
INTERFACE = {"observation", "action", "phase", "timing"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, f"duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def is_link(path):
    return path.is_symlink() or (
        getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def local(root: Path, name: str) -> Path:
    """Reject traversal, alternate streams and links including Windows junctions."""
    current = root
    for part in name.split("/"):
        require(re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", part) and not part.endswith("."),
                f"unsafe path {name!r}")
        current = current / part
        require(not is_link(current), f"linked path {current}")
    require(current.is_file() and current.resolve().is_relative_to(root.resolve()),
            f"expected regular file {name}")
    return current


def _text(value, length=128):
    return (isinstance(value, str) and 0 < len(value) <= length and value.isprintable()
            and value.strip() == value)


def _url(value):
    require(_text(value, 1024) and re.fullmatch(r"https://[a-zA-Z0-9.-]+/[a-zA-Z0-9_./+@#~-]*", value),
            "expected a plain HTTPS URL")
    require("." in value.split("/")[2] and ".." not in value, "invalid URL host or path")


def _slug(value):
    return _text(value, 64) and re.fullmatch(SLUG, value)


def validate(row):
    require(isinstance(row, dict), "expected a JSON object")
    require(REQUIRED <= row.keys(), f"missing fields {sorted(REQUIRED - row.keys())}")
    require(not row.keys() - REQUIRED - OPTIONAL, f"unknown fields {sorted(row.keys() - REQUIRED - OPTIONAL)}")
    require(_slug(row["id"]), "invalid id")
    require(row["kind"] in KINDS, "invalid kind")
    require(row["status"] in STATUSES, "invalid status")
    for field in ("title", "summary", "maker"):
        require(_text(row[field], 320 if field == "summary" else 100), f"invalid {field}")
    for field, length in (("title_zh", 100), ("summary_zh", 320)):
        if field in row:
            require(_text(row[field], length), f"invalid {field}")
    for field, formats in MEDIA.items():
        if field in row:
            pattern = rf"docs/media/[A-Za-z0-9][A-Za-z0-9_-]*\.(?:{formats})"
            require(_text(row[field]) and re.fullmatch(pattern, row[field]), f"invalid {field} path")
    require(_text(row["version"]) and re.fullmatch(VERSION, row["version"]), "invalid version")
    _url(row["source"])
    if "license_url" in row:
        _url(row["license_url"])
    require(row["license"] in LICENSES or (
        _text(row["license"]) and re.fullmatch(r"LicenseRef-[A-Za-z0-9.-]+", row["license"])
        and "license_url" in row), "expected an SPDX identifier or documented LicenseRef")
    if row["status"] == "tested":
        require("evidence" in row, "tested records need evidence")
    if "evidence" in row:
        require(_text(row["evidence"]) and row["evidence"].startswith(("catalog/", "docs/", "examples/"))
                and row["evidence"].endswith((".json", ".md")), "invalid evidence path")
    for field in ("tags", "compatibility", "requires", "commands", "artifacts"):
        values = row[field]
        require(isinstance(values, list) and len(values) <= 128, f"expected a small {field} array")
        if field in ("tags", "compatibility", "requires"):
            require(all(_slug(x) for x in values) and len(values) == len(set(values)),
                    f"invalid or duplicated {field}")
    pins = row.get("pins", {})
    require(isinstance(pins, dict) and set(pins) == set(row["requires"])
            and all(_text(x) and re.fullmatch(VERSION, x) for x in pins.values()),
            "pin each required resource to a version")
    require(row["compatibility"], "declare one or more compatibility profiles")
    if "interface" in row:
        spec = row["interface"]
        require(isinstance(spec, dict) and set(spec) == INTERFACE and all(
            _text(v, 240) for v in spec.values()), "invalid interface")
    if row["kind"] == "recipe":
        require(row["requires"], "empty recipe")
    if row["status"] == "upstream":
        require(not row["commands"] and "license_url" in row, "upstream needs license link and no commands")
    for command in row["commands"]:
        require(_text(command, 400) and re.fullmatch(COMMAND, command) and ".." not in command,
                "use a plain example CLI invocation")
    for artifact in row["artifacts"]:
        validate_artifact(artifact)
    if row["kind"] in ("weights", "dataset") and row["status"] != "upstream":
        require(row["artifacts"], "missing weights or dataset payload")


def resolve(records, ids):
    """Resolve a combination, checking version pins, profiles and explicit I/O contracts."""
    order, seen, visiting = [], set(), set()
    profiles = None
    spec = None
    names = set()

    def visit(key):
        nonlocal profiles, spec
        require(key in records, f"unknown resource {key!r}")
        if key in seen:
            return
        require(key not in visiting, f"dependency cycle through {key}")
        visiting.add(key)
        row = records[key]
        for other in row["requires"]:
            visit(other)
            require(records[other]["version"] == row["pins"][other], f"{key} needs {other}@{row['pins'][other]}")
        claimed = set(row["compatibility"])
        profiles = claimed if profiles is None else profiles & claimed
        require(profiles, f"{key} has no shared compatibility profile with {', '.join(order)}")
        if "interface" in row:
            if spec is None:
                spec = row["interface"]
            diff = sorted(k for k in spec if spec[k] != row["interface"][k])
            require(not diff, f"{key} interface mismatch in {', '.join(diff)}")
        for item in row["artifacts"]:
            leaf = item["path"].split("/")[-1].lower()
            require(leaf not in names, f"conflicting artifact name {leaf}")
            names.add(leaf)
        order.append(key)
        visiting.remove(key)
        seen.add(key)

    for resource in ids:
        visit(resource)
    return {"order": order, "compatibility": sorted(profiles or ()), "interface": spec}


def load(root=ROOT):
    folder = root / "catalog" / "resources"
    records = {}
    for path in sorted(folder.glob("*.json")):
        try:
            local(root, f"catalog/resources/{path.name}")
            require(path.stat().st_size <= 64 * 1024, "manifest too large")
            row = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
            validate(row)
            require(path.stem == row["id"] and path.stem not in records, "filename must match a unique id")
            for field in ("evidence", *MEDIA):
                if field in row:
                    local(root, row[field])
            for item in row["artifacts"]:
                if "url" not in item:
                    verify(local(root, item["path"]), item)
            records[path.stem] = row
        except (ValueError, OSError, RecursionError) as error:
            raise ValueError(f"{path.name}: {error}") from error
    require(records, "no catalog resources found")
    for key in records:
        resolve(records, [key])
    return records


def render(records):
    return json.dumps({"schema": 1, "resources": list(records.values())},
                      indent=2, ensure_ascii=False, allow_nan=False) + "\n"
