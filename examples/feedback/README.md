# Can a placement policy use the picker's execution history?

**Yes, in this small MuJoCo experiment.** On two sets of 36 perturbed
assembly episodes, a learned correction raised full-task successes from
12 to 36 in each set. A simple geometric correction tied the learned
one. The experiment shows how to collect different action targets by acting
in the simulator. It does not establish an advantage for learning over
geometry.

## One layout, opposite labels

At calibration seed **921002**, the two trials start from the same scene.
A picks the battery with a temporary x command error. It returns to its
nominal x setpoint by the end of the lift. The part is now off-center in the jaws.

| Grasp command error | Battery x minus wrist x after lift | Only passing placement correction among five |
| ---: | ---: | ---: |
| −8 mm | +7.978 mm | −9 mm |
| +8 mm | −8.013 mm | +9 mm |

The nominal teacher's placement correction is zero in both cases. We get
the new targets from [simulated trials](results/drift/attempts.json) using
the full level 1 acceptance test, including placement, retention and driving.
No object pose is overwritten during a rollout.

## Results on layouts outside training

Each column uses 18 layout seeds. Both signs of the same disturbance are
tested at each seed. All policies within a column face the same 36 cases.

| Placement correction | Source shifted before pickup | A's command drifts during pickup |
| --- | ---: | ---: |
| Nominal policy, zero correction | 12/36 | 12/36 |
| Same new labels, constant fit without measurement | 12/36 | 12/36 |
| Learned from post-lift offsets | **36/36** | **36/36** |
| Same fit with input zeroed at test time | 12/36 | 12/36 |
| Same fit with the opposite trial's reading | 6/36 | 6/36 |
| Same fit using the pre-grasp battery position | 36/36 | 12/36 |
| Same fit using the negated grasp command error | Untested | 36/36 |
| Direct geometry, negate measured offset | **36/36** | **36/36** |
| Post hoc geometry, grasp command minus early battery x | **36/36** | **36/36** |

The nominal failures were all at placement, for magnitudes of 8 mm or
more. Within each column the learned correction recovered 24 cases and
lost none. These are paired cases with 18 distinct layouts per column.
They should not be counted as 36 independent layout draws.

**Which information mattered?** When the source was displaced, the early
and late measurements differed by at most 0.023 mm. When A's command
drifted during pickup, both trials had the same early reading. The command
log then supplied enough information at test time to match the late
measurement. The log includes the injected command error. This control
would not reveal unlogged slip or disturbances after the command.

**Which labels mattered?** Fitting the same affine correction to nominal
zero residual targets on these measured inputs gives zero slope
and intercept, exactly the nominal policy. The new trial targets let the
fit use the measurement. Those targets alone gave no gain without
per-episode information. With the same sensor, direct geometry matched the
learned fit without any calibration trials. Thus neither trial search
nor post-lift sensing was uniquely necessary here.

**Post hoc control.** After seeing these results, we tested a single
rule on the same cases. Subtract the battery's initial x from the logged
grasp x command and add the difference to the placement trajectory.
The [standalone control](no_late.py) uses the same 16 clean demonstrations
for the nominal policy, with no correction calibration or post-lift reading.
It passed all cases in [registration](results/registration/no_late.json)
and [drift](results/drift/no_late.json). It still assumes exact pre-grasp
coordinates and a log that includes the injected command error.

## Reproduce

Use the repository's normal installation, including the test extra. Run
from the directory containing `examples/` with fresh output directories.

```bash
python -m examples.feedback.run both --kind registration --out runs/registration
python -m examples.feedback.run both --kind drift --out runs/drift
python -m examples.feedback.check runs/registration
python -m examples.feedback.check runs/drift
python -m examples.feedback.no_late --out runs/no-late
python -m pytest -q examples/feedback
```

Use `train` instead of `both` to stop after calibration. Run
`python -m examples.feedback.run test --out runs/drift` to evaluate saved
weights and coefficients. Testing reads the condition from `fit.json` and
replaces only the evaluation reports. The [record checker](check.py)
reconstructs the targets, refits the coefficients, checks the paired
commands and recounts successes. The tests also replay the opposite-label
example in physics. A local run used Python 3.10.11, NumPy 2.2.6 and
MuJoCo 3.3.7.

## Experimental details

- The [runner](run.py) fits the nominal phase heads on 16 unperturbed
  demonstrations, seeds 910000–910015. A supplies pick actions. B adds
  a scalar x correction to the nominal placement, easing it in during
  transfer and holding it through retreat.
- In the registration experiment, an XML factory moves the source pad
  and battery together while the controller sees the nominal layout.
  In the drift experiment, A's lateral command ramps away from the nominal
  position during approach, stays offset through closure and returns during
  lift. Both use the existing simulator with no changes to contact physics
  or scoring. Measurements are exact simulator coordinates. The early
  value is the part x at the first sampled approach frame minus nominal
  source x. The late value is part x minus wrist x at the last sampled
  lift frame. There is no continuous feedback during placement.
- Each experiment uses both signs of 2, 5, 8, 11, 14 and 17 mm once each
  for calibration and three times each for testing. Registration uses
  911000–911005 for calibration and 912000–912017 for testing.
  Drift uses 921000–921005 and 922000–922017. The first registration
  run informed the design of the drift comparison. Registration was
  rerun on those same layouts. Drift used separate layouts.
- For each calibration case, try −18, −9, 0, 9 and 18 mm corrections.
  In each experiment 17/60 trials pass. Each of the 12 cases contributes
  the mean of its passing commands as a single regression target.
  These means are training targets and need not have been tried themselves.
  Least squares gives approximately `correction_mm = −0.992 × offset_mm + 0.366`
  in both experiments. Each fit is frozen before testing.
- The test uses the same disturbance magnitudes as calibration. This is
  a deterministic, one-axis test with privileged simulator sensing.
  It provides no evidence of generalization to new magnitudes, camera
  noise, other robots or physical hardware.

Full records include trials, targets, coefficients, episode outcomes and
scores by magnitude for [registration](results/registration/) and
[drift](results/drift/).

## Replay one placement

After training the drift example, install the video extra and run
`python -m examples.feedback.render runs/drift --out runs/media` to render
[one held-out case](../../docs/media/feedback.mp4) side by side. Both trials
use seed 922005 with a +17 mm grasp error. The left replay freezes at the
failed placement.
