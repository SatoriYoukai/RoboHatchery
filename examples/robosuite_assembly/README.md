# Does the peg clear the plate?

Two Panda arms turn a plate horizontal, align a cylindrical peg and lower it.
At a 45 mm lateral command offset, the peg presses against the plate while
robosuite reports success. Compare [all nine trials](report.json) with the
[controller](__main__.py) and the [geometric test](__init__.py).

| Lateral command | Upstream success | Full passage | Final tip clearance | Peak sampled contact load |
| --- | --- | --- | --- | --- |
| 0 mm | 3/3 | 3/3 | +70.62 to +70.67 mm | 0 N |
| 45 mm | 3/3 | 0/3 | −23.45 to −22.25 mm | 39.11 to 39.51 N |
| 90 mm | 0/3 | 0/3 | −29.44 to −27.06 mm | 39.48 to 39.87 N |

**双臂插销。** 在 45 毫米横向指令偏差下，官方判据连续 10 个采样点都给出成功，几何检查却显示销端仍未穿出，销还在抵着孔板。两只机械臂分别固定销和孔板，位置反馈来自仿真状态。这里只改变销半径和横向指令，未测试抓取、视觉、真实硬件或生产精度。以下命令需在独立的 Python 3.12 环境中运行。

## Reproduce

Use a fresh **Python 3.12** environment from the repository root. The
robosuite 1.5.2 dependency `mink==0.0.5` requires NumPy below 2, while the
main project pins NumPy 2.2.6. Keep the environments separate. For example,
in PowerShell use `py -3.12 -m venv ../insertion-env` and
`../insertion-env/Scripts/Activate.ps1`. Then run the following on CPU.

```sh
python -m pip install -r examples/robosuite_assembly/requirements.txt
python -m pip check
python -m catalog plan robosuite-insertion
python -m examples.robosuite_assembly --out runs/robosuite-insertion/report.json --traces runs/robosuite-insertion/traces
python -m pytest -q tests/test_robosuite_assembly.py
```

For a shorter run add `--seed 7` to the example. Each console row gives
seed, command offset in mm, upstream success over the final ten samples,
full passage over those samples and the count of samples with peg–plate
contact. The optional traces include all 12 action values at every step.
The live test runs two episodes when robosuite is installed.

## What the checks measure

Each episode starts with fixed joints and uses the same two opposed Panda
arms. The task attaches the parts to the wrists. A hand-written controller
uses simulated wrist poses, commands the default OSC_POSE controllers and
advances via `env.step`. The seeds 2, 7 and 11 change the peg radius to
18.92, 24.38 and 16.93 mm respectively. Each seed is reused for all three
offsets. These are development trials of a fixed setup.

Both scores require every one of the final 10 control samples to pass
(100 steps at 20 Hz per trial).

* The [upstream task](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/environments/manipulation/two_arm_peg_in_hole.py#L488)
  accepts perpendicular distance below 60 mm, axial distance in
  [−120, 140] mm and absolute alignment cosine above 0.95. Its reference
  point is at local x = 100 mm. The script checks the sparse reward
  against the task flag at every step.
* [Plate geometry](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/models/assets/objects/plate-with-hole.xml)
  puts the centre of the square 100 mm opening at x = 110 mm. For full
  passage, the entire leading disk must clear the far face and the trailing
  disk must remain outside the near face. The tilted shaft's elliptical
  cross-section must fit inside the opening at both faces 20 mm apart.
  Negative tip clearance measures the shortfall of the least advanced
  point of the leading disk. A negative side margin describes the projected
  shaft at the opening, even when the end stops short.
* At each control sample, we sum the normal forces from
  `mj_contactForce` over peg–plate contacts only. The table gives the
  range of per-trial maxima. Transient impacts between samples can be
  missed. MuJoCo contact forces depend on simulation settings.

## Sources and terms

[robosuite 1.5.2 on PyPI](https://pypi.org/project/robosuite/1.5.2/#files)
links its wheel to ARISE Initiative commit
`824ac14cefcfb7ec125fe5eb2e0bad7364466154`. The
[recipe](../../catalog/resources/robosuite-insertion.json) records the
wheel size and SHA-256. The report records hashes of the task, plate,
[Panda model](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/robosuite/models/assets/robots/panda/robot.xml)
and controller configuration. [Upstream license](https://github.com/ARISE-Initiative/robosuite/blob/824ac14cefcfb7ec125fe5eb2e0bad7364466154/LICENSE)
covers robosuite code under MIT and includes a MuJoCo Apache-2.0 notice.
The example installs assets from upstream and bundles no third-party
models or textures. Check individual asset terms before redistribution.
