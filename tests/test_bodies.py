"""Offline cache tests and opt-in physics checks on already fetched models."""

import hashlib
from io import BytesIO
import os
from pathlib import Path
import re

import pytest

from robotfoundry import bodies


def test_manifest_and_license_notices():
    assert re.fullmatch(r"[0-9a-f]{40}", bodies.REVISION)
    for preset in bodies.PRESETS.values():
        files = bodies._LOCK["files"][preset.folder]
        assert preset.xml in files
        assert all(re.fullmatch(r"[a-f0-9]{64}", value) for value in files.values())
        assert all(re.fullmatch(r"(assets/)?[a-zA-Z0-9_.-]+", name) for name in files)
        notice = Path(__file__).resolve().parents[1] / "docs" / "licenses" / f"{preset.folder}.txt"
        text = notice.read_bytes().replace(b"\r\n", b"\n")
        assert hashlib.sha256(text).hexdigest() == files["LICENSE"]


def test_empty_cache_does_not_use_network(tmp_path, monkeypatch):
    monkeypatch.setattr(bodies, "urlopen", lambda *a, **kw: pytest.fail("Network access"))
    with pytest.raises(FileNotFoundError, match="--fetch"):
        bodies.load_body("g1", cache=tmp_path)
    assert not list(tmp_path.iterdir())


def test_cache_repair_and_rejection(tmp_path, monkeypatch):
    asset = tmp_path / "assets" / "file.stl"
    good = b"verified bytes"
    expected = hashlib.sha256(good).hexdigest()

    def read(fetch=True):
        return bodies._read_asset(asset, "https://example.invalid/file.stl", expected, fetch)

    monkeypatch.setattr(bodies, "urlopen", lambda *a, **kw: BytesIO(good))
    assert read() == good
    asset.write_bytes(b"corrupt cache")
    with pytest.raises(ValueError, match="SHA-256"):
        read(fetch=False)
    monkeypatch.setattr(bodies, "urlopen", lambda *a, **kw: BytesIO(b"corrupt download"))
    with pytest.raises(ValueError, match="SHA-256"):
        read()
    assert asset.read_bytes() == b"corrupt cache"
    monkeypatch.setattr(bodies, "urlopen", lambda *a, **kw: BytesIO(good))
    assert read() == read(fetch=False) == good


@pytest.mark.skipif("ROBOTFOUNDRY_BODY_CACHE" not in os.environ, reason="optional Menagerie cache")
@pytest.mark.parametrize("name,dims,probe,min_travel", [
    ("g1", (50, 49, 43), "right_elbow_joint", 1.7),
    ("allegro", (16, 16, 16), "ffj2", 0.9),
])
def test_physics_with_cached_models(name, dims, probe, min_travel):
    cache = Path(os.environ["ROBOTFOUNDRY_BODY_CACHE"])
    model = bodies.load_body(name, cache=cache)
    assert (model.nq, model.nv, model.nu) == dims
    assert model.neq == 0
    result = bodies.run_demo(name, cache=cache)
    assert result["probe_joint"] == probe
    assert result["max_excursion_rad"] > min_travel
    assert result["seconds"] == 2.5
    assert result["steps"] == 1250
    assert result["frames"] == 0
