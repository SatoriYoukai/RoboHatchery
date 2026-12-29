"""CLI routing, saved examples, and report semantics with a deterministic rollout stub."""

import json
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from robotfoundry.__main__ import main
from robotfoundry.policy import Policy


@pytest.fixture
def calls(monkeypatch):
    calls = []

    def run(seed, level, *, pick=None, place=None, stop_after_pick=False,
            capture=None, label="teacher", fault=None):
        calls.append((seed, level, pick, place, stop_after_pick, fault))
        phases = np.arange(4 if stop_after_pick else 8)
        n = len(phases)
        success = seed % 2 == 0 and fault is None
        info = dict(seed=seed, level=level, success=np.bool_(success),
                    failure="" if success else "failed", label=label)
        arrays = dict(obs=np.zeros((n, 7)), phases=phases,
                      action=np.full((n, 4), seed), extra=np.arange(n))
        return info, arrays

    monkeypatch.setitem(sys.modules, "robotfoundry.sim", SimpleNamespace(run=run))
    return calls


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_collection_and_composition(tmp_path, calls):
    common = ["--out", str(tmp_path), "--count", "2", "--level", "2"]
    assert main(["train", "--skill", "A", *common]) == 0
    assert calls[0] == (100, 2, None, None, True, None)
    assert main(["train", "--skill", "B", "--seed", "124", *common]) == 0
    assert calls[2][2].phases == (0, 1, 2, 3)
    assert calls[2][3:] == (None, False, None)
    report = _read(tmp_path / "train-B.json")
    assert report["training_seeds"] == [124]
    assert report["rows_by_phase"] == {str(p): 1 for p in range(4, 8)}
    for ep in report["episodes"]:
        with np.load(tmp_path / ep["trace"], allow_pickle=False) as trace:
            np.testing.assert_array_equal(trace["extra"], np.arange(8))
            np.testing.assert_array_equal(trace["action"], ep["seed"])
    assert Policy.load(tmp_path / "B.npz").phases == (4, 5, 6, 7)
    assert main(["train", "--skill", "AB", *common]) == 0
    assert calls[-1] == (101, 2, None, None, False, None)
    for name in ("mean", "joint"):
        policy = Policy.load(tmp_path / f"{name}.npz")
        assert policy.mode == name and policy.phases == tuple(range(8))

    # Training the two independent baselines must preserve AB and both of its source heads.
    assert main(["eval", "--policy", "AB", "--traces", *common]) == 0
    pick, place = calls[-1][2:4]
    np.testing.assert_allclose(pick.predict(np.zeros(7), 0), 100)
    np.testing.assert_allclose(place.predict(np.zeros(7), 4), 124)
    report = _read(tmp_path / "eval-AB.json")
    assert report["successes"] == 1 and report["success_rate"] == 0.5
    assert report["failures"] == {"failed": 1}
    assert [e["seed"] for e in report["episodes"]] == [1000, 1001]
    assert all((tmp_path / ep["trace"]).exists() for ep in report["episodes"])

    assert main(["eval", "--policy", "A", "--fault", "open_grip", *common]) == 0
    assert calls[-1][3:] == (None, True, "open_grip")
    assert not (tmp_path / "traces" / "eval-A").exists()


def test_zero_success_preserves_evidence(tmp_path, calls):
    args = ["train", "--out", str(tmp_path), "--count", "1"]
    with pytest.raises(SystemExit, match="2"):
        main([*args, "--skill", "B"])
    assert not calls
    main([*args, "--skill", "A"])
    with pytest.raises(SystemExit, match="2"):
        main([*args, "--skill", "B", "--seed", "125"])
    report = _read(tmp_path / "train-B.json")
    assert report["successes"] == report["training_rows"] == 0
    assert report["training_seeds"] == report["models"] == []
    assert (tmp_path / report["episodes"][0]["trace"]).is_file()
    assert not (tmp_path / "AB.npz").exists()


@pytest.mark.parametrize("args", [
    ["train", "--skill", "B", "--count", "0"],
    ["eval", "--seed", "-1"],
    ["demo", "--gif", "demo.mp4"],
])
def test_invalid_arguments(tmp_path, args):
    with pytest.raises(SystemExit, match="2"):
        main([*args, "--out", str(tmp_path)])
    assert not list(tmp_path.iterdir())


def test_recording_paths_and_cleanup(tmp_path, calls, monkeypatch):
    video, gif = tmp_path / "clip.mp4", tmp_path / "preview.gif"
    outputs = tmp_path / "outputs"
    events = []

    class Recorder:
        def __init__(self, path, *, preview):
            events.append((path, preview))

        def close(self):
            events.append("closed")

    monkeypatch.setitem(sys.modules, "robotfoundry.video", SimpleNamespace(Recorder=Recorder))
    args = ["demo", "--out", str(outputs), "--video", str(video), "--gif", str(gif)]
    assert main(args) == 0
    assert events == [(video, gif), "closed"]
    assert calls == [(1000, 1, None, None, False, None)]
    assert _read(outputs / "demo-teacher.json")["video"] == str(video)

    def interrupted(*args, capture, **kwargs):
        assert isinstance(capture, Recorder)
        raise RuntimeError("rendering stopped")

    monkeypatch.setattr(sys.modules["robotfoundry.sim"], "run", interrupted)
    with pytest.raises(RuntimeError, match="rendering stopped"):
        main(args)
    assert events == [(video, gif), "closed"] * 2


def test_simulator_trace_alignment(tmp_path):
    assert main(["eval", "--out", str(tmp_path), "--level", "1", "--seed", "500",
                 "--policy", "teacher", "--count", "1", "--traces"]) == 0
    report = _read(tmp_path / "eval-teacher.json")
    episode, = report["episodes"]
    with np.load(tmp_path / episode["trace"], allow_pickle=False) as trace:
        assert trace["seed"] == episode["seed"] == 500
        assert trace["policy"] == report["policy"] == "teacher"
        frames = trace["sample_frame"]
        assert len(frames) == len(trace["obs"]) == len(trace["phases"]) > 0
        np.testing.assert_array_equal(trace["action"], trace["ctrl"][frames, :4])
        assert np.all(np.diff(frames) > 0)
        assert trace["time"][-1] == pytest.approx(episode["duration"])
