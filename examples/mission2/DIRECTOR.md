# 19 Millimetres · 19 毫米

[观看影片](https://satoriyoukai.github.io/RoboHatchery/director/) · [Watch with English subtitles](https://satoriyoukai.github.io/RoboHatchery/director/?lang=en) · [Camera script](director.py) · [Original simulation at v0.2.3](https://github.com/SatoriYoukai/RoboHatchery/tree/v0.2.3/examples/mission2)

这支短片沿用原有送货实验的 MuJoCo 轨迹。19 毫米是过线板较高一侧的高度。摄像机位置、焦距、灯光、剪辑和回放速度由画面设计决定。小车和货箱的运动来自仿真记录，镜头没有参与机器人控制。中间两次提速是独立对照。最后回到主线，六件送达，无人机降落。

This cut uses the same [recorded trials](results.json) as the [earlier film](https://satoriyoukai.github.io/RoboHatchery/mission2/?lang=en). Its title refers to the higher side of the staggered cable protectors. Virtual cameras and lights follow logged motion. The controller uses the sensor model described in the [experiment](README.md). It receives no feedback from these cameras. The film uses variable playback speed and synthesized sound.

| Film time | Shot | What to watch |
| --- | --- | --- |
| 00:09.083 | 路口长镜 · Long take | Two paths cross in a continuous shot. A closer angle replays the brake. |
| 00:15.292 | 先定后追 · Hold and follow | A fixed frame reveals the disturbance. The next camera follows the aircraft with a 100 ms delay. |
| 00:32.667 | 等高侧跟 · Side tracking | Two level cameras track the tug at heights of 77 and 68 mm. The wheel line moves against the horizon. |
| 00:38.208 | 箱内微距 · Macro | The camera moves with the tote. A faster trial follows in cutaway, hiding one wall for the viewer only. |

The specified speeds are controller targets. At 00:41.500 the cutaway samples the 1.50 m/s trial at simulation time 19.756 s. The bottom of bearing 4 clears the tote floor by 3.57 mm. It can still touch its neighbours. All six arrive. In the 1.80 m/s trial, a steering correction coincides with the bumps. The tote overturns while the tug recovers. This outcome depends on the model and [integration settings](SENSITIVITY.md). At 00:49.167 the film returns to the original 0.35 m/s crossing trial.

## Rebuild the camera moves · 复现运镜

Use the source checkout containing [director.py](director.py). The earlier tag contains the underlying simulation. Run these commands from the repository root. The first run downloads the locked aircraft model. The [model sources and licenses](README.md#data-and-attribution) are unchanged.

```sh
python -m pip install -e .
python -m examples.mission2.run --fetch --mode main
python -m examples.mission2.run --mode fast
python -m examples.mission2.run --mode stress
python -m examples.mission2.landing
python -m examples.mission2.director
```

Reuse existing main, fast, stress and landing logs by running just the final command. For a custom cache, supply the same `--cache PATH` to each simulation and export command. The exporter uses the bundled trial report for shot timing. It writes separate files under `runs/director/`. The original camera setup stays intact.

- `work/timeline.json` lists 1,509 frames at 24 fps in playback order. Each frame gives the trial, simulation time, camera and source frame index.
- `work/cuts.json` records 26 shots with zero-based start and exclusive end frames.
- `pack/animation.gz` contains the shutter samples in render order. The exporter stages the scene, checked model notices, lights and Blender script beside it.

To preview four source frames with Blender 4.5.9 and Cycles on CPU, run

```sh
blender -b -t 4 --factory-startup --python-exit-code 3 -P runs/director/pack/render.py -- --device CPU --width 960 --samples 4 --pick 218,367,784,1474 --out runs/director/stills
```

For the whole cut, replace the `--pick` option and its argument with `--start 0 --end 1509`. Order the images by each timeline row’s `source_i`. For example, render frame 1474 becomes playback frame 996. Source frames 1440–1508 form the cutaway inserted before source frame 962. These instructions reproduce the camera motion and scene. The final captions, soundtrack and compressed movie are separate presentation assets.

以上命令在本机导出独立的场景、镜头与回放时间表。已有四份日志时，只需运行最后一条 Python 命令。Blender 示例只渲染四帧，第四帧对应片中 41.5 秒的剖视图。导出的画面不带字幕与拟音。
