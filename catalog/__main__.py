"""Query, validate and fetch resources from a trusted source checkout."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .payload import fetch
from .registry import KINDS, ROOT, STATUSES, VERIFICATIONS, case_plan, is_link, load, render, require, resolve


def parser():
    p = argparse.ArgumentParser(prog="python -m catalog", description=__doc__)
    sub = p.add_subparsers(dest="op", required=True)
    ls = sub.add_parser("list", help="Find resources by text, type or shared profile")
    ls.add_argument("query", nargs="?", default="", help="Search English or Chinese text, IDs and tags")
    ls.add_argument("--kind", choices=KINDS)
    ls.add_argument("--status", choices=STATUSES)
    ls.add_argument("--collection", metavar="SLUG", help="Limit results to one collection")
    ls.add_argument("--verification", choices=VERIFICATIONS, help="Match an exact recorded verification level")
    ls.add_argument("--with", dest="partner", metavar="ID", help="Check declarations only. See recipes for tested cases")
    recipes = sub.add_parser("recipes", help="Find tested recipes using all given IDs in the same run")
    recipes.add_argument("ids", nargs="+", metavar="ID")
    stats = sub.add_parser("stats", help="Count resources, dependency edges and artifact declarations")
    get = sub.add_parser("show", help="Read one manifest as JSON")
    get.add_argument("id")
    get.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    plan = sub.add_parser("plan", help="Inspect a combination without running it")
    plan.add_argument("ids", nargs="+", metavar="ID")
    plan.add_argument("--case", metavar="ID", help="Inspect one independent case of a single recipe")
    copy = sub.add_parser("fetch", help="Export verified artifacts of a resource and its dependencies")
    copy.add_argument("ids", nargs="+", metavar="ID")
    copy.add_argument("--out", required=True, type=Path)
    copy.add_argument("--remote", action="store_true", help="Allow commit-pinned raw GitHub downloads")
    check = sub.add_parser("check", help="Check all manifests, dependencies and local artifacts offline")
    check.add_argument("--index", action="store_true", help="Also check freshness of docs/catalog.json")
    build = sub.add_parser("build", help="Refresh docs/catalog.json")
    for cmd in (ls, recipes, stats, plan, copy, check, build):
        cmd.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    return p


def matches(records, args):
    if args.partner:
        resolve(records, [args.partner])
    filters = {key: getattr(args, key) for key in ("kind", "status", "verification", "collection")
               if getattr(args, key) is not None}
    query = args.query.casefold()
    for row in records.values():
        if any(row.get(key) != value for key, value in filters.items()):
            continue
        fields = [row[k] for k in ("id", "title", "summary", "maker", "license")] + row["tags"]
        fields.extend(row.get(k, "") for k in ("title_zh", "summary_zh", "collection"))
        if query not in " ".join(fields).casefold():
            continue
        if args.partner:
            try:
                resolve(records, [args.partner, row["id"]])
            except ValueError:
                continue
        yield row


def matching_recipes(records, ids):
    for key in ids:
        require(key in records, f"unknown resource {key!r}")
    wanted = set(ids)
    for row in records.values():
        if row["kind"] != "recipe" or row["status"] != "tested" or not row.get("evidence"):
            continue
        if row.get("cases"):
            # Each case ends in the recipe itself. Never union independent runs.
            matches = [key for key in row["cases"]
                       if wanted.issubset(case_plan(records, row["id"], key)["order"][:-1])]
            if matches:
                yield {**row, "matching_cases": matches}
        elif wanted.issubset(resolve(records, row["requires"])["order"]):
            yield row


def statistics(records):
    artifacts = [a for row in records.values() for a in row["artifacts"]]
    remote = sum("url" in a for a in artifacts)
    recipes = [row for row in records.values() if row["kind"] == "recipe"]
    probes = [row for row in recipes if row.get("cases")]
    counts = {
        "resources": len(records),
        "dependency_edges": sum(len(row["requires"]) for row in records.values()),
        "combination_recipes": len(recipes) - len(probes),
        "probe_recipes": len(probes),
        "independent_cases": sum(len(row["cases"]) for row in probes),
        "artifacts": len(artifacts),
        "local_verified": len(artifacts) - remote,
        "remote_declared": remote,
        "external_declared": sum(len(row.get("external_artifacts", ())) for row in records.values()),
    }
    for field in ("kind", "status", "verification", "collection"):
        groups = Counter(row.get(field, "absent") for row in records.values())
        counts[field] = dict(sorted(groups.items()))
    return counts


def update(root, content, write):
    path = root / "docs" / "catalog.json"
    require(not is_link(path.parent) and not path.is_symlink(), "linked index path")
    if not write:
        require(path.read_text(encoding="utf-8") == content, "stale index, run python -m catalog build")
        return
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        file.write(content.encode("utf-8"))
    temp = Path(file.name)
    try:
        temp.chmod(0o644)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def run(args, root):
    records = load(root)
    if args.op == "show":
        resolve(records, [args.id])
        return records[args.id]
    if args.op == "list":
        items = list(matches(records, args))
        if args.json:
            return items
        return "\n".join(
            f"{r['id']:30} {r['kind']:13} {r['status']:9} verification={r.get('verification', 'absent'):10} "
            f"collection={r.get('collection', 'absent'):16} {r['title']}" for r in items
        )
    if args.op == "recipes":
        items = list(matching_recipes(records, args.ids))
        if args.json:
            return items
        if not items:
            return "No tested recipe depends on all requested IDs."
        lines = ["Tested recipes can include failures. See the evidence for conditions and outcomes."]
        for row in items:
            lines.append(f"{row['id']:30} {row['title']}\n  evidence: {row['evidence']}")
            if "matching_cases" in row:
                cases = row["matching_cases"]
                lines.append(f"  Matching independent cases: {len(cases)}. "
                             f"Inspect one with python -m catalog plan {row['id']} --case {cases[0]}")
        return "\n".join(lines)
    if args.op == "stats":
        counts = statistics(records)
        if args.json:
            return counts
        lines = []
        for key, value in counts.items():
            if isinstance(value, dict):
                value = "  ".join(f"{name}={count}" for name, count in value.items())
            lines.append(f"{key}: {value}")
        return "\n".join(lines)
    if args.op in ("build", "check"):
        if args.op == "build" or args.index:
            update(root, render(records), args.op == "build")
        counts = statistics(records)
        summary = {key: counts[key] for key in ("resources", "local_verified", "remote_declared")}
        if args.op == "build":
            summary["index"] = "docs/catalog.json"
        return summary if args.json else "OK  " + "  ".join(f"{k}={v}" for k, v in summary.items())

    case = args.case if args.op == "plan" else None
    if case is not None:
        require(len(args.ids) == 1, "--case requires exactly one recipe ID")
        graph = case_plan(records, args.ids[0], case)
    else:
        graph = resolve(records, args.ids)
    rows = [records[key] for key in graph["order"]]
    artifacts = [a for row in rows for a in row["artifacts"]]
    if args.op == "fetch":
        require(artifacts, "no data artifacts in this selection, see the source link with show")
        files = fetch(root, artifacts, args.out, args.remote)
        paths = [str(args.out / name) for name in files]
        return paths if args.json else "\n".join(paths)

    commands = (records[case]["commands"] if case is not None
                else [cmd for key in args.ids for cmd in records[key]["commands"]])
    cases = records[args.ids[0]].get("cases") if len(args.ids) == 1 else None
    if args.json:
        plan = {**graph, "resources": rows, "commands": commands}
        if case is not None:
            plan["case"] = case
        elif cases:
            plan["cases"] = cases
        return plan
    lines = ["Declared profiles: " + ", ".join(graph["compatibility"])]
    if case is not None:
        lines.append(f"Selected independent case: {case}")
    elif cases:
        examples = ", ".join(list(cases)[:5])
        lines.append(f"{len(cases)} independent cases. Use --case ID to inspect one. Examples: {examples}")
    if len(args.ids) > 1:
        lines.append("Checked shared profiles, dependency pins and declared interfaces only. "
                     "This does not establish that the combination works.")
    for row in rows:
        lines.append(f"  {row['id']}@{row['version']}  {row['status']}  {row['license']}")
    if artifacts:
        lines.append(f"{len(artifacts)} artifacts, {sum(a['bytes'] for a in artifacts)} bytes")
    if len(args.ids) > 1:
        lines.append("Separate examples by resource. The catalog never combines or executes them.")
        for key in args.ids:
            lines.append(f"  {key}:")
            lines.extend(f"    {cmd}" for cmd in records[key]["commands"] or ["(no example commands)"])
    elif commands:
        lines.extend(["Review before running. These examples are never executed by the catalog.", *commands])
    return "\n".join(lines)


def main(argv=None, root=ROOT):
    args = parser().parse_args(argv)
    try:
        result = run(args, root)
    except (OSError, ValueError, RecursionError) as error:
        print(f"catalog: {error}", file=sys.stderr)
        return 1
    print(result if isinstance(result, str) else json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
