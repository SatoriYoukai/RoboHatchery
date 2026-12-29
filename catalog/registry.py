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
VERIFICATIONS = ("source", "integrity", "loaded", "stepped", "evaluated")
LICENSES = (
    "MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "CC0-1.0", "Zlib",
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
OPTIONAL = {"evidence", "license_url", "pins", "interface", "title_zh", "summary_zh",
            "verification", "external_artifacts", "collection", "engine", "cases", *MEDIA}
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
    if "engine" in row:
        require(row["engine"] is True and row["kind"] == "simulator" and "interface" not in row,
                "only a physics engine may omit dependent control profiles")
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
    if "collection" in row:
        require(_slug(row["collection"]), "invalid collection")
    if "verification" in row:
        level = row["verification"]
        require(level in VERIFICATIONS, "invalid verification level")
        expected = "upstream" if level == "source" else "tested"
        require(row["status"] == expected, f"{level} requires status {expected}")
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
    if "cases" in row:
        cases = row["cases"]
        require(row["kind"] == "recipe" and row["status"] == "tested",
                "only tested recipes may list independent cases")
        require(isinstance(cases, dict) and 0 < len(cases) <= 4096 and all(
            _slug(k) and _text(v) and re.fullmatch(VERSION, v) for k, v in cases.items()),
            "pin each independent case to a version")
        require(not cases.keys() & set(row["requires"]), "cases cannot also be shared dependencies")
    if row["kind"] == "recipe":
        require(row["requires"] or row.get("cases"), "empty recipe")
    if row["status"] == "upstream":
        require(not row["commands"] and "license_url" in row, "upstream needs license link and no commands")
    for command in row["commands"]:
        require(_text(command, 400) and re.fullmatch(COMMAND, command) and ".." not in command,
                "use a plain example CLI invocation")
    for artifact in row["artifacts"]:
        validate_artifact(artifact)
    external = row.get("external_artifacts", [])
    require(isinstance(external, list) and len(external) <= 128, "invalid external_artifacts")
    for item in external:
        require(isinstance(item, dict) and set(item) == {"url", "bytes", "sha256"},
                "external artifacts require url, bytes and sha256")
        _url(item["url"])
        require(type(item["bytes"]) is int and 0 < item["bytes"] < 2**53,
                "invalid external artifact size")
        require(_text(item["sha256"]) and re.fullmatch(r"[0-9a-f]{64}", item["sha256"]),
                "invalid external artifact SHA-256")
    if row["kind"] in ("weights", "dataset") and row["status"] != "upstream":
        require(row["artifacts"] or external, "missing weights or dataset payload")


def resolve(records, ids):
    """Resolve a combination, checking version pins, profiles and explicit I/O contracts."""
    order, seen, visiting = [], set(), set()
    required = set()

    def visit(key):
        require(key in records, f"unknown resource {key!r}")
        if key in seen:
            return
        require(key not in visiting, f"dependency cycle through {key}")
        visiting.add(key)
        row = records[key]
        required.update(row["requires"])
        for other in row["requires"]:
            visit(other)
            require(records[other]["version"] == row["pins"][other], f"{key} needs {other}@{row['pins'][other]}")
        order.append(key)
        visiting.remove(key)
        seen.add(key)

    for resource in ids:
        visit(resource)

    profiles = None
    spec = None
    names = set()
    for key in order:
        row = records[key]
        # Engines used as dependencies have exact version pins above.
        # Their consumers, rather than the engine, define control profiles.
        if not (row.get("engine") and key in required):
            claimed = set(row["compatibility"])
            profiles = claimed if profiles is None else profiles & claimed
            require(profiles, f"no shared compatibility profile for {', '.join(order)}")
        if "interface" in row:
            if spec is None:
                spec = row["interface"]
            diff = sorted(k for k in spec if spec[k] != row["interface"][k])
            require(not diff, f"{key} interface mismatch in {', '.join(diff)}")
        for item in row["artifacts"]:
            leaf = item["path"].split("/")[-1].lower()
            require(leaf not in names, f"conflicting artifact name {leaf}")
            names.add(leaf)
    return {"order": order, "compatibility": sorted(profiles or ()), "interface": spec}


def case_plan(records, recipe_id, case_id):
    """One independently exercised target plus the recipe's shared dependencies."""
    require(recipe_id in records, f"unknown recipe {recipe_id!r}")
    cases = records[recipe_id].get("cases", {})
    require(case_id in cases, f"{case_id} is not an independent case of {recipe_id}")
    require(case_id in records, f"unknown case {case_id!r}")
    target = records[case_id]
    require(target["version"] == cases[case_id], f"{recipe_id} needs {case_id}@{cases[case_id]}")
    require(target["kind"] != "recipe" and target["status"] == "tested" and target["commands"],
            f"{case_id} needs a tested target and a replay command")
    plan = resolve(records, [case_id, recipe_id])
    require(plan["order"][-1] == recipe_id, f"dependency cycle through {recipe_id} and {case_id}")
    return plan


def _read(root, section, path):
    local(root, f"catalog/{section}/{path.name}")
    limit = 64 * 1024 if section == "resources" else 4 * 1024**2
    require(path.stat().st_size <= limit, "manifest too large")
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    require(isinstance(data, dict), "expected a JSON object")
    if section == "resources":
        require(data.get("id") == path.stem, "filename must match a unique id")
        require("collection" not in data, "collection is assigned by the loader")
        yield data
        return

    require(_slug(path.stem), "invalid collection filename")
    require(data.keys() in ({"resources"}, {"defaults", "resources"}), "invalid collection keys")
    defaults, rows = data.get("defaults", {}), data["resources"]
    require(isinstance(defaults, dict) and "id" not in defaults, "invalid collection defaults")
    require(isinstance(rows, list) and 0 < len(rows) <= 4096, "expected a nonempty resource list")
    for i, row in enumerate(rows):
        require(isinstance(row, dict) and "id" in row, f"row {i} needs an id")
        item = {**defaults, **row}
        require("collection" not in item, "collection is assigned by the loader")
        require("verification" in item, f"row {i} needs a verification level")
        item["collection"] = path.stem
        yield item


def _register(root, row, records):
    validate(row)
    key = row["id"]
    require(key not in records, f"duplicate resource id {key}")
    for field in ("evidence", *MEDIA):
        if field in row:
            local(root, row[field])
    for item in row["artifacts"]:
        if "url" not in item:
            verify(local(root, item["path"]), item)
    records[key] = row


def load(root=ROOT):
    records = {}
    for section in ("resources", "collections"):
        folder = root / "catalog" / section
        if folder.exists():
            require(not is_link(folder) and folder.is_dir(), f"unsafe {section} folder")
        for path in sorted(folder.glob("*.json")):
            try:
                for row in _read(root, section, path):
                    try:
                        _register(root, row, records)
                    except (ValueError, OSError) as error:
                        raise ValueError(f"{row.get('id')!r}: {error}") from error
            except (ValueError, OSError, RecursionError) as error:
                raise ValueError(f"{path.name}: {error}") from error
    require(records, "no catalog resources found")
    for key in records:
        resolve(records, [key])
        for target in records[key].get("cases", {}):
            case_plan(records, key, target)
    return dict(sorted(records.items()))


def render(records):
    return json.dumps({"schema": 1, "resources": list(records.values())},
                      indent=2, ensure_ascii=False, allow_nan=False) + "\n"
