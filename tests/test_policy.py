"""Policy checks on synthetic data independent of the simulator and teacher."""

import numpy as np
import pytest

from robotfoundry.policy import Policy


def _examples(seed, count, *, held_out=False):
    """Use different layouts and interior times for training and evaluation."""
    rng = np.random.default_rng(seed)
    layouts = rng.uniform(-0.1, 0.1, (count, 6))
    times = [0, 0.07, 0.44, 0.91, 1] if held_out else [0, 0.2, 0.5, 0.7, 1, 1, 1]
    i, phase, t = np.meshgrid(np.arange(count), np.arange(8), times, indexing="ij")
    phase, t = phase.ravel(), t.ravel()
    scene = layouts[i.ravel()]
    sx, sy, dx, dy, base, seat = scene.T
    action = np.column_stack((
        sx * (1 - t) + dx * t + phase * 0.01,
        sy + t**2 * (dy - sy) + t * phase * 0.002,
        base + (seat - base) * t**3,
        0.04 - t * (1 - t) * (0.02 + 0.001 * phase),
    ))
    order = rng.permutation(len(t))
    return np.column_stack((scene, t))[order], action[order], phase[order]


def test_generalization_and_merge_on_held_out_layouts(tmp_path):
    obs, action, phases = _examples(19, 16)
    x, y, ids = _examples(80, 5, held_out=True)
    joint = Policy.fit(obs, action, phases)
    mask = phases < 4
    a = Policy.fit(obs[mask], action[mask], phases[mask])
    b = Policy.fit(obs[~mask], action[~mask], phases[~mask])
    assert a.phases == (0, 1, 2, 3)
    assert b.phases == (4, 5, 6, 7)
    with pytest.raises(ValueError, match="Untrained"):
        a.predict(x[0], 4)
    with pytest.raises(ValueError, match="Untrained"):
        b.predict(x[0], 0)
    merged = Policy.merge(b, a)
    assert merged.phases == tuple(range(8))
    prediction = merged.predict_batch(x, ids)
    np.testing.assert_allclose(prediction, y, atol=1e-8, rtol=0)
    np.testing.assert_allclose(prediction, joint.predict_batch(x, ids), atol=1e-14, rtol=0)
    for row, phase, expected in zip(x, ids, prediction):
        np.testing.assert_allclose(merged.predict(row, phase), expected, atol=1e-14, rtol=0)
    path = tmp_path / "merged.policy"
    merged.save(path)
    restored = Policy.load(path)
    assert restored.mode == "joint"
    np.testing.assert_array_equal(restored.predict_batch(x, ids), prediction)


def test_mean_is_a_fixed_per_phase_training_average(tmp_path):
    obs, action, phases = _examples(42, 10)
    policy = Policy.fit(obs, action, phases, mode="mean")
    path = tmp_path / "mean.npz"
    policy.save(path)
    policy = Policy.load(path)
    x, y, ids = _examples(43, 3, held_out=True)
    prediction = policy.predict_batch(x, ids)
    means = np.array([action[phases == phase].mean(axis=0) for phase in range(8)])
    np.testing.assert_array_equal(prediction, means[ids])
    assert np.sqrt(np.mean((prediction - y) ** 2)) > 0.01


def test_rank_deficiency_and_constant_scene_coordinates():
    obs = np.ones((12, 7)) * 0.04
    obs[:, -1] = np.linspace(0, 1, len(obs))
    obs[:, :2] = obs[:, -1:] * 0.01
    action = np.full((12, 4), 0.026)
    policy = Policy.fit(obs, action, np.zeros(len(obs), dtype=int))
    obs[:, 2:6] += 0.001
    np.testing.assert_allclose(policy.predict_batch(obs, [0] * len(obs)), action, atol=1e-8)


def test_saved_skill_retains_only_trained_phases_and_is_independent_of_input_buffers(tmp_path):
    obs, action, phases = _examples(120, 9)
    mask = phases < 4
    x, y, ids = obs[mask], action[mask], phases[mask]
    policy = Policy.fit(x, y, ids)
    x[:] = np.nan
    y[:] = np.nan
    ids[:] = 7
    path = tmp_path / "pick.npz"
    policy.save(path)
    restored = Policy.load(path)
    assert restored.phases == (0, 1, 2, 3)
    np.testing.assert_allclose(
        restored.predict_batch(obs[mask], phases[mask]), action[mask], rtol=0, atol=1e-8
    )
    with pytest.raises(ValueError, match="Untrained"):
        restored.predict_batch(obs, phases)


def test_reject_ambiguous_merges_and_invalid_inputs():
    obs, action, phases = _examples(42, 2)
    policy = Policy.fit(obs, action, phases)
    with pytest.raises(ValueError, match="Overlapping"):
        Policy.merge(policy, policy)
    with pytest.raises(ValueError, match="different policy modes"):
        Policy.merge(policy, Policy.fit(obs, action, phases, mode="mean"))
    for bad_phase in (-1, 8, 2.5, True):
        with pytest.raises(ValueError):
            policy.predict(obs[0], bad_phase)
    for bad_t in (-0.01, 1.01, np.nan, np.inf):
        with pytest.raises(ValueError):
            policy.predict([0] * 6 + [bad_t], 2)
    with pytest.raises(ValueError):
        Policy.fit(obs, action, phases, mode="unknown")
    with pytest.raises(ValueError):
        Policy.fit(obs, action[:, :3], phases)
    with pytest.raises(ValueError):
        Policy.fit(obs[:, :6], action, phases)
    with pytest.raises(ValueError):
        Policy.fit(obs, action, phases[1:])
    with pytest.raises(ValueError):
        Policy.fit(obs[:0], action[:0], phases[:0])
    action[0, 0] = np.nan
    with pytest.raises(ValueError):
        Policy.fit(obs, action, phases)
