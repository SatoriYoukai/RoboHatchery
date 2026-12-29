# Phase-conditioned behavioral cloning

The controller supplies an integer phase (0–7), phase progress `t` in [0, 1],
and six scene coordinates in metres. The policy predicts four absolute setpoints
in metres for the gantry and gripper.

| Array | Shape | Row |
| --- | --- | --- |
| `obs` | (N, 7) | source x, source y, destination x, destination y, pickup height, placement height, t |
| `action` | (N, 4) | x, y, z, half the jaw gap |
| `phases` | (N,) | phase ID |

## Fit and combine skills

Split entire scene seeds into training and evaluation sets before selecting
phase rows. In the example, `obs`, `action`, and `phases` contain training data only.

```python
from robotfoundry.policy import Policy

pick = phases < 4
place = ~pick
a = Policy.fit(obs[pick], action[pick], phases[pick])
b = Policy.fit(obs[place], action[place], phases[place])
merged = Policy.merge(a, b)
merged.save("merged.npz")
policy = Policy.load("merged.npz")
joint = Policy.fit(obs, action, phases)
mean = Policy.fit(obs, action, phases, mode="mean")
```

Each phase has its own training statistics and regression weights. Merging
combines disjoint sets of phase parameters into one file. A joint fit on the
same rows should reproduce the merged predictions up to roundoff. Mixing model
modes, overlapping phase IDs, or predicting an untrained phase raises an error.
Use `policy.phases` to inspect coverage.

## What the model learns

For each phase, the model crosses a bias and six standardized coordinates
with the four cubic Bernstein terms in time, giving 28 features. It fits
28 × 4 weights by augmented least squares with an L2 penalty of 1e-12 on the
mean squared vector error objective. Constant coordinates have zero slope.
Every training row counts once, including repeated end-of-phase holds.
The mean baseline returns one fixed four-vector per phase.

The cubic basis matches the smooth teacher's curve family. The model learns
the coefficients, including endpoint values. Inference needs no teacher
waypoints. The phase schedule and scene coordinates remain external inputs.
The model cannot detect slip or recover from a missed grasp on its own.

## Evaluate

Call `policy.predict(obs_1d, phase)` for a single step. For held-out reference
errors, use the same scene and time inputs across all models.

```python
import numpy as np

pred = policy.predict_batch(test_obs, test_phases)
error_mm = (pred - test_action) * 1000
rmse_mm = np.sqrt(np.mean(error_mm**2, axis=0))
max_abs_mm = np.max(np.abs(error_mm), axis=0)
```

Report errors per output and per phase alongside simulated pickup and
placement outcomes. Low setpoint error alone does not establish task success.
Run `python -m pytest tests/test_policy.py` for synthetic regression checks.
