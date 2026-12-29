"""Measure one post-lift offset and learn a placement correction in MuJoCo."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from robotfoundry.policy import Policy
from robotfoundry.scene import make_xml
from robotfoundry.sim import run


def fit_base():
    """Learn the nominal A and B phase heads from clean teacher episodes."""
    batches = []
    for seed in range(910000, 910016):
        report, data = run(seed, 1)
        if not report["success"]:
            raise RuntimeError(f"Nominal demonstration failed at seed {seed}")
        batches.append(data)
    return Policy.fit(*(np.concatenate([d[key] for d in batches])
                        for key in ("obs", "action", "phases")))


def shifted_xml(layout, shift_mm):
    # Model a hidden source registration error. The pick policy sees the
    # original pose. Only the source fixture and part move at initialization.
    x, *rest = layout["parts"]["battery"]
    return make_xml({**layout, "parts": {"battery": (x + shift_mm / 1000, *rest)}})


class Pick:
    """Add transient x drift to A's commands during the pick."""

    def __init__(self, base, drift_mm):
        self.base = base
        self.drift_mm = drift_mm
        self.grasp_error_mm = None

    def predict_batch(self, obs, phases):
        action = self.base.predict_batch(obs, phases)
        t = obs[:, 6]
        smooth = t * t * (3 - 2 * t)
        # Offset the approach and grasp. Return to the nominal x during lift.
        blend = np.where(phases == 0, smooth, np.where(phases == 3, 1 - smooth, 1.0))
        action[:, 0] += self.drift_mm * blend / 1000
        if phases[0] == 2:
            self.grasp_error_mm = (action[-1, 0] - obs[-1, 0]) * 1000
        return action


class Place:
    def __init__(self, base, correct):
        self.base = base
        self.correct = correct
        self.initial_x = None
        self.measured_mm = None
        self.command_mm = None

    def observe(self, model, data, frame):
        if self.initial_x is None and frame["stage"] == "approach":
            self.initial_x = float(data.body("battery").xpos[0])
        if frame["stage"] == "lift":
            # Retain only the last sampled lift frame. No writes to physics.
            self.measured_mm = 1000 * float(data.body("battery").xpos[0] - data.body("wrist").xpos[0])

    def predict_batch(self, obs, phases):
        if self.command_mm is None:
            self.early_mm = (self.initial_x - obs[0, 0]) * 1000
            self.command_mm = float(self.correct(self.measured_mm, self.early_mm))
        actions = self.base.predict_batch(obs, phases)
        t = obs[:, 6]
        blend = np.where(phases == 4, t * t * (3 - 2 * t), 1.0)
        actions[:, 0] += self.command_mm * blend / 1000
        return actions


def trial(base, seed, shift_mm, correct, kind):
    pick = Pick(base, shift_mm if kind == "drift" else 0)
    place = Place(base, lambda x, early: correct(x, early, pick.grasp_error_mm))
    xml = (lambda layout: shifted_xml(layout, shift_mm)) if kind == "registration" else None
    result, _ = run(seed, 1, pick=pick, place=place, capture=place.observe, xml_factory=xml)
    return dict(seed=seed, shift_mm=shift_mm, measured_mm=place.measured_mm,
                early_mm=getattr(place, "early_mm", None), grasp_error_mm=pick.grasp_error_mm,
                command_mm=place.command_mm, success=result["success"], failure=result["failure"])


MAGNITUDES = (2, 5, 8, 11, 14, 17)
COMMANDS = (-18, -9, 0, 9, 18)


def layouts(start, repetitions):
    for i in range(repetitions * len(MAGNITUDES)):
        yield start + i, MAGNITUDES[i % len(MAGNITUDES)]


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def calibrate(out, kind):
    out.mkdir(parents=True, exist_ok=False)
    base = fit_base()
    base.save(out / "base.npz")
    attempts, labels = [], []
    for seed, magnitude in layouts(921000 if kind == "drift" else 911000, 1):
        for shift in (-magnitude, magnitude):
            # Try all commands without access to the perturbation or sensor.
            group = [trial(base, seed, shift, lambda x, early, grasp: c, kind) for c in COMMANDS]
            attempts.extend(group)
            accepted = [r["command_mm"] for r in group if r["success"]]
            if not accepted:
                continue
            measured = group[0]["measured_mm"]
            np.testing.assert_allclose([r["measured_mm"] for r in group], measured, rtol=0, atol=1e-9)
            # Give each eligible scene equal weight, even with two passing commands.
            labels.append(dict(seed=seed, shift_mm=shift, measured_mm=measured,
                               accepted_mm=accepted, target_mm=float(np.mean(accepted))))
    write(out / "attempts.json", attempts)
    if len(labels) < 2:
        raise RuntimeError("Too few calibration successes")
    x = np.array([r["measured_mm"] for r in labels])
    y = np.array([r["target_mm"] for r in labels])
    slope, intercept = np.linalg.lstsq(np.column_stack([x, np.ones_like(x)]), y, rcond=None)[0]
    fit = dict(kind=kind, labels=labels, trials=len(attempts), passing_trials=sum(r["success"] for r in attempts),
               slope=float(slope), intercept_mm=float(intercept), blind_mm=float(y.mean()))
    write(out / "fit.json", fit)
    return fit


def evaluate(out):
    base = Policy.load(out / "base.npz")
    fit = json.loads((out / "fit.json").read_text(encoding="utf-8"))
    slope, intercept = fit["slope"], fit["intercept_mm"]
    rows = []
    kind = fit["kind"]
    for seed, magnitude in layouts(922000 if kind == "drift" else 912000, 3):
        # Use an independent paired replay for the opposite-twin ablation.
        twins = {s: trial(base, seed, s, lambda x, early, grasp: 0., kind) for s in (-magnitude, magnitude)}
        for shift, nominal in twins.items():
            rows.append(dict(arm="nominal", **nominal))
            other = twins[-shift]["measured_mm"]
            controls = {
                "labels_without_sensor": lambda x, early, grasp: fit["blind_mm"],
                "learned": lambda x, early, grasp: slope * x + intercept,
                "masked": lambda x, early, grasp: intercept,
                "swapped": lambda x, early, grasp: slope * other + intercept,
                "geometric": lambda x, early, grasp: -x,
                "early": lambda x, early, grasp: slope * early + intercept,
            }
            if kind == "drift":
                controls["command_log"] = lambda x, early, grasp: -slope * grasp + intercept
            for arm, correct in controls.items():
                result = trial(base, seed, shift, correct, kind)
                np.testing.assert_allclose(result["measured_mm"], nominal["measured_mm"],
                                           rtol=0, atol=1e-9)
                rows.append(dict(arm=arm, **result))
    write(out / "test.json", rows)
    scores = {}
    for arm in dict.fromkeys(r["arm"] for r in rows):
        group = [r for r in rows if r["arm"] == arm]
        scores[arm] = dict(passed=sum(r["success"] for r in group), total=len(group),
                           failures=dict(Counter(r["failure"] for r in group if not r["success"])),
                           passes_by_abs_mm={
                               str(m): sum(r["success"] for r in group if abs(r["shift_mm"]) == m)
                               for m in MAGNITUDES})
    write(out / "scores.json", scores)
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("train", "test", "both"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--kind", choices=("registration", "drift"),
                        help="Training condition (default registration). Test reads the saved fit.")
    args = parser.parse_args()
    if args.action == "test" and args.kind is not None:
        parser.error("test reads its condition from fit.json. Omit --kind.")
    if args.action in ("train", "both"):
        print(json.dumps(calibrate(args.out, args.kind or "registration"), indent=2))
    if args.action in ("test", "both"):
        print(json.dumps(evaluate(args.out), indent=2))


if __name__ == "__main__":
    main()
