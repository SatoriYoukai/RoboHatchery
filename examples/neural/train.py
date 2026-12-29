"""Full-batch backpropagation with per-trajectory linear coefficients profiled out."""
from __future__ import annotations

import json

import numpy as np

from . import WIDTH, NeuralPolicy, _clock, _design

STEPS = 500


def _raw_rows(root, skill):
    report = json.loads((root / f"train-{skill}.json").read_text(encoding="utf-8"))
    if report["level"] != 2 or report["skill"] != skill or report["fault"]:
        raise ValueError("Expected level 2 training data without injected faults")
    attempts = [ep["seed"] for ep in report["episodes"]]
    if len(set(attempts)) != len(attempts):
        raise ValueError("Duplicate training seed")
    rows = []
    for ep in report["episodes"]:
        if not ep["success"]:
            continue
        seed = ep["seed"]
        with np.load(root / "traces" / f"train-{skill}" / f"{seed}.npz",
                     allow_pickle=False) as d:
            expected = "teacher" if skill == "A" else "A+teacher"
            if (d["level"].item() != 2 or d["seed"].item() != seed or d["fault"].item()
                    or d["policy"].item() != expected):
                raise ValueError("Trace metadata mismatch")
            ids = d["phases"]
            keep = ids < 4 if skill == "A" else ids >= 4
            rows.append(tuple(d[k][keep] for k in ("obs", "action", "phases")))
    if not rows:
        raise ValueError("No successful training episodes")
    obs, action, ids = [np.concatenate(col) for col in zip(*rows)]
    return obs, action, ids, dict(attempts=attempts, successes=len(rows), rows=len(ids))


def read_skill(root, skill):
    """Accept the original training logs or the bundled successful demo tables."""
    if (root / f"train-{skill}.json").is_file():
        obs, action, ids, summary = _raw_rows(root, skill)
    else:
        path = root / ("pick.npz" if skill == "A" else "place.npz")
        with np.load(path, allow_pickle=False) as d:
            obs, action, ids, seeds = (d[k] for k in ("obs", "action", "phases", "seed"))
        if seeds.shape != ids.shape or seeds.dtype.kind not in "iu":
            raise ValueError("Expected a seed per demonstration row")
        used = np.unique(seeds).tolist()
        summary = dict(attempts=used, successes=len(used), rows=len(ids))
    phases = range(4) if skill == "A" else range(4, 8)
    if (ids.ndim != 1 or ids.dtype.kind not in "iu" or set(ids) != set(phases)
            or obs.shape != (len(ids), 7) or action.shape != (len(ids), 4)
            or not np.isfinite(obs).all() or not np.isfinite(action).all()
            or np.any((obs[:, -1] < 0) | (obs[:, -1] > 1))):
        raise ValueError("Invalid training dimensions, phases or values")
    blocks = {}
    for p in phases:
        x, y = obs[ids == p], action[ids == p]
        # Each part has a complete phase, including repeated terminal holds.
        starts = np.flatnonzero(np.diff(x[:, -1], prepend=np.inf) < 0)
        if not len(starts) or len(x) % len(starts):
            raise ValueError("Expected complete phase sequences")
        seq = x.reshape(len(starts), -1, 7)
        t = seq[0, :, -1]
        if (not np.all(seq[:, :, -1] == t) or t[-1] != 1
                or not np.all(seq[:, :, :6] == seq[:, :1, :6])):
            raise ValueError("Inconsistent scene or timing")
        # Columns correspond to distinct (part, action channel) pairs.
        targets = y.reshape(len(starts), len(t), 4).transpose(1, 0, 2).reshape(len(t), -1)
        centered = targets - targets.mean(axis=0)
        blocks[p] = (x, y, t, centered @ centered.T)
    return blocks, summary


def _loss_gradient(net, blocks):
    """Sum squared errors after fitting a separate offset and slope per column."""
    loss = 0.
    grad = np.zeros_like(net)
    for _, _, t, gram in blocks.values():
        z, hidden = _clock(t, net)
        u = z - z.mean()
        norm = u @ u
        if norm < 1e-14:
            raise ValueError("Degenerate timing signal")
        gu = gram @ u
        explained = u @ gu / norm
        loss += np.trace(gram) - explained
        dz = 2 * (explained * u - gu) / norm
        dh = dz[:, None] * net[2] * (1 - hidden**2)
        grad[0] += (2 * t - 1) @ dh
        grad[1] += dh.sum(axis=0)
        grad[2] += dz @ hidden
    return loss, grad


def fit_clock(blocks, init=None, steps=STEPS):
    net = (np.random.default_rng(42).normal(size=(3, WIDTH))
           if init is None else init.copy())
    m, v = np.zeros_like(net), np.zeros_like(net)
    for i in range(1, steps + 1):
        _, grad = _loss_gradient(net, blocks)
        m = .9 * m + .1 * grad
        v = .999 * v + .001 * grad**2
        net -= .01 * (m / (1 - .9**i)) / (np.sqrt(v / (1 - .999**i)) + 1e-8)
    return net


def heads(blocks, net):
    return np.stack([np.linalg.lstsq(_design(x, net), y, rcond=None)[0]
                     for _, (x, y, _, _) in sorted(blocks.items())])


def variants(a, b):
    ab = a | b
    joint = fit_clock(ab)
    yield "joint", NeuralPolicy(joint[None], heads(ab, joint))
    first = fit_clock(a)
    pick = heads(a, first)
    second = fit_clock(b)
    yield "routed", NeuralPolicy(np.stack([first, second]), np.concatenate([pick, heads(b, second)]))
    yield "frozen", NeuralPolicy(first[None], np.concatenate([pick, heads(b, first)]))
    adapted = fit_clock(b, first)
    yield "tail", NeuralPolicy(adapted[None], np.concatenate([pick, heads(b, adapted)]))

    # Re-express the old A heads in the new clock coordinates, without A replay.
    grid = np.linspace(0, 1, 101)
    z_old = _clock(grid, first)[0]
    z_new = _clock(grid, adapted)[0]
    shift, slope = np.linalg.lstsq(np.column_stack([np.ones(len(grid)), z_new]),
                                   z_old, rcond=None)[0]
    corrected = pick.copy()
    corrected[:, :7] += shift * pick[:, 7:]
    corrected[:, 7:] *= slope
    yield "aligned", NeuralPolicy(adapted[None], np.concatenate([corrected, heads(b, adapted)]))

    # Negative control: keep the joint readouts but force z(t) = z(0.5).
    stopped = joint.copy()
    stopped[0] = 0
    yield "stopped", NeuralPolicy(stopped[None], heads(ab, joint))
