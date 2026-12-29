# Slow lowering and a temporary twist · 受控慢放与找齿

[Baseline](README.md) · [原基线](README.zh-CN.md) · [56 measured cases](slow.json) · [Controller](slow.py)

**The idler can seat under ideal guidance. This result breaks when the shaft moves by 0.05 mm or the contact model includes friction.** The translation and tilt of the shafts are constrained. The temporary tool is an ideal torque source. No gripper motion, tool engagement, manufacturing tolerance or physical performance has been validated.

![Measured height during lowering and passive load work in five conditions](slow.svg)

From the repository root after `python -m pip install -e .`, use a fresh output directory.

```sh
python -m examples.drivetrain.slow --download --workers 4 --out runs/slow
python -m examples.drivetrain.slow_plot --results runs/slow --out runs/slow/slow.svg
```

The first command checks the same [NIST archive and SHA-256 as the baseline](README.md). Offline, replace `--download` with `--archive path/to/taskboard_1_stl.zip`. It writes per-run metrics and 10 ms samples for the five plotted cases. The second renders a static SVG without network access.

| Initial offset +4.5° · load work (mJ) | 100 µs | 50 µs | 25 µs | Seated and drove |
|---|---:|---:|---:|---:|
| Lower only | ≈0 | ≈0 | ≈0 | 0/3 |
| Lower + twist, nominal spacing and normal contact only | 5.42318 | 5.42295 | 5.42286 | 3/3 |
| Same tool with tangential contact, μ = 0.1 | 0.13788 | 0.13433 | 0.13580 | 0/3 |
| Same tool with idler shifted −0.05 mm, normal contact only | ≈0 | ≈0 | ≈0 | 0/3 |
| Same tool with idler shifted +0.05 mm, normal contact only | ≈0 | ≈0 | ≈0 | 0/3 |

A 1 kHz velocity controller limits upward support to 0.60 N while lowering the idler at a target 20 mm/s. At 0.78 s, if the rounded seat gap exceeds 9.90 mm, the tool condition applies 20 µN·m to the idler for up to 0.60 s. The torque stops when the gap falls below 9.90 mm. The controller reads height at 0.01 mm resolution and receives no phase information. Support ends at 1.98 s. Only the input motor operates from 2.13 to 2.93 s. The [baseline functional thresholds](README.md) include peak tooth penetration below 10 µm throughout. The idler shift is along the line of shaft centers, increasing one spacing and reducing the other.

With nominal geometry and normal forces only, lowering alone passed **2/19** fixed tests. Adding the tool passed **19/19**. The tests used 0°, ±0.09°, ±0.18°, ±0.9° and +4.5° at 100 and 50 µs, plus ±0.09° and +4.5° at 25 µs. Nine matched motor-off checks delivered less than 0.000001 mJ each. The nine counterexamples above stayed about 10 mm high. These selected regression cases cannot establish reliability. Other exploratory friction settings (0.001 and 0.01) showed millimetre-scale penetration in some runs and were excluded from physical interpretation.

## 中文说明

理想导轨上只慢放，19 个固定组合中有 2 个通过。加上按高度触发的临时工具后，在名义轴距、仅法向接触的模型中通过 19/19。两组使用同样的初相和步长。另有 9 个停用输入电机的检查，负载功均低于 0.000001 毫焦。受控慢放和找齿只用于本补充实验，原基线仍靠重力下落。

上图取 +4.5° 初相和 100 微秒步长。控制器沿轴向施加不超过 0.60 牛的向上支承力，目标下放速度 20 毫米/秒。检测到卡住时，临时工具对中间轮施加 20 微牛米扭矩，最多 0.60 秒。工具和支承均已停止施力后，才由输入轮带动负载。控制器没有读取初相，轴心位置与倾角固定。

**反例同样重要。** 沿轴心连线把中间轮水平偏移 ±0.05 毫米，或保留原位置并改用摩擦系数 0.1 的切向接触，100、50、25 微秒三档共 9 次全卡在座面上方约 10 毫米。摩擦能拖动输出轴，负载吸收的功仍远低于门槛。另试摩擦系数 0.001 与 0.01 时部分工况数值失真，不能据此判断真实摩擦影响。本试验未模拟夹爪、工具对接或真实加工误差，不能据此推算量产良率。
