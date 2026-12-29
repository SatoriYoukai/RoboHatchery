"""Offline checks for the learning collection and its bounded probes."""
import hashlib
import json
from pathlib import Path

import pytest

from catalog.registry import load
from examples.learning import probe

REPORT = Path(__file__).resolve().parents[1] / "examples/learning/report.json"


def test_learning_evidence_and_pins():
    cards = {k: v for k, v in load().items() if v.get("collection") == "learning"}
    records = json.loads(REPORT.read_text(encoding="utf-8"))["records"]
    assert cards.keys() == records.keys()
    for name, card in cards.items():
        record = records[name]
        assert card["version"] in card["license_url"]
        if "external_artifacts" in card:
            item, = card["external_artifacts"]
            assert card["version"] in item["url"]
            if card["kind"] == "dataset" and card["verification"] == "loaded":
                shard = record["first_shard"]
                assert 0 < shard["rows"] <= record["frames"]
                assert item["bytes"] <= probe.MAX_BYTES
                assert shard["widths"]["action"] == record["action"][0]
            elif card["kind"] == "weights":
                assert card["verification"] == "source"
                assert item["url"].endswith("/model.safetensors")
                assert record["tensors"] > 0
                for key in card["compatibility"]:
                    if key.startswith("demos-"):
                        assert records[key]["repo"] in record["declared_datasets"]
                        assert records[key]["action"] == record["action"]
        else:
            assert record["change_norm"] > 0
            assert record["obs"][0] == record["continuous_actions"][0] == 1


def test_no_download_outside_scope(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Network connection attempted")
    monkeypatch.setattr(probe, "HTTPSConnection", forbidden)
    item = load()["demos-pusht"]["external_artifacts"][0]
    for bad in (dict(item, bytes=probe.MAX_BYTES+1), dict(item, url="https://example.org/")):
        with pytest.raises(ValueError):
            probe.sample(bad)
    with pytest.raises(ValueError):
        probe.verified(b"truncated", item)


def test_redirect_is_checked_before_connecting(monkeypatch):
    class Response:
        status = 302

        def __init__(self, host, **kwargs):
            assert host == "huggingface.co"

        def request(self, *args, **kwargs):
            pass

        def getresponse(self):
            return self

        def getheader(self, *args):
            return "https://us.aws.cdn.hf.co.example.org/redirect"

        def close(self):
            pass

    monkeypatch.setattr(probe, "HTTPSConnection", Response)
    with pytest.raises(ValueError, match="Unexpected download host"):
        probe.sample(load()["demos-pusht"]["external_artifacts"][0])


def test_header_only(monkeypatch):
    item = load()["policy-diffusion-pusht"]["external_artifacts"][0]
    body = b'{"a":{"data_offsets":[0,4]}}'
    prefix = len(body).to_bytes(8, "little") + body + b"1234"
    monkeypatch.setattr(probe, "_get", lambda *args, **kwargs: prefix)
    digest = hashlib.sha256(body).hexdigest()
    assert probe.header(dict(item, bytes=len(prefix)), digest)["tensors"] == 1
    with pytest.raises(ValueError, match="Unexpected tensor offsets"):
        probe.header(item, digest)


def test_control_columns():
    pa = pytest.importorskip("pyarrow")
    import pyarrow.parquet as pq

    table = pa.table({"observation.state": [[1.0], [1.2]], "action": [[.5], [.3]],
                      "episode_index": [3, 3], "frame_index": [1, 3]})
    out = pa.BufferOutputStream()
    pq.write_table(table, out)
    report = probe.trajectory(out.getvalue().to_pybytes())
    assert report["rows"] == 2 and report["nonconsecutive_frames"] == 1
