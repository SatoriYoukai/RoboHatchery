"""Independent checks for release provenance and Control Suite traces."""
import json
import math
import re

import pytest

from catalog.registry import ROOT
from catalog.upstreams.build import DOMAINS, REPORT, SOURCES, slug


def read(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def cards(family):
    obj = read(f"catalog/collections/ecosystem-{family}.json")
    return [{**obj["defaults"], **row} for row in obj["resources"]]


@pytest.mark.parametrize("family", sorted(SOURCES))
def test_release_evidence(family):
    repo, rev, version, _, license_id = SOURCES[family]
    hashes = read("catalog/upstreams/sources.json")[family]
    base = f"https://github.com/{repo}/blob/{rev}/"
    assert "LICENSE" in hashes
    assert all(re.fullmatch("[0-9a-f]{64}", v) for v in hashes.values())
    for row in cards(family):
        assert row["version"] == version and row["license"] == license_id
        assert row["license_url"] == base + "LICENSE"
        file, anchor = row["source"].split("#")
        assert file.startswith(base) and file[len(base):] in hashes
        assert re.fullmatch("L[1-9][0-9]*", anchor)
        if family != "dmc":
            assert (row["verification"], row["status"]) == ("source", "upstream")
            assert not row["commands"] and not row["artifacts"]
        if family == "lerobot":
            assert file[len(base):].replace("modeling_", "configuration_") in hashes


def test_control_suite_report():
    report = read(REPORT)
    envs = {(r["domain"], r["task"]) for r in report["records"]}
    assert len(report["records"]) == len(envs) == 51
    assert {domain for domain, _ in envs} == set(DOMAINS)
    assert {row["id"] for row in cards("dmc")} == {"dmc-" + slug(d) for d in DOMAINS}
    for r in report["records"]:
        assert r["steps"] == report["requested_steps"] == 32
        assert r["control_dt"] > 0 and math.isfinite(r["return"])
        assert re.fullmatch("[0-9a-f]{64}", r["arrays_sha256"])
        assert {"action", "reward", "last", "discount"} <= r["shapes"].keys()
        assert any(key.startswith("obs_") for key in r["shapes"])
        for key, shape in r["shapes"].items():
            assert shape[0] == r["steps"] + int(key.startswith("obs_"))


def test_control_suite_live_probe():
    pytest.importorskip("dm_control")
    from dm_control import suite
    from examples.control_suite.record import probe

    report = read(REPORT)
    assert {(r["domain"], r["task"]) for r in report["records"]} == set(suite.ALL_TASKS)
    first, a = probe("reacher", "easy", 42, 8)
    second, b = probe("reacher", "easy", 42, 8)
    assert a == b
    assert first["action"].shape == second["action"].shape == (8, 2)
    assert first["obs_position"].shape[0] == 9
