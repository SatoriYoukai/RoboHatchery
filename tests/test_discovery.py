"""Offline discovery distinguishes declarations, tested dependencies and artifacts."""

import json

import pytest

from catalog import __main__ as cli
from catalog.registry import load


def output(capsys, *args, root=cli.ROOT):
    assert cli.main(list(args), root=root) == 0
    return capsys.readouterr().out


def rows(capsys, *args, root=cli.ROOT):
    return {row["id"]: row for row in json.loads(output(capsys, *args, "--json", root=root))}


@pytest.mark.parametrize(("ids", "recipe", "evidence"), [
    (("g1", "g1-policy"), "g1-bridge", "examples/bridge/report.json"),
    (("mujoco", "g1-policy"), "g1-bridge", "examples/bridge/report.json"),
    (("gantry-ab",), "gantry-l2", "catalog/results/gantry-l2.json"),
])
def test_tested_recipes_include_indirect_dependencies(capsys, ids, recipe, evidence):
    found = rows(capsys, "recipes", *ids)
    assert found[recipe]["evidence"] == evidence
    assert all(row["kind"] == "recipe" and row["status"] == "tested" for row in found.values())
    assert evidence in output(capsys, "recipes", *ids)


def test_recipes_require_all_ids_and_evidence(monkeypatch, capsys):
    records = load()
    bridge = records["g1-bridge"]
    records["draft"] = {**bridge, "id": "draft", "status": "bundled"}
    records["other"] = {**records["g1"], "id": "other"}
    monkeypatch.setattr(cli, "load", lambda root: records)
    assert "draft" not in rows(capsys, "recipes", "g1")
    assert "g1-bridge" not in rows(capsys, "recipes", "g1-bridge")
    # 'other' shares G1's profiles and the MuJoCo dependency, but no recipe names it.
    assert not rows(capsys, "recipes", "g1-policy", "other")
    assert cli.main(["recipes", "g1", "no-such-id"]) == 1
    assert "unknown resource" in capsys.readouterr().err


@pytest.fixture
def sample(tmp_path):
    records = load()
    folder = tmp_path / "catalog"
    (folder / "resources").mkdir(parents=True)
    (folder / "collections").mkdir()
    (folder / "sample.json").write_text("{}", encoding="utf-8")
    for key in ("mujoco", "g1", "g1-policy"):
        records[key].pop("verification", None)
        records[key]["evidence"] = "catalog/sample.json"
    (folder / "resources/mujoco.json").write_text(json.dumps(records["mujoco"]), encoding="utf-8")
    external = [{"url": f"https://example.com/{i}", "bytes": 10, "sha256": "0" * 64} for i in (1, 2)]
    body = {**records["g1"], "title_zh": "机器人", "summary_zh": "行走测试", "external_artifacts": external}
    for name, level, row in (("bodies", "stepped", body), ("control", "loaded", records["g1-policy"])):
        data = {"defaults": {"verification": level}, "resources": [row]}
        (folder / f"collections/{name}.json").write_text(json.dumps(data), encoding="utf-8")
    return tmp_path


def test_bilingual_search_with_exact_filters(sample, capsys):
    for query in ("机器人", "行走测试", "uNiTrEe"):
        assert set(rows(capsys, "list", query, "--collection", "bodies", "--verification", "stepped",
                        "--kind", "robot", "--status", "tested", "--with", "g1-policy", root=sample)) == {"g1"}
    assert not rows(capsys, "list", "--collection", "bodies", "--verification", "loaded", root=sample)
    assert not rows(capsys, "list", "--verification", "source", root=sample)
    assert "stepped" in output(capsys, "list", "--collection", "bodies", root=sample)


def test_stats_count_declarations_separately(sample, capsys):
    counts = json.loads(output(capsys, "stats", "--json", root=sample))
    assert counts["resources"] == 3 and counts["dependency_edges"] == 1
    assert counts["kind"] == {"robot": 1, "simulator": 1, "weights": 1}
    assert counts["status"] == {"tested": 3}
    assert counts["verification"] == {"absent": 1, "stepped": 1, "loaded": 1}
    assert counts["collection"] == {"absent": 1, "bodies": 1, "control": 1}
    assert counts["artifacts"] == counts["remote_declared"] == 1
    assert counts["local_verified"] == 0 and counts["external_declared"] == 2
    assert "external_declared" in output(capsys, "stats", root=sample)


def test_plan_keeps_examples_separate(capsys):
    text = output(capsys, "plan", "g1", "g1-policy")
    assert "declared interfaces" in text and "never combines or executes" in text
    assert text.index("  g1:") < text.index("robotfoundry.bodies") < text.index("  g1-policy:")
    assert text.index("  g1-policy:") < text.index("catalog fetch")


@pytest.fixture
def probe(sample):
    records = load(sample)
    folder = sample / "catalog/resources"
    bridge = {**load()["g1-bridge"], "evidence": "catalog/sample.json"}
    protocol = {
        **bridge, "id": "probe", "requires": ["mujoco"],
        "pins": {"mujoco": records["mujoco"]["version"]},
        "cases": {key: records[key]["version"] for key in ("g1", "g1-policy")},
        "commands": ["python -m catalog check"],
    }
    protocol.pop("interface", None)
    for row in (bridge, protocol):
        (folder / f"{row['id']}.json").write_text(json.dumps(row), encoding="utf-8")
    return sample


def test_plan_selects_one_case(probe, capsys):
    default = json.loads(output(capsys, "plan", "probe", "--json", root=probe))
    assert default["order"] == ["mujoco", "probe"]
    assert default["commands"] == ["python -m catalog check"]
    assert default["cases"] == load(probe)["probe"]["cases"]
    text = output(capsys, "plan", "probe", root=probe)
    assert "2 independent cases" in text and "--case ID" in text and "g1-policy" in text
    chosen = json.loads(output(capsys, "plan", "probe", "--case", "g1", "--json", root=probe))
    assert chosen["case"] == "g1" and chosen["order"] == ["mujoco", "g1", "probe"]
    assert chosen["commands"] == load(probe)["g1"]["commands"]
    assert cli.main(["plan", "probe", "g1", "--case", "g1"], root=probe) == 1
    assert cli.main(["plan", "probe", "--case", "mujoco"], root=probe) == 1
    assert cli.main(["plan", "g1-bridge", "--case", "g1"], root=probe) == 1


def test_queries_never_union_independent_cases(probe, capsys):
    matches = rows(capsys, "recipes", "mujoco", "g1", root=probe)
    assert matches["probe"]["matching_cases"] == ["g1"]
    assert set(rows(capsys, "recipes", "g1", "g1-policy", root=probe)) == {"g1-bridge"}
    assert not rows(capsys, "recipes", "probe", root=probe)
    assert "--case g1" in output(capsys, "recipes", "g1", root=probe)
    counts = json.loads(output(capsys, "stats", "--json", root=probe))
    assert counts["combination_recipes"] == counts["probe_recipes"] == 1
    assert counts["independent_cases"] == 2 and counts["dependency_edges"] == 4
