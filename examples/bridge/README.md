# Walk a 43-actuator G1 with a 29-output ONNX policy

The [MuJoCo Playground policy][weights] drives a 29-joint G1. We applied it to the
[Menagerie G1 with articulated hands][target] in a six-second straight-line test.
Matching joint names alone produced a fall. Changing only the proportional and
derivative gains on the 29 mapped servos let the same robot walk **3.40 m**.
At a higher command speed it stayed up but veered **3.27 m** off course.

[![Two simulations of the same G1, showing a fall with stock gains and walking with adapted gains](../../docs/media/walk.jpg)](../../docs/media/walk.mp4)

[Watch the comparison](../../docs/media/walk.mp4) · [Inspect the measured results](report.json) · [Read the adapter](walk.py)

## Reproduce from the repository root

```sh
python -m pip install -e ".[bridge]"
python -m catalog plan g1-bridge
python -m examples.bridge.walk --fetch --check --report runs/walk.json
```

The simulation runs on CPU. The first fetch needs about 37 MB for both models,
the 903,543-byte ONNX file and the licenses. Repeat without `--fetch` for
offline use. The default cache is `~/.cache/robotfoundry`, shared with the
[body demos](../../docs/bodies.md). Override it with `--cache PATH`.
Every asset is checked against a pinned SHA-256 digest before use.
No upstream Python scripts are downloaded or imported.

Already using the catalog? Download the weights separately and pass them
through the same digest check. The adapter will fetch any missing body files.

```sh
python -m catalog fetch g1-policy --remote --out runs/registry
python -m examples.bridge.walk --fetch --policy runs/registry/g1_policy.onnx --check
```

Optional rendering requires an OpenGL context. Use the same cache and policy
arguments as above if you changed them. The video replays recorded joint and
root coordinates from the two 0.5 m/s Menagerie trials. Each camera tracks its
own pelvis. The stock view freezes at termination and the last frame holds
for one second.

```sh
python -m pip install -e ".[bridge,video]"
python -m examples.bridge.walk --video runs/walk.mp4 --poster runs/walk.jpg
```

## What passed

Each trial starts from the [knees-bent reference pose][scene]. The pelvis is
free. MuJoCo integrates gravity and contact with a level floor. No support,
base forces, scripted footsteps or training are involved.

| Body and servo setting | Command | Elapsed | Forward | Peak absolute drift | Minimum pelvis height | Result |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Playground reference, 29 | 0.5 m/s | 6.00 s | 3.505 m | 0.260 m | 0.707 m | Pass |
| Menagerie, 43, stock | 0.5 m/s | 3.18 s | −0.536 m | 1.682 m | 0.480 m | Fall threshold |
| Menagerie, 43, adapted | 0.5 m/s | 6.00 s | 3.405 m | 0.080 m | 0.705 m | Pass |
| Menagerie, 43, adapted | 1.5 m/s | 6.00 s | 5.494 m | 3.274 m | 0.653 m | Short and outside lane |

RoboHatchery checks these local task criteria every 20 ms or at the finish.

- Complete 6 s with pelvis height at least 0.50 m. A lower sample ends the trial.
- Finish within 25% of commanded distance along world +x (3 m or 9 m).
- Keep absolute lateral displacement within 0.75 m throughout.
- Each foot site must rise to at least 8 cm and return to at most 5 cm at least
  three times. This measures foot motion and does not prove load transfer.

`--check` expects both slow passes, the stock fall and an upright fast trial
outside the lane. It exits nonzero on a changed outcome. Contact dynamics can
vary across machines. The values above describe single fixed starts with no
disturbances. The adapter and thresholds were developed on these trials.
They provide a regression check, without estimating a population success rate
or establishing hardware safety. This exercise does not test assembly.

For the [offline tests](../../tests/test_bridge.py), install `.[bridge,test]`
and run `python -m pytest tests/test_bridge.py`. Set the environment variable
`ROBOTFOUNDRY_BRIDGE_CACHE` to the root of a complete cache from the first
command sequence to include the physics test. It verifies that all 14 finger
servos and the target body's physical parameters stay unchanged.

## Policy contract

The local runner follows the [Playground observation and action layout][runner].
It replaces the joystick with a constant command and evaluates from time zero
at 50 Hz, holding targets for ten 2 ms simulation steps. The input is
`obs`, a float32 tensor with shape `[1, 103]`. Slices below are zero-based
and exclude the end index.

| Slice | Meaning |
| --- | --- |
| `0:3` | Linear velocity at the pelvis IMU in its local frame, m/s |
| `3:6` | Pelvis gyro in that frame, rad/s |
| `6:9` | World down unit vector expressed in that frame |
| `9:12` | Forward speed, lateral speed, yaw rate in m/s, m/s, rad/s |
| `12:41` | Joint positions relative to the knees-bent pose, rad |
| `41:70` | Joint velocities, rad/s |
| `70:99` | Previous raw policy output, initially zeros |
| `99:103` | Cosines then sines of two 1.5 Hz phases starting at 0 and π |

The float32 output `continuous_actions` has shape `[1, 29]`. Each target is
the reference pose angle plus 0.5 rad times the raw action, subject to
MuJoCo's actuator limits. See `policy_order` in [report.json](report.json)
for every joint name. The left fingers sit before the right arm in the target
model, so taking the first 29 controls would send arm commands to fingers.
The 14 finger targets retain the clipped `stand` values.

The adapter reads the reference proportional gains and uses the reference
viscous damping as the derivative gain on the target position actuators.
The resulting gain pairs are 20 and 1 on ankle pitch, 2 and 0.2 on ankle roll
and wrists, and 75 and 2 elsewhere. These gains act inside the target's
torque limits. Mass, inertia, joint friction, passive damping, collisions
and torque limits remain those of the Menagerie body. The target and
reference have different hands, foot geometries and contact models.

## Provenance

- Google DeepMind [MuJoCo Playground][weights] supplies the ONNX policy,
  [reference G1][ref], [scene][scene] and sensor declarations. Its repository
  uses [Apache-2.0][apache]. See the [upstream playback example][runner]
  for the original controller interface.
- [MuJoCo Menagerie][target] supplies the Unitree G1 with hands and meshes for
  both variants under the [Unitree BSD-3-Clause license](../../docs/licenses/unitree_g1.txt).
- [assets.py](assets.py) and [body_lock.json](../../robotfoundry/body_lock.json)
  record revisions and hashes. All third-party models and weights stay in the
  local cache or the specified catalog output. The clip is a local simulation.

[weights]: https://github.com/google-deepmind/mujoco_playground/blob/f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4/rss2025/mujoco_playground/experimental/sim2sim/onnx/g1_policy.onnx
[runner]: https://github.com/google-deepmind/mujoco_playground/blob/f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4/rss2025/mujoco_playground/experimental/sim2sim/play_g1_joystick.py
[ref]: https://github.com/google-deepmind/mujoco_playground/blob/f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4/rss2025/mujoco_playground/_src/locomotion/g1/xmls/g1_mjx_feetonly.xml
[scene]: https://github.com/google-deepmind/mujoco_playground/blob/f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4/rss2025/mujoco_playground/_src/locomotion/g1/xmls/scene_mjx_feetonly_flat_terrain.xml
[apache]: https://github.com/google-deepmind/mujoco_playground/blob/f295d3dd9d63c4f32fa79abc0a7e11e0da05c0a4/LICENSE
[target]: https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/unitree_g1/g1_with_hands.xml
