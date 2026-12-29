"""Offline tests for the catalog's opaque file transport."""

import hashlib
from io import BytesIO
import os
from unittest.mock import Mock

import pytest

from catalog import payload


DATA = b"opaque bytes, deliberately not a model"
LOCAL = "catalog/assets/gantry-l2/AB.npz"
COMMIT = "ab" * 20
URL = f"https://raw.githubusercontent.com/user/repo/{COMMIT}/data/AB.npz"
ITEM = {"path": LOCAL, "bytes": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest()}
REMOTE = {**ITEM, "path": "AB.npz", "url": URL}


@pytest.fixture
def source(tmp_path):
    path = tmp_path / LOCAL
    path.parent.mkdir(parents=True)
    path.write_bytes(DATA)
    return path


@pytest.fixture(autouse=True)
def https(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(payload, "HTTPSConnection", factory)
    return factory


@pytest.mark.parametrize("change", [
    {"sha256": None}, {"sha256": "f" * 63}, {"sha256": "A" * 64},
    {"bytes": True}, {"bytes": 0}, {"bytes": 1.5}, {"bytes": payload.MAX_BYTES + 1},
    {"path": None}, {"path": "catalog/assets/../AB.npz"}, {"path": "/catalog/assets/AB.npz"},
    {"path": "assets/AB.npz"}, {"path": "catalog/assets//AB.npz"},
    {"path": "catalog/assets/./AB.npz"}, {"path": r"catalog/assets/a\b.npz"},
    {"path": "catalog/assets/COM1.npz"}, {"path": "catalog/assets/file:ads.npz"},
    {"path": LOCAL + ".py"}, {"path": LOCAL + ".pkl"}, {"url": URL}, {"other": 1},
])
def test_bad_metadata(change):
    with pytest.raises(ValueError):
        payload.validate_artifact({**ITEM, **change})


@pytest.mark.parametrize("url", [
    None, URL.replace("https://", "http://"), URL.replace(".com", ".com.evil.test"),
    URL.replace(".com", ".com@127.0.0.1"), URL.replace(".com", ".com:443"),
    URL.replace(COMMIT, "main"), URL.replace(COMMIT, COMMIT.upper()),
    URL.replace("data/", "../"), URL.replace("data/", "%2e%2e/"),
    URL.replace("AB.npz", "x.npz"), URL + "?x", URL + "#x", URL + "\n",
])
def test_bad_urls(https, tmp_path, url):
    with pytest.raises(ValueError):
        payload.fetch(tmp_path, [{**REMOTE, "url": url}], tmp_path / "out", True)
    https.assert_not_called()


def test_stream_verify_and_repeat_fetch(source, tmp_path, monkeypatch):
    monkeypatch.setattr(payload, "_CHUNK", 3)
    out = tmp_path / "nested" / "out"
    payload.verify(source, ITEM)
    assert payload.fetch(tmp_path, [ITEM], out) == ["AB.npz"]
    copy = out / "AB.npz"
    created = copy.stat().st_mtime_ns
    assert copy.read_bytes() == DATA
    assert payload.fetch(tmp_path, [ITEM], out) == ["AB.npz"]
    assert copy.stat().st_mtime_ns == created
    copy.write_bytes(b"!" * len(DATA))
    with pytest.raises(ValueError, match="SHA-256"):
        payload.fetch(tmp_path, [ITEM], out)
    assert copy.read_bytes() == b"!" * len(DATA)


def test_failed_batch_leaves_no_payloads(source, tmp_path):
    bad = source.with_name("bad.csv")
    bad.write_bytes(DATA[:-1])
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="byte count"):
        payload.fetch(tmp_path, [ITEM, {**ITEM, "path": bad.relative_to(tmp_path).as_posix()}], out)
    assert not list(out.iterdir())
    with pytest.raises(ValueError):
        payload.verify(tmp_path / "missing", ITEM)


def test_preflight_limits_and_collisions(https, tmp_path, monkeypatch):
    out = tmp_path / "out"
    for filename in ("AB.npz", "ab.npz"):
        other = {**ITEM, "path": f"catalog/assets/other/{filename}"}
        with pytest.raises(ValueError, match="duplicate"):
            payload.fetch(tmp_path, [REMOTE, other], out, True)
    monkeypatch.setattr(payload, "MAX_TOTAL", 1)
    with pytest.raises(ValueError, match="batch"):
        payload.fetch(tmp_path, [REMOTE], out, True)
    https.assert_not_called()
    assert not out.exists()


def test_hardlink_rejected(source, tmp_path):
    os.link(source, tmp_path / "other.npz")
    with pytest.raises(ValueError, match="links"):
        payload.verify(source, ITEM)


@pytest.mark.parametrize("link", ["source", "destination", "directory"])
def test_symlinks_or_windows_junctions_rejected(link, source, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    if link == "source":
        source.rename(tmp_path / "other")
        location, target = source, tmp_path / "other"
    elif link == "destination":
        location, target = out / "AB.npz", tmp_path / "missing"
    else:
        location, target = tmp_path / "link", out
        out = location / "child"
    try:
        location.symlink_to(target, target_is_directory=link == "directory")
    except OSError as exc:
        if os.name != "nt" or exc.winerror != 1314:
            raise
        # NTFS junctions are available even without symlink privileges.
        import _winapi
        external = tmp_path / "external"
        external.mkdir()
        _winapi.CreateJunction(str(external), str(location))
    assert payload._linked(location.lstat())
    with pytest.raises(ValueError):
        payload.fetch(tmp_path, [ITEM], out)
    assert not (tmp_path / "missing").exists()
    assert not (tmp_path / "out" / "child").exists()
    assert not (tmp_path / "external" / "child").exists()


def _response(https, data, status=200):
    response = BytesIO(data)
    response.status = status
    response.length = None  # Also bound replies without a Content-Length.
    https.return_value.getresponse.return_value = response
    return response


def test_network_requires_opt_in_and_cache_is_verified(https, tmp_path):
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="--remote"):
        payload.fetch(tmp_path, [REMOTE], out, False)
    https.assert_not_called()
    _response(https, DATA)
    assert payload.fetch(tmp_path, [REMOTE], out, True) == ["AB.npz"]
    assert (out / "AB.npz").read_bytes() == DATA
    assert payload.fetch(tmp_path, [REMOTE], out, False) == ["AB.npz"]
    https.assert_called_once_with("raw.githubusercontent.com", timeout=30)
    https.return_value.request.assert_called_once_with("GET", f"/user/repo/{COMMIT}/data/AB.npz")
    https.return_value.close.assert_called_once_with()


@pytest.mark.parametrize("status,data", [
    (302, DATA), (307, DATA), (206, DATA), (404, b""), (200, DATA[:-1]),
    (200, DATA + b"x"), (200, b"!" * len(DATA)),
])
def test_http_rejections(https, tmp_path, status, data):
    out = tmp_path / "out"
    reply = _response(https, data, status)
    with pytest.raises(ValueError):
        payload.fetch(tmp_path, [REMOTE], out, True)
    assert reply.closed
    assert https.return_value.request.call_count == 1
    assert not list(out.iterdir())
