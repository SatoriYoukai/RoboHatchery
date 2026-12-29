"""Check the offline PLUMB-Bench receipt without importing a second MuJoCo build."""

import json
from pathlib import Path

import pytest

from catalog.registry import load, resolve
from examples.upstream_assembly import run


def test_unknown_archive_fails_closed(tmp_path):
    archive = tmp_path / "plumb.zip"
    archive.write_bytes(b"wrong version")
    with pytest.raises(ValueError, match="SHA-256"):
        run.extract(archive, tmp_path / "source")
    assert not (tmp_path / "source").exists()


def test_plumb_profiles_and_evidence():
    records = load()
    plan = resolve(records, ["plumb-replay"])
    assert plan["order"] == ["plumb-mujoco", "plumb-panda", "plumb-shaft", "plumb-clamp",
                             "plumb-plug", "plumb-replay"]
    with pytest.raises(ValueError, match="profile"):
        resolve(records, ["mujoco", "plumb-replay"])
    card = records["plumb-replay"]
    evidence = json.loads((Path(__file__).parents[1] / card["evidence"]).read_text(encoding="utf-8"))
    assert evidence["source"] == card["external_artifacts"][0]["url"] == run.ARCHIVE
    assert card["external_artifacts"][0]["bytes"] == run.ARCHIVE_BYTES
    assert evidence["sha256"] == card["external_artifacts"][0]["sha256"] == run.DIGEST
    assert evidence["commit"] == card["version"] == run.COMMIT
    assert evidence["mujoco"] == records["plumb-mujoco"]["version"] == "3.5.0"
    assert tuple(row["number"] for row in evidence["tasks"]) == run.TASKS
    changed = {"same_physical", "other_nominal", "other_spatial"}
    successes = {"oracle": 0, "replay": 0}
    for row in evidence["tasks"]:
        pair, = row["pairs"]
        assert pair["source"]["success"]
        assert pair["source"] == pair["replay"]["same_nominal"]
        assert pair["seed_b"] == pair["seed_a"] + 500
        assert changed == pair["oracle"].keys() == pair["replay"].keys() - {"same_nominal"}
        for policy in successes:
            successes[policy] += sum(pair[policy][case]["success"] for case in changed)
        for trial in (pair["source"], *pair["replay"].values(), *pair["oracle"].values()):
            reports = trial["goal_reports"]
            assert 0 < trial["steps"] <= row["budget"]
            assert trial["peak_force_n"] >= 0
            assert len(reports) == trial["goals"]
            assert trial["goals_reached"] == sum(r["first_step"] is not None for r in reports)
            assert trial["success"] == all(r["first_step"] and r["holds"] for r in reports)
            for r in reports:
                if r["goal"] == "On" and r["holds"]:
                    assert r["supported"] and not r["held"]
                    assert r["xy_err_mm"] <= r["tol_mm"]
    assert successes == {"oracle": 9, "replay": 1}
