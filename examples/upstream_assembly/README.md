# PLUMB-Bench · industrial assembly on CPU

Three tasks from [PLUMB-Bench by Sarowar and the Physical Superintelligence Research Team](https://github.com/Physical-Super-Intelligence/PLUMB_Bench/tree/da0f152da1b1da321adb6c48c5244ac048b2b662)
use a simulated Franka Panda. The [recorded probe](results.json) has one seed pair per task and 24 episodes.
The controller reads privileged simulator state. The replay policy reuses its actions, then holds still with the final gripper command until success or timeout.

| Task | Control budget | Original replay | Same seed, changed physics | New nominal layout | New spatial shift |
| --- | ---: | --- | --- | --- | --- |
| 1 · seat shaft | 400 | pass | fail | fail | fail |
| 151 · seat shaft, fit bearing ring, close vise | 900 | pass | fail | fail | fail |
| 155 · insert harness plug, press test button | 650 | pass | pass | fail | fail |

The closed-loop script completed all three source episodes and all nine changed cases.
These selected trials measure replay sensitivity. They do not establish learned-policy performance, results across the full benchmark or hardware readiness.

**What failed.** In task 151, seed 1251000, the three original goals first held at steps 120, 256 and 329.
With altered mass and friction, the replay still seated the shaft at step 135. The bearing ring rose only 0.1 mm against a 20 mm lift requirement. The vise stayed open through step 900. Closed-loop control completed that condition in 322 steps.
On the other nominal layout the replay closed the vise without seating the shaft or ring, earning zero goals.
The electrical task scores plug placement and mechanical button travel only.

## Reproduce

Use a **separate Python 3.12 environment**. [Upstream](https://github.com/Physical-Super-Intelligence/PLUMB_Bench/blob/da0f152da1b1da321adb6c48c5244ac048b2b662/setup.py)
pins MuJoCo 3.5.0 for contact behavior. The core RoboHatchery environment uses 3.3.7.
From the checkout root in PowerShell, create the environment once and obtain the pinned public archive.

```powershell
New-Item -ItemType Directory -Force runs
py -3.12 -m venv runs/plumb-env
runs/plumb-env/Scripts/python.exe -m pip install --only-binary=:all: -r examples/upstream_assembly/requirements.txt
Invoke-WebRequest -Uri https://codeload.github.com/Physical-Super-Intelligence/PLUMB_Bench/zip/da0f152da1b1da321adb6c48c5244ac048b2b662 -OutFile runs/plumb.zip
runs/plumb-env/Scripts/python.exe -m examples.upstream_assembly.run runs/plumb.zip --out runs/plumb-replay.json
```

For one task append `--tasks 155`. Increase `--pairs` for additional paired seeds.
On Linux or macOS create a venv with `python3.12 -m venv runs/plumb-env`, download the same archive to `runs/plumb.zip`, and use `runs/plumb-env/bin/python`.
The runner executes upstream Python from this archive, after checking SHA-256
`acb32e8b935d3ddbc629f6bf4b9d7e08a340735ca9310e34c05922af7411bf5c`.
A changed ZIP fails before extraction. Inspect any differing download independently. No account, renderer, weights or network calls are needed after setup.

## Reading an episode

- The wrapper runs the upstream [replay_task](https://github.com/Physical-Super-Intelligence/PLUMB_Bench/blob/da0f152da1b1da321adb6c48c5244ac048b2b662/scripts/diagnostic_probes.py) headlessly. It augments telemetry with final goal reports and reset fallback flags, and omits wall time. Original scores, steps, sampled force and torque matched an unmodified run of the same probe for all 24 episodes on Windows with Python 3.12.5.
- `source` is the original oracle episode on seed A. The four `replay` entries test those actions on A, A with changed physics, B with a new nominal layout, and B with a spatial shift. `oracle` gives closed-loop results for the three changed cases. A failed source cannot supply a trajectory and upstream leaves that pair without replay cases.
- An `On` goal requires lifting, release, non-robot support, rest, alignment and tilt checks. Shaft and plug have 2 mm lateral tolerances, the loose ring has 6 mm. `first_step` records the first credited step under the task's ordering constraints. A predicate can hold at the end without having earned credit. Success uses full precision, while displayed errors are rounded.
- `peak_force_n` is the largest magnitude of the vector sum of robot–scene normal contact forces sampled at 20 Hz, including contacts with held objects. Opposing forces can cancel. This omits tangential forces and can miss transients within each 25-step physics interval. `peak_tau_ratio` compares arm actuator torques to the upstream joint limits. Neither field certifies safety.

## Sources and licenses

[Task code and benchmark](https://github.com/Physical-Super-Intelligence/PLUMB_Bench/blob/da0f152da1b1da321adb6c48c5244ac048b2b662/LICENSE) use MIT.
The [Panda model and 67 meshes](https://github.com/Physical-Super-Intelligence/PLUMB_Bench/blob/da0f152da1b1da321adb6c48c5244ac048b2b662/afford_pro/assets/robots/NOTICE.md) derive from MuJoCo Menagerie under Apache-2.0. The upstream notice records servo, gravity compensation and fingertip changes.
The runner leaves the texture of unknown origin out of the extracted files. The external archive stays outside the distributed example.
