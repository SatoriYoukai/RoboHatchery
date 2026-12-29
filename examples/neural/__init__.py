"""Neural timing for the RoboHatchery gantry, trained and served in NumPy."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

BUNDLED = Path(__file__).resolve().parents[2] / "catalog/assets/neural/mlp.npz"
WIDTH = 8


def _clock(t, net):
    w, bias, v = net
    hidden = np.tanh((2 * t[:, None] - 1) * w + bias)
    return hidden @ v, hidden


def _design(obs, net):
    z, _ = _clock(obs[:, -1], net)
    scene = np.column_stack((np.ones(len(obs)), obs[:, :6]))
    return np.column_stack((scene, z[:, None] * scene))


@dataclass
class NeuralPolicy:
    """One shared neural clock or two independent clocks routed by skill."""

    nets: np.ndarray
    heads: np.ndarray

    def __post_init__(self):
        if (self.nets.shape not in ((1, 3, WIDTH), (2, 3, WIDTH))
                or self.heads.shape != (8, 14, 4)
                or any(a.dtype.kind != "f" or not np.isfinite(a).all()
                       for a in (self.nets, self.heads))):
            raise ValueError("Invalid neural parameters")

    def predict_batch(self, obs, phases):
        x = np.asarray(obs, dtype=float)
        ids = np.asarray(phases)
        if (x.shape != (len(ids), 7) or ids.ndim != 1 or ids.dtype.kind not in "iu"
                or np.any((ids < 0) | (ids > 7)) or not np.isfinite(x).all()
                or np.any((x[:, -1] < 0) | (x[:, -1] > 1))):
            raise ValueError("Expected finite (N, 7) observations, t in [0,1], phases 0..7")
        out = np.empty((len(x), 4))
        for p in np.unique(ids):
            mask = ids == p
            net = self.nets[-1 if p >= 4 else 0]
            out[mask] = _design(x[mask], net) @ self.heads[p]
        return out

    def predict(self, obs, phase):
        return self.predict_batch([obs], [phase])[0]

    def save(self, path):
        with open(path, "wb") as f:
            np.savez_compressed(f, neural_version=1, nets=self.nets, heads=self.heads)

    @classmethod
    def load(cls, path=BUNDLED):
        with np.load(path, allow_pickle=False) as data:
            if data["neural_version"].item() != 1:
                raise ValueError("Unsupported neural policy version")
            return cls(data["nets"], data["heads"])

