# Can the idler transmit work?

[中文](README.zh-CN.md) · [22 deterministic runs](report.json) · [Forward trace](drop_forward.csv) · [Failed pilot](pilot.md)

[Five-times slow motion](../../docs/media/drivetrain.mp4)

![Transmission with an aligned, missing and blocked idler](../../docs/media/drivetrain.png)

A motor drives the **20-tooth input**. A **40-tooth idler** drops 13 mm along an ideal guide. The **60-tooth output** has only a passive viscous load. The two outer gears turn in the same direction when the idler seats. Removing it, shifting its initial angle by half a pitch, or disabling its contacts leaves the output virtually stationary here.

## Reproduce from the repository root

Install on Python 3.10 with `python -m pip install -e .`. Run on CPU with a new output directory.

```sh
python -m examples.drivetrain.gears --download --out runs/drivetrain
```

This downloads [NIST ATB1 STL files](https://www.nist.gov/system/files/documents/2018/02/20/taskboard_1_stl.zip) once (12,748,884 bytes), caches them in `runs/nist/ATB1-STL.zip`, and verifies SHA-256 before reading three named entries in memory. Offline, supply `--archive path/to/taskboard_1_stl.zip` in place of `--download`. A mismatch stops the run. The archive is external to the MIT-licensed code. See the [NIST source page](https://www.nist.gov/el/intelligent-systems-division-73500/robotic-grasping-and-manipulation-assembly/assembly) and [NIST copyright notice](https://www.nist.gov/copyrights-disclaimers). This is an independent adaptation.

Each run writes its generated MJCF and a 5 ms CSV trace of absolute joint coordinates. The report subtracts the angles at 0.18 s to measure the next 0.80 s of drive. Work and contact depths are checked every step. Warnings, non-finite results and regression failures stop the run.

For optional video export install `python -m pip install -e ".[video]"` and run `python -m examples.drivetrain.replay --results runs/drivetrain --out runs/drivetrain/media`. Install the DejaVu Sans and Mono fonts if the defaults are unavailable. The overhead view uses projected teeth and 5 ms samples from six 100 µs trials. The side view is schematic.

## Measured in MuJoCo 3.3.7

| Setup | Step (µs) | Input (rad) | Idler (rad) | Output (rad) | Load work (mJ) |
|---|---:|---:|---:|---:|---:|
| Guided drop, forward | 100 | +4.9744 | −2.4867 | +1.6573 | 5.42360 |
| Guided drop, reverse | 100 | −4.9744 | +2.4875 | −1.6573 | 5.42361 |
| Guided drop, forward | 50 | +4.9742 | −2.4866 | +1.6573 | 5.42342 |
| Guided drop, reverse | 50 | −4.9742 | +2.4874 | −1.6573 | 5.42343 |
| Missing idler, forward | 100 | +5.8770 | — | 0 | 0 |
| Half-pitch offset, forward | 100 | +5.8770 | ≈0 | ≈0 | <0.000001 |
| Idler contacts off, forward | 100 | +5.8770 | 0 | 0 | 0 |

Both directions at two steps were tested for pre-seated, guided drop, missing, half-pitch offset and contacts-off setups. Two extra runs used a guided drop with zero motor torque. All eight powered nominal tests passed and all 14 negative controls failed the functional criterion as intended. Fixed development cases cannot estimate a random assembly success rate.

**Contact path.** Each NIST mesh provides one cropped tooth, represented by a convex hull and repeated around the axis. The spacing from mesh bounds is about 30 and 50 mm. Hub graphics have no collision. Normal contact alone transmits torque. There are no gear constraints, equality couplings, tendons, direct output torques or state resets. Only input velocity feeds the input torque controller (±3 mN·m limit, 8 rad/s target ramped over 0.1 s).

**Work.** The passive load has damping coefficient 0.0015 N·m·s/rad. Load work sums this coefficient times squared output angle increments divided by step duration. Input work sums input torque times input angle increments. The 100 µs forward drop required 6.52015 mJ at the input during drive. Dropping the 50 g idler releases another 6.38 mJ of gravitational potential before the drive window. These figures cannot establish gearbox efficiency.

**Regression thresholds.** In the commanded direction require input >4 rad, idler <−2.2 rad, output >1.5 rad, output/input within 0.003 of 1/3, load work above 4 mJ and below motor work. The idler must stay within 0.1 mm of its seat during drive and peak tooth penetration must stay under 10 µm for a functional pass. Each negative control must deliver at most 0.001 mJ and move the output by at most 0.01 rad. Halving the step must change nominal load work by at most 1%. Thresholds were chosen after pilot runs.

**Sensitivity.** Nominal work changed by at most 0.0034%. Peak sampled tooth penetration was 1.134 µm in the nominal cases. The pre-seated case begins with slight overlap. The guided drop starts clear. With a 4.5° idler phase offset, the idler remains free to rotate but stopped about 10 mm high. There was contact without useful transmission. Its peak penetration changed from 13.55 to 17.45 µm with the smaller step. Impact force is unvalidated.

**Limits.** Success depends on preset angular alignment. Even ±0.09° of initial phase error led to blocked insertion in a [separate check](pilot.md). The guide fixes lateral position and tilt. Shafts and bearings are ideal joints. Tooth contact is frictionless. Masses, damping, inertias and contact properties are assumptions. There is no arm, grasp, alignment search, physical calibration or full vehicle. Simulated penetration does not measure manufacturing tolerances.

[Follow-up experiment](slow.md) — slow lowering, temporary idler torque and failures with friction or a 0.05 mm shaft shift.
