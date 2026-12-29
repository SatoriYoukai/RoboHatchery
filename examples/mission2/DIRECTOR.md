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

## 右下角全景 · Fixed-camera view

[原速连续全景 · Uncut 1× view](https://satoriyoukai.github.io/RoboHatchery/director/main100.mp4) · [固定视角代码](witness.py) · [原剪辑文件 · Original cut](https://satoriyoukai.github.io/RoboHatchery/director/nineteen-zh.mp4)

右下角由固定虚拟相机回放同一趟送货和降落的仿真记录，浅色圆环标出无人机。主线从仿真第 0.120 秒开始展示。小窗随主镜头变速，遇到开场预览、重复片段、定格和另外两次提速试验时停住并显示 ⏸。主线追上后继续，时间不倒退。上方原速文件从 0 秒连续播放至 36.630 秒，包含起始的 0.120 秒。

The inset follows one simulated delivery and its landing. A ring marks the drone. The camera stays fixed while playback follows the edit. The first delivery shot starts at simulation time 0.120 s. The inset holds and shows ⏸ during the intervals below, without rewinding or switching trials. The separate 1× file covers simulation time 0–36.630 s at 100 fps.

| Playback frames, zero-based and inclusive | Inset time | Why the view holds |
| --- | --- | --- |
| 0–43 | 0.120 s | Opening preview |
| 324–383 | 6.300 s | Brake replay and overlapping start of the wind shot |
| 554–602 | 10.110 s | Held aerial scan |
| 962–1179 | 23.380 s | Separate trials at 1.50 and 1.80 m/s |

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

## 复核小窗 · Check the inset

运行过上面的运镜导出命令后，下列命令依次生成原速连续全景和跟随剪辑的回放。使用自定义模型缓存时，请给两条命令都加上同一个 `--cache PATH`。

After exporting the camera moves, run these commands from the repository root. The first render plays the main and landing logs at a constant rate. The second follows the 24 fps edit.

```sh
python -m pip install -e ".[video]"
python -m examples.mission2.witness
python -m examples.mission2.witness --timeline runs/director/work/timeline.json
```

The output directory `runs/mission2/overhead` contains `main100.mp4`, the uncropped replay `sync.mp4`, the playback clock and frame records. For each requested time `t`, the renderer takes the nearest 500 Hz sample `k`, within 1 ms. The actual time is `source_s`. The drone’s projected centre is `cf2_px` in the uncropped image. The inspection copy uses lossless RGB video. The film uses a cropped inset with a ring and pause symbol. Pixel values can vary across graphics drivers.
