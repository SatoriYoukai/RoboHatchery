"""Fast checks of held-out records plus one paired physical counterexample."""

from pathlib import Path

import numpy as np
import pytest

from .check import verify
from .run import fit_base, trial


@pytest.mark.parametrize("kind", ["registration", "drift"])
def test_records(kind):
    folder = Path(__file__).parent / "results" / kind
    outcome = verify(folder)
    assert outcome["matched_cases"] == 36


def test_opposite_drift_needs_opposite_actions():
    base = fit_base()
    measured = []
    for sign in (-1, 1):
        good = trial(base, 921002, sign * 8, lambda *_: sign * 9, "drift")
        bad = trial(base, 921002, sign * 8, lambda *_: -sign * 9, "drift")
        assert good["success"] and bad["failure"] == "place_battery"
        assert abs(good["early_mm"]) < 0.001
        np.testing.assert_allclose(good["measured_mm"], bad["measured_mm"])
        measured.append(good["measured_mm"])
    assert measured[0] > 7 and measured[1] < -7
