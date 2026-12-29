# One delivery, three surprises

This edit follows a single delivery and cuts to three clearly labelled reruns. The Chinese film runs for 1,945 frames at 24 fps (81.04 s). Camera moves, variable playback, measurement overlays, lights and sound serve the presentation. The robots, wheels, open tote and six loose parts share the states recorded by the [MuJoCo example](../README.md).

## Rebuild from the repository root

The [simulation instructions](../README.md) explain the model and acceptance checks. Start with a source checkout, Python 3.10 or 3.11, Blender 4.5.9 LTS on PATH and the video dependencies. The text renderer tries Microsoft YaHei, Bahnschrift and Consolas, then Noto Sans CJK and DejaVu Sans. Install the fonts locally. This folder does not distribute font files.

```sh
python -m pip install -e ".[video]" -r examples/mission2/cycles/sound/requirements.txt
python -m examples.mission2.run --fetch --mode all
python -m examples.mission2.report
python -m examples.mission2.landing
python -m examples.mission2.cycles.pack
```

The first step that uses `--fetch` downloads the locked aircraft model. Reuse it offline by omitting that option. If you use `--cache CACHE`, pass the same location to `run`, `landing` and `cycles.pack`. The report includes a flat-track comparison. The landing replays every recorded control input to preserve the solver history and continues the accepted delivery from 30.430 s.

```sh
blender -b -t 4 --factory-startup --python-exit-code 3 -P package/render.py -- --device OPTIX --width 1920 --samples 14 --start 0 --end 1945 --out frames
python -m examples.mission2.cycles.cover
```

Use `--device CPU` on both commands for CPU rendering. To test framing first, replace the frame interval on the Blender command with `--pick 24,110,427,635,782,1286,1327,1723,1899` and use a separate output directory. A complete run requires every PNG. The cover is a separate camera on source frame 499 at 6.22 s, using the same scene and transforms.

```sh
cd examples/mission2/cycles/sound
python mix.py
python check.py
cd ../../../..
python -m examples.mission2.cycles.encode
```

The [sound scripts](sound/README.md) generate the reference stereo track from compact controls. Use the timeline and local logs to regenerate controls if the edit changes. The Python encoder reads `frames/0000.png` through `frames/1944.png`, verifies log digests and checks the WAV sample count. The optional `--wait 600` waits up to 600 seconds per pending frame while independent workers finish rendering. `--vtt-only` exports just the captions after checking the data.

The three outputs under `delivery/` are `mission2-zh.mp4` (1080p H.264, AAC stereo, fast start), `mission2-en.vtt` and `mission2-cover.jpg`. The Chinese text is part of the video. The optional English track is timed to the edit. Blender, hardware, fonts and encoder builds can change the pixels and file hashes.

## Which motion each shot uses

The log timestamps use simulation seconds. The top-right number and playback multiplier follow each shot. An airborne view can orbit a held state while both rays remain fixed in world coordinates. The opening two shots preview the bumps before the story returns to the start. The brake sequence replays the encounter from the side.

| Shot | Log and simulation interval | What the film shows |
| --- | --- | --- |
| Teaser | main, 21.74–22.24 and 22.85–23.22 | The right wheel crossing a 19 mm protector and parts moving inside the tote |
| Dispatch | main, 0.05–5.91 | Two ideal range rays reach the floor at 4.20 s. A scripted trolley starts moving into the north lane at 4.30 s. |
| Brake and comparison | main, 5.60–6.22 and blind, 5.60–7.02 | The forward range first falls below 40 cm at 5.91 s. Disabling that brake response results in contact at 6.96 s. |
| Disturbance and recheck | main, 6.07–10.11 | A scene-wide lateral wind pulse acts at 6.11–7.51 s. Peak roll reaches 13.1°. At 10.11 s one ideal ray hits the trolley rim and the other reaches the floor. |
| Detour and rough track | main, 10.11–23.29 | The transmitted result permits the preset south detour. Three pairs of preinstalled split plates alternate 7 mm and 19 mm heights. The local speed setpoint is 0.35 m/s. |
| Cutaway | fast, 19.666–19.846 | At a 1.50 m/s setpoint, part 4 reaches 3.57 mm of bottom clearance. All six parts pass this separate run's final inspection. |
| Higher speed | stress, 19.13–21.21 | At a 1.80 m/s setpoint the tug encounters the plates and commands a heading correction. The tote tips off while the vehicle recovers. |
| Delivery | main, 22.67–30.40 | The original run completes the crossing. The receiving check uses the final half-second and the parts' positions at 30.43 s. |
| Return and shutdown | landing, 30.43–36.63 | The drone descends near the dispatch bay, reaches the floor at 34.224 s and receives zero motor commands at 34.226 s. |

## Limits and rendering choices

* The simulation advances at 2 ms intervals. Cameras use timestamps from `shots.py`. The packer interpolates recorded generalized coordinates with MuJoCo position differencing and integration, then calls forward kinematics. The two logged rays are projected onto overhead frames. In the front view, a marker uses the most recent 100 Hz beam that returned a hit.
* In the rough-track reruns the recorded generalized positions and velocities match through 19.110 s. The local speed setting changes for the approach and crossing. The 1.80 m/s run reaches 1.76 m/s inside the reported zone, with bumps and a steering correction close together. The flat run with the same setpoint delivers all six parts. These observations do not establish a universal tipping speed. See [step-size sensitivity](../SENSITIVITY.md).
* The cutaway hides the near side of the tote for the camera only. The normal to the bin floor and the axis of the 19 mm radius, 15.7 mm half-height cylinder determine the clearance of bearing 4. The marker projects its lowest point onto a plane 2 mm above the tote origin. Soft contact can give a negative signed distance, displayed as zero. At 19.756 s the gap reaches 3.5678 mm while the bearing still touches adjacent objects.
* The landing starts from the same state and continues the integrated shaft angles. The four angles come from the logged RPM and the rotor order in [motors.py](../../flight_lab/motors.py). The short virtual rotor exposure and 24 fps sampling can make the blades appear to stand still or spin backwards. Use logged RPM for speed.
* This is a simulated warehouse with ideal feedback and simplified contact shapes. The painted labels, extra fixtures, lighting, lens effects and stereo Foley are presentation elements. The model uses ideal range tests and scheduled checks. No camera recognition, calibrated acoustics or hardware validation is claimed.

## Reproduction notes

`work/timeline.json` is in presentation order. The key `source_i` points to a numbered PNG in render order. Rendering uses half-open frame intervals. The shot of bearing 4 was added as a separate pass at source frames [1854, 1945) and goes immediately before source frame 1186. The encoder makes this edit automatically. The corresponding presentation interval is [1186, 1277).

Cycles used 14 samples per pixel at 1920 × 1080, four maximum bounces, Open Image Denoise, an AgX view transform and centered camera motion blur. The cover used 48 samples. The reference render split work across GPU workers. Frames [746, 1646) travelled in H.264 CRF 13 intermediates. The standalone workflow keeps all inputs as PNG. The final encode uses x264 slow at CRF 21.5, BT.709, 4:2:0 chroma and AAC at 48 kHz.

The original camera and sound code, factory decoration and cut are covered by the [project license](../../../LICENSE). The packer uses existing [warehouse assets](../../warehouse/assets) and the checked [Bitcraze Crazyflie 2 model](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2) from MuJoCo Menagerie. That model is MIT licensed, copyright 2024 whoenig. The generated render package includes its license and a source notice covering the separated rotor mesh. No cached third-party model files or Blender binaries are bundled with this source folder.

