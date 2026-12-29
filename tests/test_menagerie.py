"""Offline collection checks and optional replay against a populated model cache."""

from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct

import pytest

from robotfoundry import menagerie


ROOT = Path(__file__).resolve().parents[1]
REPORT = json.loads((ROOT / "docs/menagerie.json").read_text(encoding="utf-8"))
COLLECTION = json.loads((ROOT / "catalog/collections/menagerie.json").read_text(encoding="utf-8"))


def test_cards_match_pinned_scenes_and_records():
    models = menagerie.MODELS
    assert REPORT["revision"] == menagerie.REVISION
    assert re.fullmatch("[0-9a-f]{40}", menagerie.REVISION)
    assert set(REPORT["records"]) == set(models)
    assert len(COLLECTION["resources"]) == len(models)
    assert {r["id"] for r in COLLECTION["resources"]} == set(models)
    assert not {"unitree_g1", "wonik_allegro"} & {s["folder"] for s in models.values()}
    for row in COLLECTION["resources"]:
        card = {**COLLECTION["defaults"], **row}
        key = card["id"]
        spec = models[key]
        record = REPORT["records"][key]
        assert card["verification"] == "stepped"
        assert card["version"] == record["revision"] == menagerie.REVISION
        assert record["scene"] == spec["scene"]
        assert record["license"] == spec["license"]
        expected = spec["license"]
        if expected == "BSD-3-Clause-Clear":
            expected = "LicenseRef-BSD-3-Clause-Clear"
        assert card["license"] == expected
        assert record["license_url"] == card["license_url"]
        assert record["files"] == len(spec["files"])
        assert record["steps"] == menagerie.STEPS and record["warnings"] == 0
        assert record["seconds"] > 0 and record["nv"] > 0
        assert card["commands"] == [f"python -m robotfoundry.menagerie {key} --fetch"]
        assert re.fullmatch("[a-z0-9_]+", spec["folder"])
        assert spec["scene"] in spec["files"]
        for filename, digest in spec["files"].items():
            assert all(re.fullmatch("[A-Za-z0-9_][A-Za-z0-9_.+,-]*", part)
                       for part in filename.split("/"))
            assert re.fullmatch("[0-9a-f]{64}", digest)
        notice = (ROOT / record["license_notice"]).read_bytes().replace(b"\r\n", b"\n")
        # Git can normalize line endings in the bundled text notices.
        assert spec["files"]["LICENSE"] == record["license_sha256"] in {
            sha256(notice).hexdigest(), sha256(notice.replace(b"\n", b"\r\n")).hexdigest()
        }
        assert record.get("preview") == card.get("preview")
        if "preview" in card:
            png = (ROOT / card["preview"]).read_bytes()
            assert sha256(png).hexdigest() == record["preview_sha256"]
            assert struct.unpack(">II", png[16:24]) == (640, 480)


def test_no_fetch_without_permission(tmp_path, monkeypatch):
    monkeypatch.setattr("robotfoundry.bodies.urlopen", lambda *a, **kw: pytest.fail("network"))
    with pytest.raises(FileNotFoundError, match="--fetch"):
        menagerie.load_scene("mj-bitcraze-crazyflie-2", cache=tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif("ROBOTFOUNDRY_MENAGERIE_CACHE" not in os.environ, reason="optional cache")
def test_cached_physics():
    cache = Path(os.environ["ROBOTFOUNDRY_MENAGERIE_CACHE"])
    for name, reference in REPORT["records"].items():
        observed = menagerie.verify(name, cache=cache)
        for key in ("id", "revision", "nq", "nv", "nu", "steps", "seconds", "warnings"):
            assert observed[key] == reference[key], (name, key)


def test_refresh_includes_only_passed_scenes(tmp_path, monkeypatch):
    from examples.menagerie import refresh

    cache = tmp_path / "cache"
    passed, failed = "mj-ufactory-lite6", "mj-unitree-h1"
    source = ROOT / REPORT["records"][passed]["license_notice"]
    target = cache / menagerie.REVISION / menagerie.MODELS[passed]["folder"] / "LICENSE"
    target.parent.mkdir(parents=True)
    target.write_bytes(source.read_bytes())

    def replay(name, **_):
        if name == failed:
            raise RuntimeError("simulated verification failure")
        return dict(REPORT["records"][name])

    monkeypatch.setattr(refresh, "verify", replay)
    dest = tmp_path / "new"
    assert refresh.refresh([passed, failed], dest, cache=cache) == {failed: "RuntimeError"}
    sample = json.loads((dest / "catalog/collections/menagerie.json").read_text(encoding="utf-8"))
    assert sample["defaults"] == COLLECTION["defaults"]
    assert sample["defaults"]["pins"] == {"mujoco": "3.3.7"}
    assert [card["id"] for card in sample["resources"]] == [passed]
    assert not any(p.suffix.lower() in {".xml", ".obj", ".stl"} for p in dest.rglob("*"))


def test_mixed_notices_survive_card_regeneration():
    from examples.menagerie.refresh import _entry

    mixed = set()
    for row in COLLECTION["resources"]:
        key = row["id"]
        spec = menagerie.MODELS[key]
        report = REPORT["records"][key]
        text = " ".join((ROOT / report["license_notice"]).read_text(encoding="utf-8").split())
        if "Apache License Version 2.0" in text and "Redistribution and use" in text:
            mixed.add(key)
            assert row["license"] == "LicenseRef-Apache-BSD-Notices"
            assert spec["license_note"] == report["license_note"]
            assert spec["license_note"] in row["summary"]
        card, _ = _entry(key, spec, report)
        assert card == {k: v for k, v in row.items() if k != "preview"}
    assert mixed == {"mj-flexiv-rizon4", "mj-franka-fr3", "mj-franka-fr3-duo", "mj-franka-fr3-v2"}
