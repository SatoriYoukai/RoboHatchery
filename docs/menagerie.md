# MuJoCo Menagerie scenes

The [collection](../catalog/collections/menagerie.json) has **71 scenes from 69 model directories**. The Panda and xArm7 grippers also have standalone scenes. [G1 and Allegro](bodies.md) remain separate presets.

| Unitree H1 | Bitcraze Crazyflie 2 | Shadow DEX-EE |
| --- | --- | --- |
| ![H1 at reset](media/mj-unitree-h1.png) | ![Crazyflie at reset](media/mj-bitcraze-crazyflie-2.png) | ![DEX-EE at reset](media/mj-shadow-dexee.png) |

## Run one scene

Use the project environment. The first command lists IDs, categories and estimated download sizes offline.

```sh
python -m robotfoundry.menagerie
python -m robotfoundry.menagerie mj-bitcraze-crazyflie-2 --fetch
python -m robotfoundry.menagerie mj-bitcraze-crazyflie-2
```

Add `--output runs/drone.png` for a 640 × 480 view at reset with the video extra and OpenGL available. Physics only requires the base installation. Use `--cache PATH` to override the default `~/.cache/robotfoundry`. Each load checks every file. Only `--fetch` enables downloads or repairs.

```python
import mujoco
from robotfoundry.menagerie import load_scene

model = load_scene("mj-ufactory-lite6", fetch=True)
data = mujoco.MjData(model)
if model.nkey:
    mujoco.mj_resetDataKeyframe(model, data, 0)
mujoco.mj_step(model, data)
print(model.nq, model.nv, model.nu, data.time)
```

## Read the measurements

The [per-scene report](menagerie.json) records 100 steps per scene in MuJoCo 3.3.7 using keyframe zero when available, otherwise the model's default reset. Controls remain at their initial values. Each step checks finite positions, velocities and accelerations and rejects MuJoCo warnings. The run checks elapsed simulation time against the scene timestep. The initial clock can be nonzero.

* `nq`, `nv` and `nu` count position coordinates, velocity coordinates and controls. Free joints and scene objects can contribute to the first two.
* `peak_abs_qvel` is the largest absolute entry of the generalized velocity vector. Translational and rotational entries have different units. A stationary scene can report zero.
* `stepped` verifies simulation for the stated interval. A humanoid may fall under constant inputs. No balance, grasping, locomotion, policy performance or gantry compatibility has been evaluated.

The first loader failed for TALOS, Robotis OP3 and Lite6 because MuJoCo flattened identically named meshes from different directories. The loader now preserves their hierarchy in a temporary directory built from verified bytes. All three passed on replay. We checked the full collection from the pinned Git revision and repeated three downloads from an empty cache for Crazyflie 2, Lite6 and Unitree H1.

## Recheck a set

Run from the repository root. Choose a new output directory each time.

```sh
python -m examples.menagerie.refresh mj-ufactory-lite6 mj-unitree-h1 --fetch --out runs/two-scenes
python -m examples.menagerie.refresh --all --fetch --out runs/all-scenes
```

The second command can download about **1.58 GB** across 2,295 distinct files. Omit `--fetch` for a strict offline check. Add `--preview` to render eligible scenes. Each review directory contains fresh cards, evidence and license notices. A failure is listed separately, excluded from the new cards and signals a nonzero exit. The live catalog stays unchanged.

The test suite verifies the lock, cards, evidence, notices and PNG hashes offline. Set `ROBOTFOUNDRY_MENAGERIE_CACHE` to a fully populated cache root to replay the entire collection with `python -m pytest -q tests/test_menagerie.py`.

## Sources and rights

The scenes come from [Google DeepMind's MuJoCo Menagerie and its contributors](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435). The [lock](../robotfoundry/menagerie_lock.json) pins the revision, entry points, sizes and SHA-256 digests of required files. The collection omits two anatomical models and a standalone camera. It includes the dyna Taku, Hiwonder NexArm and Rainbow Robotics RBQ-10 folders present in the pinned tree and missing from the upstream gallery table.

The 70 preview images were rendered locally from the named scenes with camera and lighting adjustments. The report links each to its model, upstream license, [local notice](licenses/menagerie/) and digest. Stretch 2 uses the Clear BSD license and has no bundled preview. No upstream meshes, textures or scene XML are distributed. The project MIT license covers project code. Retain the applicable third-party notices and follow the linked model terms when reusing material.

Four upstream files contain the Apache 2.0 text followed by a separate three-clause BSD notice. The catalog uses `LicenseRef-Apache-BSD-Notices` for [Franka FR3](licenses/menagerie/franka_fr3.txt), [FR3 Duo](licenses/menagerie/franka_fr3_duo.txt), [FR3 v2](licenses/menagerie/franka_fr3_v2.txt) and [Flexiv Rizon4](licenses/menagerie/flexiv_rizon4.txt). The marker records both notices. Their file-by-file scope is unspecified. Do not infer a choice of licenses from this marker.
