"""Query, validate and fetch resources from a trusted source checkout."""

import argparse
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from .payload import fetch
from .registry import KINDS, ROOT, STATUSES, is_link, load, render, require, resolve


def parser():
    p = argparse.ArgumentParser(prog="python -m catalog", description=__doc__)
    sub = p.add_subparsers(dest="op", required=True)
    ls = sub.add_parser("list", help="Find resources by text, type or shared profile")
    ls.add_argument("query", nargs="?", default="")
    ls.add_argument("--kind", choices=KINDS)
    ls.add_argument("--status", choices=STATUSES)
    ls.add_argument("--with", dest="partner", metavar="ID", help="Check profile and dependency constraints")
    get = sub.add_parser("show", help="Read one manifest as JSON")
    get.add_argument("id")
    get.add_argument("--json", action="store_true", help=argparse.SUPPRESS)
    plan = sub.add_parser("plan", help="Inspect a combination without running it")
    plan.add_argument("ids", nargs="+", metavar="ID")
    copy = sub.add_parser("fetch", help="Export verified artifacts of a resource and its dependencies")
    copy.add_argument("ids", nargs="+", metavar="ID")
    copy.add_argument("--out", required=True, type=Path)
    copy.add_argument("--remote", action="store_true", help="Allow commit-pinned raw GitHub downloads")
    check = sub.add_parser("check", help="Check all manifests, dependencies and local artifacts offline")
    check.add_argument("--index", action="store_true", help="Also check freshness of docs/catalog.json")
    build = sub.add_parser("build", help="Refresh docs/catalog.json")
    for cmd in (ls, plan, copy, check, build):
        cmd.add_argument("--json", action="store_true", help="Print machine-readable JSON")
    return p


def matches(records, args):
    if args.partner:
        resolve(records, [args.partner])
    for row in records.values():
        if args.kind and row["kind"] != args.kind or args.status and row["status"] != args.status:
            continue
        fields = [row[k] for k in ("id", "title", "summary", "maker", "license")] + row["tags"]
        if args.query.casefold() not in " ".join(fields).casefold():
            continue
        if args.partner:
            try:
                resolve(records, [args.partner, row["id"]])
            except ValueError:
                continue
        yield row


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
        return "\n".join(f"{r['id']:30} {r['kind']:13} {r['status']:9} {r['title']}" for r in items)
    if args.op in ("build", "check"):
        if args.op == "build" or args.index:
            update(root, render(records), args.op == "build")
        artifacts = [a for row in records.values() for a in row["artifacts"]]
        summary = {"resources": len(records), "local_verified": sum("url" not in a for a in artifacts),
                   "remote_declared": sum("url" in a for a in artifacts)}
        if args.op == "build":
            summary["index"] = "docs/catalog.json"
        return summary if args.json else "OK  " + "  ".join(f"{k}={v}" for k, v in summary.items())

    graph = resolve(records, args.ids)
    rows = [records[key] for key in graph["order"]]
    artifacts = [a for row in rows for a in row["artifacts"]]
    if args.op == "fetch":
        require(artifacts, "no data artifacts in this selection, see the source link with show")
        files = fetch(root, artifacts, args.out, args.remote)
        paths = [str(args.out / name) for name in files]
        return paths if args.json else "\n".join(paths)

    commands = [cmd for key in args.ids for cmd in records[key]["commands"]]
    if args.json:
        return {**graph, "resources": rows, "commands": commands}
    lines = ["Declared profiles: " + ", ".join(graph["compatibility"])]
    for row in rows:
        lines.append(f"  {row['id']}@{row['version']}  {row['status']}  {row['license']}")
    if artifacts:
        lines.append(f"{len(artifacts)} artifacts, {sum(a['bytes'] for a in artifacts)} bytes")
    if commands:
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
