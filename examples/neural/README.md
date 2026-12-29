# Swap in a learned clock

Can the same pick-and-place demonstrations train a different controller?
This example replaces the cubic time basis with a small neural network.
The bundled joint model finished **16/16** level 2 development trials.
Holding its timing output constant caused **16/16** failures at the first lift.

From the checkout root, after installing the base project, run

```sh
python -m examples.neural check
```

Or pass the model directly to the simulator.

```python
from examples.neural import NeuralPolicy
from robotfoundry.sim import run

policy = NeuralPolicy.load()
episode, trace = run(500, 2, pick=policy, place=policy)
print(episode["success"])
```

## Reuse the first recipe

Run `python -m examples.neural train` to consume the bundled
[pick](../../catalog/assets/gantry-l2/pick.npz) and
[place](../../catalog/assets/gantry-l2/place.npz) demonstrations directly.
These tables contain every successful training row from the reference run,
which had no failed attempts.

To use full traces instead, run the commands below.
If you already have the first two training runs under `runs/demo`, skip
to the last command. Otherwise use a fresh directory. Reruns replace
matching files.

```sh
python -m robotfoundry train --out runs/demo --level 2 --seed 100 --count 24 --skill A
python -m robotfoundry train --out runs/demo --level 2 --seed 124 --count 24 --skill B
python -m examples.neural train --data runs/demo --out runs/neural
```

The first command gathers 24 first lifts of the controller. The second
uses the original regression policy A to pick both parts in 24 new layouts.
The teacher supplies placement actions. All attempts succeeded here.
Only the 3,072 A rows and 6,432 B rows from the respective skills enter
training. Every variant uses the same demonstrations. The neural models
do not collect their own B episodes in this comparison.

The last command saves and reloads each policy, runs the full assembly
and road test on seeds 500–515, and writes weights, failed traces and
`report.json`. It also runs 16 separate teacher episodes to measure
command errors on identical observation sequences. The teacher supplies
no commands during model trials.

## What survives after learning B?

[Recorded run](report.json). Errors are root mean square deviations in
millimetres across frames and the four setpoints on development scenes.

| Variant | Training or intervention | A error | B error | Completed |
| --- | --- | ---: | ---: | ---: |
| joint | Train a shared clock on A and B | 0.104 | 0.136 | 16/16 |
| routed | Train two clocks independently and switch by phase | 0.108 | 0.135 | 16/16 |
| frozen | Keep A and fit only B readouts | 0.108 | 0.144 | 16/16 |
| tail | Update A's clock on B and keep A readouts unchanged | 10.704 | 0.081 | 16/16 |
| aligned | Adjust A readouts to the updated clock | 0.061 | 0.081 | 16/16 |
| stopped | Clamp the joint clock to its midpoint value | 32.056 | 39.512 | 0/16 |

Task success alone missed a large change in A's commands. Clock outputs
can shift and rescale without hurting a newly fitted readout. To preserve
old readouts, `aligned` fits an affine map from new to old clock values at
101 evenly spaced times, then folds it into A's coefficients. It needs
the previous clock and no A trajectories for that adjustment. A more
complex change in the trajectory shape could defeat this correction.

## Model and costs

A 1–8–1 tanh MLP maps supplied phase progress to a scalar. Each of eight
linear readouts takes seven scene features (a constant and six coordinates)
and their products with that scalar. The network learns timing. The task
still provides the phase schedule and poses, with scripted homing and driving.

[Training](train.py) optimizes how well a scaled and shifted clock fits
each action sequence. Centering removes the offset. Projection onto the
centered clock removes the scale. Time-by-time Gram matrices let NumPy
backpropagate the resulting squared error without revisiting each scene.
Least squares then fits the scene readouts.

Joint training takes 500 Adam steps over eight phases. Routed and tail
each take 500 on A and 500 on B, with the optimizer reset between skills.
This matches phase visits but changes the number of parameter updates.
Frozen skips the second clock fit. Aligned adds only the calibration to
tail. Routed uses 496 parameters, the other variants 472. The experiment
uses one initialization and public development scenes. It cannot rank
these approaches across tasks or establish equal wall time.

Original RoboHatchery example and [weights](../../catalog/assets/neural/mlp.npz),
MIT. Training and inference use NumPy. Run
`python -m pytest -q tests/test_neural.py` for checks including a numerical
gradient test and an assembly trial with the teacher disabled.
