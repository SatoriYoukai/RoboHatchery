# Level 2 paired check · Internal AI replication

**AB and the direct clone (`joint`) both completed 24/24 layouts.** Each
policy faced the same 12 positive and 12 negative driving goals. The largest
absolute difference between corresponding gantry and gripper setpoints was
below 4.21 × 10⁻¹² m. The comparison found no success advantage for either
training route.

A separate AI agent on the project team fixed seeds 17484000–17484023
after the [coach session](COACH.md#first-session) froze AB and before
running either checkpoint. These seeds are distinct from training
(100–147), development (500–515) and the [main benchmark](benchmark.md)
(1000–1063). All use the same simulator. External replication remains open.

The first run used an earlier check that allowed a dropped module to land
correctly. After a development probe exposed this loophole, the team added
checks for continuous two-sided contact at the transfer and insertion
samples, alignment at release and measured jaw opening. The evaluator
reran the same 24 pairs with unchanged weights. All pairs passed both
versions. We count each layout once and report measurements from the
stricter rerun.

## Reproduce the paired scores

After installation, run this Python code from the repository root. It uses
the included checkpoints and stops if the simulator calls the demonstration
teacher. Small numerical differences across machines are expected.

~~~python
from pathlib import Path
import numpy as np
from robotfoundry import sim
from robotfoundry.policy import Policy

def forbid_teacher(*args):
    raise AssertionError("Unexpected demonstration teacher call")

sim._teacher = forbid_teacher
assets = Path("catalog/assets/gantry-l2")
models = {k: Policy.load(assets / f"{k}.npz") for k in ("AB", "joint")}
wins = dict.fromkeys(models, 0)
max_delta = 0.0
for seed in range(17484000, 17484024):
    actions = {}
    for name, model in models.items():
        result, trace = sim.run(seed, 2, pick=model, place=model, label=name)
        wins[name] += int(result["success"])
        actions[name] = trace["action"]
    if actions["AB"].shape == actions["joint"].shape:
        delta = np.max(np.abs(actions["AB"] - actions["joint"]))
        max_delta = max(max_delta, float(delta))
    else:
        max_delta = float("nan")
print(wins, max_delta)
~~~

## What the traces show

The evaluator also reconstructed contacts from the saved simulation states
using MuJoCo forward kinematics. Both fingers touched the module at every
20 ms transfer and insertion sample across 96 placements. At the first
release sample losing two-sided contact, vertical error was below 0.428 mm
and the largest error along either horizontal axis was below 0.057 mm.
Both modules remained on the deck and clear of the fingers throughout
settling and driving. Wheel torque commands stayed zero before the scripted
power switch enabled the drive. These observations cover the sampled states.
Physics advances in 2 ms substeps.

The learned models supplied all 524 assembly setpoints per episode.
The script provided scene coordinates, timing, the return between parts
and wheel control. The [training audit](benchmark.md#training-and-evaluation-protocol)
found every one of AB's 9,504 training rows in the direct clone's 25,152 rows.
AB preserved the parent parameters. Neither the matched scores nor the
different row counts establish a data efficiency gain.

## Tested files

RoboHatchery 0.1.0 on Windows x86-64 with Python 3.10.11, NumPy 2.2.6 and
MuJoCo 3.3.7. Evaluation used one CPU process and one BLAS thread.
The SHA-256 values below identify the strict rerun. Hash checkpoint files
as raw bytes. For Python source, normalize CRLF line endings to LF first.

~~~text
4df7c1c96345a88ae9700564c6c8bc11e71417198622f4e360d9ffc578785226  catalog/assets/gantry-l2/AB.npz
11b9edb2058f5a1ae947e1b1d96e3f572b089e1581b8e9d2af6e32cfd482cca5  catalog/assets/gantry-l2/joint.npz
5acd0cf5763e5adaad275fee3787cd866bd6bdb4b254ab956b7008cf7488fd01  robotfoundry/policy.py
0bccef368a3d5b01638a45256f8c09dbbc682f1d2f21445bbc2a738bb80a1b01  robotfoundry/scene.py
591f5872506f01d6d3e7ec7be7be731df787777c0d6fdfb3023c599842ca616a  robotfoundry/sim.py
~~~
