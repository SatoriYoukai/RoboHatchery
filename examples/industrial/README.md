# Close-fit insertion and withdrawal

Can a commanded descent actually seat a pin without exceeding a contact
load limit, and can the tool come back out? This small MuJoCo experiment
separates those questions from a robot arm's reach and grasp planning.

**精密销孔插拔。** 同一根销、同一初始偏心，接触几何由 256 面加密到
512 面后，判定从通过变为超力停止。减小时间步长并未暴露这一问题。
若只把接触调软，仿真看似通过，数值穿透却可能超过整个径向间隙。
这组试验用于检查仿真结果的可信度，无法据此确定实机公差或安全载荷。

![Force cutoff and overlap at fixed offset](../../docs/media/industrial-fit.png)

From the source checkout with the base project installed, run the two-case
smoke test or the full matrix. Both run offline on CPU.

```sh
python -m examples.industrial --out runs/insert
python -m examples.industrial --out runs/fit-study --suite full --workers 4
python -m pytest -q tests/test_industrial.py
```

Each run writes the nominal MJCF, a JSON result and one NPZ per condition.
Repeat invocations overwrite matching files. The
[recorded results](../../catalog/results/industrial-fit.json) use Python
3.10.11, MuJoCo 3.3.7 and NumPy 2.2.6.
With the optional video dependencies installed, `python -m examples.industrial.chart`
redraws the figure from the recorded JSON. To plot a new matrix, add
`--report runs/fit-study/results.json`.

## Provenance and scope

[NIST IR 8198](https://doi.org/10.6028/NIST.IR.8198) reports physical
experiments on registration in robot assembly. The rig here borrows a
subset of its geometry and one decision threshold.

- The [equipment and Fig. 1b](https://nvlpubs.nist.gov/nistpubs/ir/2017/NIST.IR.8198.pdf#page=7)
  describe a rigidly attached steel peg and an aluminium adapter.
  We use the 12.675 mm flat peg with a 1.27 mm, 45-degree chamfer, and a
  28.575 mm nominal outer diameter for the adapter.
- The [discussion on printed page 13](https://nvlpubs.nist.gov/nistpubs/ir/2017/NIST.IR.8198.pdf#page=17)
  gives measured hole ranges of 12.700–12.725 and 12.751–12.776 mm. Our
  two bore diameters use their lower endpoints. Paired with one fixed
  peg, the **radial** clearances are 12.5 and 38 µm. We do not model wear.
- The [test procedure on printed page 7](https://nvlpubs.nist.gov/nistpubs/ir/2017/NIST.IR.8198.pdf#page=11)
  treats excessive insertion force or a jam on withdrawal as failures.
  We use the reported 17 N as a simulation cutoff on the resultant
  tool contact force, on insertion and withdrawal. That choice of
  measurement channel and sampling is ours.

This fixture is an original reduced model. It does not reproduce the
six-axis robot, its registration procedure, materials, instrumentation
or experimental population. The force threshold is specific to the
reference experiment. No NIST certification or hardware safety limit
is implied.

## What changed the result

**At 50 µm initial offset in the tighter bore, mesh refinement reversed
the decision.** Halving the timestep gave the same classifications on
all 20 paired bore/offset settings. This alone would have missed the
mesh dependence. The table varies one ingredient at a time from the
same nominal 50 µm case. Force is the maximum *through the first
sample at or above the cutoff*. Values from aborted strokes are censored.

| Changed input | Outcome | Contact force (N) | Overlap (µm) |
| --- | --- | ---: | ---: |
| Baseline | Completed | 15.38 | 4.79 |
| Step 100 → 50 µs | Completed | 13.87 | 4.20 |
| Faces 256 → 128 | Completed | 13.39 | 4.80 |
| Faces 256 → 512 | Stopped | 20.16 | 4.78 |
| Friction 0.2 → 0.4 | Stopped | 17.80 | 4.57 |
| Lateral stiffness 180 → 360 N/mm | Stopped | 17.63 | 5.00 |
| Tool tilt 0 → 0.3 degrees | Stopped | 17.24 | 4.77 |
| Contact time constant 0.5 → 1.5 ms | Completed | 12.87 | 15.75 |

The default solver's 4.79 µm overlap already consumes 38% of the tighter
radial clearance. The soft-contact result exceeds the entire 12.5 µm gap.
Those apparent completions are unsuitable evidence for production fit.
At the same offset, the wider bore produced a 6.68 N maximum and 3.81 µm
overlap, about 10% of its 38 µm clearance.

The 64 trials form a deterministic parameter sweep. They include
deliberate failures and supply no estimate of manufacturing yield. A
2 mm offset hit the stop, a shortened stroke failed depth, and a tool
left in the bore failed withdrawal. On the recorded system the two
smoke runs also reproduced the corresponding full-suite NPZ files
byte for byte.

## Scoring and resolution

A position servo drives a 50 g effective translational mass from 1 mm
above the mouth to a commanded depth of 8 mm in 0.30 s. It holds for
60 ms, retracts over 0.30 s, then settles for 40 ms. A successful run
must reach at least 7.8 mm depth for the final 20 ms of the hold and
finish with the tip center more than 0.8 mm above the surface, free of
contact, for the last 20 ms. Reaching 17 N at any step stops the run
immediately. An open loop commands the stroke. The contact response
comes from the simulation. Only the initial pose and actuator commands
are set. There is no controller reading the actual hole offset.

For `n` faces the pin is an inscribed polygon and the bore is a ring of
tangent walls. With shaft radius `r`, bore radius `R`, and
`c = cos(pi/n)`, the combined radial geometry bound on the straight
section is `r(1-c) + R(1/c-1)`. This gives 0.955 µm at 256 faces in the
tight bore, 3.822 µm at 128 and 0.239 µm at 512. Tests inspect the
compiled pin vertices, convex hull count and wall positions.

`resolution_flag` marks 35 of the 64 runs where the bound plus the
largest measured normal overlap exceeded one quarter of radial
clearance. This heuristic highlights scale conflicts. It is neither an
error estimate nor assurance about unflagged runs. Mesh curvature,
contact point selection and the chamfer's local contact direction matter
as well.

## Inspect a trace

```python
import numpy as np

with np.load("runs/insert/contact.npz", allow_pickle=False) as f:
    samples = dict(zip(f["columns"], f["trace"].T))
i = samples["resultant_N"].argmax()
print(samples["time_s"][i], samples["resultant_N"][i])
```

At every physics tick the trace stores the incoming pose, new vertical
setpoint, force components, resultant magnitude, maximum contact overlap,
number of contacts and sum of compressive normal forces. Three orthogonal
unlimited slide joints have no constraints except contact. Their MuJoCo
`qfrc_constraint` components therefore give the resultant in world axes.
Opposing contacts can cancel. The normal sum from `mj_contactForce`
retains a second diagnostic. It is not a wrist force measurement.

The model assumes gravity compensation, fixed orientation and a 12 mm
deep fixture. The axial servo stiffness is 30 N/mm with critical damping
on all three axes. The nominal friction coefficient is 0.2. There is no
elastic deformation model, sensor filtering, temperature, lubrication
law, surface roughness, tolerance distribution or calibrated arm
compliance. Calibration against physical force and displacement traces,
particularly near changes in outcome, is an open requirement for any
predictive claim.
