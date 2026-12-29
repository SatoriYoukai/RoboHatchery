# Humanoid and hand workbench

These optional exercises drive position actuators in MuJoCo. Each one runs independently of the gantry environment.

| Unitree G1 with hands | Wonik Allegro Hand V3, right |
| --- | --- |
| ![G1 raises its right forearm and moves the wrist and fingers](media/g1.gif) | ![Four fingers of the right Allegro hand curl and reopen](media/allegro.gif) |
| [Still image](media/g1.png) · 43 actuators | [Still image](media/allegro.png) · 16 actuators |

## Run an exercise

From the repository root with the project environment active, run

```sh
python -m pip install -e ".[video]"
python -m robotfoundry.bodies g1 --fetch --output runs/g1.gif
python -m robotfoundry.bodies allegro --fetch --output runs/allegro.gif
```

Choose a `.png` path for a single frame. Omit `--output` to run physics without a graphics context or the video extra. Rendering requires a working OpenGL backend. On Linux with EGL installed, try `MUJOCO_GL=egl` before starting Python.

The first fetch downloads the selected MJCF, meshes and license from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435). G1 needs about 31.5 MB and Allegro about 0.84 MB. The cache root defaults to `~/.cache/robotfoundry`. Pass `--cache PATH` to choose another location. The loader checks every file against [the lock file](../robotfoundry/body_lock.json) before compiling. Use `--fetch` to repair missing or corrupt files. Omit it for offline use.

## What the numbers mean

The CLI runs a 2.5 second cycle (1,250 steps at 2 ms) from the initial posture towards a target and back. It reports the largest absolute change in the measured angle of the joint with the largest commanded excursion. The reference runs used MuJoCo 3.3.7. Compare measured angles across runs. Minor differences in rendered pixel values can change the GIF file hash.

| Preset | Position coordinates / velocities / controls | Measured joint | Maximum change |
| --- | --- | --- | --- |
| `g1` | 50 / 49 / 43 | `right_elbow_joint` | 1.819 rad |
| `allegro` | 16 / 16 / 16 | `ffj2` | 1.040 rad |

* G1 starts from the upstream `stand` keyframe with its pelvis welded to the world. The demo sets the two thumb-1 angles and targets to ±1.0472 rad because the keyframe rounds them to ±1.05 rad. The floating base is present in the state. The support supplies balance.
* Allegro uses its fixed palm. It starts with the thumb base at 0.64 rad and flexes all four digits in free space.

These checks cover model loading, simulation and joint motion. They establish neither unsupported standing nor object grasping. The gantry policy commands Cartesian positions and a jaw opening in metres. Applying it to either body would require a mounted task scene, a mapping to joint commands, contact and success checks, and new evaluation runs. No hardware commands are sent.

## Use a model or add one

```python
from robotfoundry.bodies import load_body

# Once the assets have been fetched, these calls work offline.
original = load_body("g1")             # original floating-base MJCF
fixture = load_body("g1", bench=True)  # adds support and studio lighting
print(original.nu, original.neq, fixture.neq)  # 43 0 1
```

For scene composition, call `load_assets("g1")` from the same module. It returns a mapping of upstream paths to verified XML and mesh bytes. The checked license stays in the cache.

To add a Menagerie preset, check the model-specific license at the locked revision. Add the SHA-256 digest of the upstream license, XML and all referenced assets to the lock file. Keep the license text in [licenses](licenses/). Add a `Preset` to [bodies.py](../robotfoundry/bodies.py) with named joint position actuators, initial and target angles, and camera parameters (look-at XYZ, distance, azimuth, elevation). The demonstration assumes one scalar joint per actuator and finite control ranges. Extend [the tests](../tests/test_bodies.py) with the model dimensions, a probe joint and a minimum observed excursion.

To run the two cached-model integration tests, fetch both presets into the same cache and set the environment variable `ROBOTFOUNDRY_BODY_CACHE` to its root. Run `python -m pytest -q tests/test_bodies.py`. Without this variable only the offline manifest and cache tests run.

## Model and render credits

The PNGs and GIFs on this page were rendered locally with MuJoCo using the following third-party models. Their XML and meshes stay in the user's cache and are excluded from the repository. The project code license does not relicense these models. Keep the applicable notices with derived distributions.

* [Unitree G1](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/unitree_g1), copyright 2016–2023 HangZhou YuShu TECHNOLOGY CO.,LTD. (Unitree Robotics). [BSD-3-Clause notice](licenses/unitree_g1.txt) · [Upstream license](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/unitree_g1/LICENSE).
* [Wonik Allegro Hand](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/wonik_allegro), copyright 2016 SimLab. [BSD-2-Clause notice](licenses/wonik_allegro.txt) · [Upstream license](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/wonik_allegro/LICENSE).
