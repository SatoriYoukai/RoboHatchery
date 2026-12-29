"""Collection ingestion, compatibility and source-only edge cases."""

import json

import pytest

from catalog.registry import case_plan, load, render, resolve


def test_independent_replays_use_the_pinned_target_and_its_evidence():
    records = load()
    probes = {k: t for k, t in records.items() if t.get("collection") == "probes"}
    assert {"dmc-trajectories", "lerobot-shards", "gym-task-scores",
            "onnx-inference", "menagerie-stepping"} <= probes.keys()
    for name, protocol in probes.items():
        for target, version in protocol["cases"].items():
            item = records[target]
            assert (item["status"], item["version"]) == ("tested", version)
            assert item["evidence"] == protocol["evidence"]
            assert item["verification"] == protocol["verification"]
            plan = case_plan(records, name, target)
            assert plan["order"][-1] == name
            assert set(plan["order"]) & protocol["cases"].keys() == {target}


@pytest.mark.parametrize(("override", "message"), [
    ({"cases": {"trial": "2"}}, "needs trial@2"),
    ({"cases": {"missing": "1"}}, "unknown case"),
    ({"cases": []}, "pin each independent case"),
    ({"requires": ["trial"], "pins": {"trial": "1"}}, "shared dependencies"),
    ({"kind": "task"}, "only tested recipes"),
])
def test_invalid_replay_cases(tmp_path, override, message):
    put(tmp_path, "trials", [
        {"id": "trial", "title": "Trial"},
        {"id": "suite", "kind": "recipe", "title": "Suite", "cases": {"trial": "1"}, **override},
    ], status="tested", verification="stepped", evidence="catalog/collections/trials.json",
        commands=["python -m catalog check"])
    with pytest.raises(ValueError, match=message):
        load(tmp_path)


def test_cyclic_replay_dependency():
    records = load()
    records["dmc-acrobot"].update(requires=["dmc-trajectories"], pins={"dmc-trajectories": "0.2.0"})
    with pytest.raises(ValueError, match="cycle"):
        case_plan(records, "dmc-trajectories", "dmc-acrobot")


def put(folder, name, rows, **defaults):
    path = folder / "catalog/collections"
    path.mkdir(parents=True, exist_ok=True)
    fields = {
        "kind": "task", "version": "1", "maker": "Fixture", "license": "MIT",
        "source": "https://example.org/task", "license_url": "https://example.org/LICENSE",
        "status": "upstream", "verification": "source", "summary": "No local test.",
        "compatibility": ["test-v1"], "requires": [], "commands": [], "artifacts": [], "tags": [],
    }
    body = {"defaults": {**fields, **defaults}, "resources": rows}
    (path / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")


def test_independent_files_shallow_defaults_and_global_order(tmp_path):
    put(tmp_path, "zoo", [{"id": "a", "title": "A", "tags": ["alpha"]}], tags=["default"])
    put(tmp_path, "anatomy", [{"id": "b", "title": "B", "requires": ["a"], "pins": {"a": "1"}}])
    records = load(tmp_path)
    assert records["a"]["collection"] == "zoo"
    assert records["a"]["tags"] == ["alpha"]
    assert resolve(records, ["b"])["order"] == ["a", "b"]
    assert [r["id"] for r in json.loads(render(records))["resources"]] == ["a", "b"]
    put(tmp_path, "duplicate", [{"id": "a", "title": "A again"}])
    with pytest.raises(ValueError, match="duplicate resource id"):
        load(tmp_path)


@pytest.mark.parametrize("override", [
    {"collection": "impersonation"}, {"verification": "approved"},
    {"status": "tested", "evidence": "docs/report.json"}, {"verification": "stepped"},
    {"engine": True}, {"id": "another"}, {"extra": []},
    {"external_artifacts": [{"url": "http://example.org/file", "bytes": 10, "sha256": "0" * 64}]},
    {"external_artifacts": [{"url": "https://example.org/file", "bytes": False, "sha256": "0" * 64}]},
])
def test_reject_bad_defaults(tmp_path, override):
    put(tmp_path, "bad", [{"id": "one", "title": "One"}], **override)
    with pytest.raises(ValueError):
        load(tmp_path)


def test_only_a_declared_engine_dependency_can_skip_control_profiles(tmp_path):
    put(tmp_path, "engines", [{"id": "engine", "title": "Engine", "engine": True,
                               "kind": "simulator", "compatibility": ["physics"]}])
    put(tmp_path, "machines", [
        {"id": "first", "title": "First", "compatibility": ["hand"]},
        {"id": "second", "title": "Second", "compatibility": ["leg"]},
    ], requires=["engine"], pins={"engine": "1"})
    put(tmp_path, "loose", [{"id": "other", "title": "Other"}])
    records = load(tmp_path)
    for pair in [["first", "engine"], ["engine", "first"]]:
        assert resolve(records, pair)["compatibility"] == ["hand"]
    for pair in [["first", "second"], ["engine", "other"]]:
        with pytest.raises(ValueError, match="profile"):
            resolve(records, pair)
    records["first"]["pins"]["engine"] = "2"
    with pytest.raises(ValueError, match="needs engine@2"):
        resolve(records, ["first"])

