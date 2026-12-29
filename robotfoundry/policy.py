"""Phase-conditioned behavioral cloning for the four gantry setpoints."""

from __future__ import annotations

from typing import NamedTuple

import numpy as np


class _Head(NamedTuple):
    center: np.ndarray
    inv_scale: np.ndarray
    weights: np.ndarray


def _observations(obs):
    x = np.asarray(obs, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 7 or not np.isfinite(x).all():
        raise ValueError("Expected finite observations of shape (n, 7)")
    if np.any((x[:, 6] < 0) | (x[:, 6] > 1)):
        raise ValueError("Phase progress must be in [0, 1]")
    return x


def _phase_ids(phases, n):
    ids = np.asarray(phases)
    if ids.shape != (n,) or ids.dtype.kind not in "iu" or np.any((ids < 0) | (ids > 7)):
        raise ValueError("Expected one integer phase in 0..7 per observation")
    return ids


def _design(x, center, inv_scale):
    """Cross affine scene coordinates with the four cubic Bernstein terms."""
    scene = np.column_stack((np.ones(len(x)), (x[:, :6] - center) * inv_scale))
    t = x[:, 6]
    u = 1.0 - t
    time = np.column_stack((u**3, 3 * u**2 * t, 3 * u * t**2, t**3))
    return (time[:, :, None] * scene[:, None, :]).reshape(len(x), 28)


def _fit_head(x, y, mode):
    if mode == "mean":
        return _Head(np.zeros(6), np.zeros(6), y.mean(axis=0, keepdims=True))

    center = x[:, :6].mean(axis=0)
    scale = x[:, :6].std(axis=0)
    # Constant training coordinates carry no identifiable slope.
    inv_scale = np.divide(1.0, scale, out=np.zeros(6), where=scale > 1e-10)
    design = _design(x, center, inv_scale)
    # Augmented least squares avoids squaring the condition number.
    penalty = np.sqrt(len(x) * 1e-12) * np.eye(design.shape[1])
    lhs = np.vstack((design, penalty))
    rhs = np.vstack((y, np.zeros((len(penalty), 4))))
    weights = np.linalg.lstsq(lhs, rhs, rcond=None)[0]
    return _Head(center, inv_scale, weights)


class Policy:
    """A family of independently fitted regressors indexed by supplied phase."""

    def __init__(self, mode: str, heads: dict[int, _Head]):
        if mode not in ("joint", "mean") or not heads:
            raise ValueError("Expected a joint or mean policy with at least one phase")
        self.mode = mode
        self._heads = heads
        self.phases = tuple(sorted(heads))

    @classmethod
    def fit(cls, obs, action, phases, *, mode="joint") -> Policy:
        """Fit only the supplied phases from paired training rows, in metres."""
        if mode not in ("joint", "mean"):
            raise ValueError("Mode must be 'joint' or 'mean'")
        x = _observations(obs)
        y = np.asarray(action, dtype=np.float64)
        ids = _phase_ids(phases, len(x))
        if not len(x) or y.shape != (len(x), 4) or not np.isfinite(y).all():
            raise ValueError("Expected nonempty finite actions of shape (n, 4)")
        heads = {}
        for phase in np.unique(ids):
            mask = ids == phase
            heads[int(phase)] = _fit_head(x[mask], y[mask], mode)
        return cls(mode, heads)

    @classmethod
    def merge(cls, a: Policy, b: Policy) -> Policy:
        """Combine disjoint phase heads without retraining or parameter averaging."""
        if a.mode != b.mode:
            raise ValueError("Cannot merge different policy modes")
        overlap = a._heads.keys() & b._heads.keys()
        if overlap:
            raise ValueError(f"Overlapping phases: {sorted(overlap)}")
        return cls(a.mode, a._heads | b._heads)

    def _predict(self, x, phase):
        if phase not in self._heads:
            raise ValueError(f"Untrained phase {phase}")
        head = self._heads[phase]
        if self.mode == "mean":
            return np.broadcast_to(head.weights, (len(x), 4)).copy()
        return _design(x, head.center, head.inv_scale) @ head.weights

    def predict(self, obs_1d, phase: int) -> np.ndarray:
        """Predict absolute [x, y, z, half_gap] for one seven-value observation."""
        x = _observations(np.asarray(obs_1d)[None])
        phase_id = _phase_ids([phase], 1)[0]
        return self._predict(x, phase_id)[0]

    def predict_batch(self, obs, phases) -> np.ndarray:
        """Predict a batch in input row order, including interleaved phases."""
        x = _observations(obs)
        ids = _phase_ids(phases, len(x))
        y = np.empty((len(x), 4))
        for phase in np.unique(ids):
            mask = ids == phase
            y[mask] = self._predict(x[mask], phase)
        return y

    def save(self, path) -> None:
        """Write a versioned NumPy archive to the exact path supplied."""
        heads = [self._heads[p] for p in self.phases]
        with open(path, "wb") as file:
            np.savez_compressed(
                file, version=1, mode=self.mode, phases=self.phases,
                center=np.stack([h.center for h in heads]),
                inv_scale=np.stack([h.inv_scale for h in heads]),
                weights=np.stack([h.weights for h in heads]),
            )

    @classmethod
    def load(cls, path) -> Policy:
        """Read numeric parameters without executing pickled Python objects."""
        with np.load(path, allow_pickle=False) as data:
            if data["version"].item() != 1:
                raise ValueError("Unsupported policy version")
            mode = data["mode"].item()
            ids = data["phases"]
            n = ids.size
            _phase_ids(ids, n)
            if len(np.unique(ids)) != n:
                raise ValueError("Duplicate phase in policy archive")
            center, inv_scale, weights = (data[k] for k in _Head._fields)
            if (center.shape != (n, 6) or inv_scale.shape != (n, 6)
                    or weights.shape != (n, 1 if mode == "mean" else 28, 4)
                    or not all(np.isfinite(a).all() for a in (center, inv_scale, weights))):
                raise ValueError("Invalid policy parameters")
            heads = {int(p): _Head(center[i], inv_scale[i], weights[i]) for i, p in enumerate(ids)}
            return cls(mode, heads)
