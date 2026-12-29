# Reproduce the 44-second RoboHatchery film

One silent 1080p H.264 film combines a route comparison and two independent stress tests. It uses recorded MuJoCo body poses, wheel angles and simulated motor speeds. The lighting, ceiling fixtures, material finishes, camera moves, depth of field, motion blur and color grading are for presentation. The images never enter the controller. Propeller motion illustrates rotation and does not encode motor RPM.

## Generate the inputs

From a source checkout, use Python 3.10 or later in an isolated environment. The first simulation can retrieve the verified Crazyflie assets. Omit `--fetch` when cached. To use a non-default cache, pass the same `--cache PATH` to all four Python modules.

```sh
python -m pip install -e ".[video]"
python -m examples.warehouse.run --fetch
python -m examples.warehouse.film_export
python -m examples.flight_lab.film
python -m examples.warehouse.cycles.prepare
```

The last command copies an offline rendering kit to `runs/warehouse/cycles/`. It exports visible geometry from the same assembled MuJoCo model, reuses warehouse textures and records the aircraft source and MIT notice. It reads these files under `runs/warehouse/`.

| Files | Role |
| --- | --- |
| `local.json`, `fresh.json` | 50 Hz route trajectories |
| `results.json` | All nine route outcomes, including the 1.5 m fixed probe |
| `cart/normal.json`, `cart/slip.json` | 500 Hz cargo comparison |
| `flight/delay20.json`, `flight/delay.json` | 500 Hz four-motor comparison and motor RPM |

## Render and encode

Use Blender 4.5.9 LTS on PATH. Run all commands below from the generated directory. OptiX was used on NVIDIA GPUs. Add `--device CPU` after `--` to use CPU rendering. The first invocation checks a single frame. The remaining calls produce the complete film.

```sh
cd runs/warehouse/cycles
blender -b --factory-startup --python-exit-code 3 -P render.py -- --pick 76 --width 960 --samples 8 --out check
blender -b --factory-startup --python-exit-code 3 -P render.py -- --case main
blender -b --factory-startup --python-exit-code 3 -P render.py -- --case normal
blender -b --factory-startup --python-exit-code 3 -P render.py -- --case slip
blender -b --factory-startup --python-exit-code 3 -P render.py -- --case delay20
blender -b --factory-startup --python-exit-code 3 -P render.py -- --case delay
blender -b --factory-startup --python-exit-code 3 -P render.py -- --case cover
python encode.py
```

The output files are `delivery/warehouse-cycles-zh.mp4` and `delivery/warehouse-en.vtt`. Existing files with those names are replaced. On Windows the titles use Microsoft YaHei, Consolas Bold and Bahnschrift. The script also looks for Noto Sans CJK and DejaVu Sans. It redistributes no font files. For a shard, `--start N --end M` includes N and excludes M. The main cut uses frames 0–479 and each of the four comparison panels uses 0–131. The cover uses the pose at main frame 2 from another camera.

Cycles uses 20 samples per pixel for motion, 64 for the cover, four maximum bounces, Open Image Denoise and AgX. The release used H.264 intermediates at CRF 13 for the last five route shots and both flight panels during distributed rendering. The commands above keep PNG throughout and use CRF 20 for the final film. GPU arithmetic, denoising, font selection, intermediates and codecs can change pixels.

## Read the clocks

The shot list in `render.py` gives exact first and last simulation times. Positions and wheel angles are interpolated linearly. The free aircraft, cart and bin rotations use quaternion spherical interpolation. Simulation clocks jump at trial switches and editorial cuts.

| Film seconds | Simulation seconds and interpretation |
| --- | --- |
| 0–2.5 | Aircraft-report trial at 0.32–2.47 s |
| 2.5–8.5 | Local trial at 0.12–4.88, 4.88–6.18 and 6.18–12.93 s |
| 8.5–20 | Report trial at 2.47–4.50, 4.50–8.60, 8.60–13.68, 13.68–19.88 and 19.88–32.62 s |
| 20–26 | Final overview held for the three north-blocked results |
| 26–33.5 | Independent cart reruns at 0.92–1.742 s, then a 2 s hold |
| 33.5–41 | Four-motor reruns at 2.25–3.62 and 5.85–6.192 s, then a 2 s hold |
| 41–44 | Title over a single-frame render |

The route trials use aggregate thrust and moments. Both fly the aircraft. The cart either leaves immediately or waits 4.20 s for two ideal range checks. Its local range sensor remains active. The fixed probe at 1.5 m reports immediately. These results apply to the filmed layout. In both tested layouts with the north aisle open, waiting cost 4.20 s. See [the nine trials](../README.md).

The cart tests change only the sliding friction coefficient between the 250 g bin and its deck from 1.0 to 0.005. Wheel-ground friction remains 1.0. The readouts are horizontal center offsets. The last sample is 2 ms before the first recorded bin-floor contact. See [cart checks](../CARTCHECK.md).

The flight tests use four motors with a 72 ms time constant and 20 or 40 ms feedback delay. The cutaway removes the front rack panel and decorative cartons from view only. The 40 ms run leaves the decorated area in the omitted interval. The outer scenery has no collision geometry. The RPM curves show simulated motor history including the skipped time. The final freeze marks the first recorded rack-deck contact at 6.192 s. The passing label comes from the full 20 ms trial. See [the flight model](../../flight_lab/).

Original project files use the [repository license](../../../LICENSE). The loader reads Crazyflie 2 from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2) under its MIT license. The generated kit retains that notice in `package/CF2_LICENSE`. The propeller visual is split into four meshes.
