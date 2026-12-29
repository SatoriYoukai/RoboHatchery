"""Geometry and checked trial invariants run without installing robosuite."""

import json
from pathlib import Path

import numpy as np
import pytest

from examples.robosuite_assembly import fit


def test_aligned_and_blocked():
    axis = np.array([0., 0., 1.])
    tip, base, side = fit(np.array([0., 0., -.05]), axis, .02, .13)
    assert (tip, base, side) == pytest.approx((.07, .17, .03))
    tip, _, side = fit(np.array([.045, 0., -.135]), axis, .02, .13)
    assert tip < 0 and side < 0
    # A shallow centred peg clears the sides without emerging from the far face.
    tip, _, side = fit(np.array([0., 0., -.125]), axis, .02, .13)
    assert tip < 0 < side


def test_tilted_cylinder_requires_room_for_ellipse():
    # Slope 3/4. The aperture would clear a circular footprint of radius
    # 20 mm, but the actual section extends 25 mm on either side.
    tip, base, side = fit(np.array([.02, 0., 0.]), np.array([.6, 0., .8]), .02, .13)
    assert tip > 0 and base > 0
    assert side == pytest.approx(-.0025)
    with pytest.raises(ValueError):
        fit(np.zeros(3), np.array([1., 0., 0.]), .02, .13)


def test_paired_report():
    root = Path(__file__).resolve().parents[1]
    report = json.loads((root / "examples/robosuite_assembly/report.json").read_text())
    assert report["versions"]["robosuite"] == "1.5.2"
    assert report["versions"]["mujoco"] == "3.3.7"
    assert len(report["trials"]) == 9
    for seed in (2, 7, 11):
        cases = {r["offset_mm"]: r for r in report["trials"] if r["seed"] == seed}
        assert set(cases) == {0, 45, 90}
        assert len({r["peg_radius_mm"] for r in cases.values()}) == 1
        for offset, row in cases.items():
            final = row["final"]
            assert final["step"] == report["steps"] == 100
            assert row["official_last_10"] == (offset < 90)
            assert row["through_last_10"] == (offset == 0)
            assert final["official"] == (final["d_mm"] < 60 and -120 <= final["t_mm"] <= 140
                                         and final["cosine"] > .95)
            assert final["reward"] == float(final["official"])
            assert final["through"] == (min(final["tip_beyond_far_face_mm"],
                                            final["base_before_near_face_mm"],
                                            final["side_margin_mm"]) > 0)
            assert (row["contact_samples"] > 0) == (offset != 0)
            assert (final["normal_sum_N"] > 0) == (offset != 0)


def test_live_pair_when_installed(monkeypatch):
    monkeypatch.setenv("NUMBA_DISABLE_JIT", "1")
    suite = pytest.importorskip("robosuite")
    from examples.robosuite_assembly.__main__ import trial

    success = trial(suite, 7, 0, None)
    blocked = trial(suite, 7, 45, None)
    assert success["through_last_10"] and success["official_last_10"]
    assert blocked["official_last_10"] and not blocked["through_last_10"]
    assert blocked["peak_sampled_normal_sum_N"] > 0
