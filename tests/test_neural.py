"""Offline tests for the contributed neural timing model."""
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from examples.neural import BUNDLED, WIDTH, NeuralPolicy
from examples.neural.train import _loss_gradient, fit_clock, read_skill
from robotfoundry import sim


def test_packaged_weights_control_the_assembly(monkeypatch):
    def forbidden(*args):
        pytest.fail("Teacher called during learned rollout")

    monkeypatch.setattr(sim, "_teacher", forbidden)
    model = NeuralPolicy.load()
    report = json.loads((Path(__file__).resolve().parents[1] / "examples/neural/report.json")
                        .read_text(encoding="utf-8"))
    assert hashlib.sha256(BUNDLED.read_bytes()).hexdigest() == report["models"]["joint"]["sha256"]
    outcome, _ = sim.run(500, 2, pick=model, place=model)
    assert outcome["success"]
    model.nets[:, 0] = 0
    outcome, _ = sim.run(500, 2, pick=model, place=model)
    assert not outcome["success"]


def test_clock_gradient_and_training():
    rng = np.random.default_rng(2)
    net = rng.normal(size=(3, WIDTH))
    direction = rng.normal(size=net.shape)
    t = np.linspace(0, 1, 30)
    u = t**2 - np.mean(t**2)
    blocks = {0: (None, None, t, np.outer(u, u))}
    loss, grad = _loss_gradient(net, blocks)
    h = 1e-6
    numeric = (_loss_gradient(net + h * direction, blocks)[0]
               - _loss_gradient(net - h * direction, blocks)[0]) / (2 * h)
    np.testing.assert_allclose(np.sum(grad * direction), numeric, atol=1e-7)
    assert _loss_gradient(fit_clock(blocks, net), blocks)[0] < loss


def test_roundtrip_and_validation(tmp_path):
    model = NeuralPolicy.load()
    obs = np.zeros((8, 7))
    obs[:, -1] = np.linspace(0, 1, 8)
    phases = np.array([7, 2, 4, 1, 3, 5, 0, 6])
    path = tmp_path / "copy.npz"
    model.save(path)
    restored = NeuralPolicy.load(path)
    np.testing.assert_allclose(restored.predict_batch(obs, phases),
                               [model.predict(x, p) for x, p in zip(obs, phases)])
    with pytest.raises(ValueError):
        restored.predict(obs[0], 8)
    np.savez(path, neural_version=1, nets=model.nets, heads=np.full_like(model.heads, np.nan))
    with pytest.raises(ValueError):
        NeuralPolicy.load(path)


def test_tail_loader_excludes_pick(tmp_path):
    outcome, trace = sim.run(124, 2, pick=NeuralPolicy.load(), label="A+teacher")
    assert outcome["success"]
    folder = tmp_path / "traces/train-B"
    folder.mkdir(parents=True)
    np.savez(folder / "124.npz", **trace)
    (tmp_path / "train-B.json").write_text(json.dumps(dict(
        level=2, skill="B", fault=None, episodes=[dict(seed=124, success=True)])))
    blocks, summary = read_skill(tmp_path, "B")
    assert set(blocks) == set(range(4, 8))
    assert summary["rows"] == np.sum(trace["phases"] >= 4)


def test_bundled_demonstrations_retrain_joint():
    from examples.neural.train import variants

    data = BUNDLED.parent.parent / "gantry-l2"
    a, a_info = read_skill(data, "A")
    b, b_info = read_skill(data, "B")
    assert (a_info["rows"], b_info["rows"]) == (3072, 6432)
    name, retrained = next(variants(a, b))
    assert name == "joint"
    x, _, _, _ = b[4]
    phases = np.full(len(x), 4)
    np.testing.assert_allclose(retrained.predict_batch(x, phases),
                               NeuralPolicy.load().predict_batch(x, phases), atol=1e-7)
