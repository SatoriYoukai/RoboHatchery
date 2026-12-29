# A route report goes stale

[Watch the film](https://satoriyoukai.github.io/RoboHatchery/mission2/?lang=en) | [Recreate the film](cycles/README.md) | [Measured runs](results.json) · [Step-size sensitivity](sensitivity.json) · [Aircraft parameter sources](../flight_lab/SOURCES.md)

A parts tug starts with six loose bearings in an open tote. A second trolley drives across its route after dispatch. The tug brakes, asks for a new aerial measurement, reverses and takes a lane with staggered cable protectors. At the receiving station the simulation checks all six parts in the tote. The load stays on the vehicle.

**The delivery passed at 30.43 s.** Disabling the brake led to contact at 6.960 s. Dropping the second report left the tug waiting. A separate high-speed run tipped the tote while the tug recovered its balance. These are different trials of one simulated scene.

## Reproduce

Run from a source checkout. Allow about 700 MB for all nine local motion logs. The first run retrieves the pinned aircraft files. After that, omit `--fetch`. For a nondefault aircraft cache pass the same `--cache PATH` to the runner, audit, sensitivity check and landing continuation.

```sh
python -m pip install -e ".[test]"
python -m examples.mission2.run --fetch --mode all
python -m examples.mission2.report
python -m examples.mission2.audit runs/mission2/main.json
python -m examples.mission2.audit runs/mission2/stress.json
python -m examples.mission2.sensitivity
python -m pytest -q tests/test_mission2.py
```

Use `--mode main` for the delivery alone. The report reads all nine logs and writes `runs/mission2/results.json`. The audit accepts any single run and can write its findings with `--out FILE`. The sensitivity check prints JSON and needs only the stress log. No rendering or physical devices are required.

## What triggers the detour

| Time (s) | Recorded event in the delivery |
| ---: | --- |
| 4.20 | From a hover above the rack, both rays reach the floor. The tug takes the preferred north lane. |
| 4.30 | The interfering trolley starts a scripted drive from y = 1.60 m toward y = 0.70 m. |
| 5.91 | The tug's forward range first falls below 0.40 m. At 0.398 m the controller requests a recheck and commands both wheels to stop on the same control tick. |
| 6.05 | Speed falls below 5 mm/s. The tug covered about 26 mm during braking. |
| 6.11–7.51 | A lateral wind pulse acts on the whole scene during repositioning. Peak speed of the wind is 4.5 m/s at 6.81 s. |
| 10.11 | A ray from the new viewpoint hits the trolley rim at 1.038 m. The south ray reaches the floor at 1.757 m. A stopped tug with this report starts backing out. |
| 12.09–16.75 | The tug crosses to the south approach. |
| 20.592, 21.684, 22.662 | First tug contact with each successive pair of plates. |
| 26.05, 29.43, 30.43 | Final approach starts, the tug enters settling range, then the acceptance window closes. |

The flight controller takes the request time from the first range alert. The second scan is scheduled 4.2 s after that request. During this interval peak roll was 13.11° with wind and 1.53° without. Peak distance from the moving reference was 151.71 mm and 1.45 mm respectively. By the scan, tracking error was below 0.1 mm in both cases. The aircraft then flies to a lower south viewpoint and returns to its starting hover. These errors describe exact simulated state feedback.

[Route logic](run.py) uses known waypoints and 100 Hz steering. Only the north approach has the forward range check. It casts horizontally at 0.10 m height, 0.161 m ahead of the tug origin. Two ideal rays from the actual survey camera origin aim at known floor coordinates (0, ±0.70, 0). A first hit more than 8 cm short signals occupancy. Only group 0 geometry contributes. These probes sample two points in the lanes. They cannot certify an entire route clear.

The “blind” trial logs the same alert and request but keeps driving instead of braking. The “lost” trial suppresses the recheck packet and waits through the end of its test at 11.12 s. Only a stopped tug with a north occupied and south clear report may reverse. Packets otherwise arrive immediately. The controller uses no camera pixels, SLAM or radio model. In a virtual check at 10.11 s, rays from the original 4.20 s viewpoint also saw the north rim at 1.202 m and the south floor at 1.636 m. These experiments establish how the tug uses the report, without establishing a need to fly.

## Speed and cargo stability

The route, wind and feedback laws are identical across these six cases. The entire state history of generalized positions and velocities matches through 19.110 s, when the first speed command changes. Each flat case removes only the plates and their ramps. Requested forward speed applies over x in [−0.95, 0.80) m in the crossing phase, subject to steering and braking. Compare peaks by cart origin position, −0.65 ≤ x ≤ 0.65 m. Tilt is the angle between local and world verticals.

| Run | Road | Setting (m/s) | Peak speed (m/s) | Peak tilt | Parts passing at end | Delivery |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| main | Raised | 0.35 | 0.453 | 7.40° | 6 | Pass |
| flat | Level | 0.35 | 0.350 | <0.01° | 6 | Pass |
| fast | Raised | 1.50 | 1.506 | 10.42° | 6 | Pass |
| flat_fast | Level | 1.50 | 1.506 | 0.04° | 6 | Pass |
| stress | Raised | 1.80 | 1.759 | 47.25° | 0 | Failed |
| flat_stress | Level | 1.80 | 1.797 | 0.06° | 6 | Pass |

During the 1.50 m/s raised run the tote centre moved up to 5.52 mm vertically and 17.24 mm laterally in the deck plane relative to its position at zone entry. The measurements use the rotating tug frame, so pitching of the whole vehicle alone cannot produce the displacement.

In the 1.80 m/s raised run the first wheel touched a plate at 19.578 s. At 19.710 s the yaw error reached the 0.15 rad steering gate, which sets forward command to zero while steering continues. The tote first touched the floor at 19.994 s. The tug tilted 47.25° at 20.102 s (peak roll 36.23° two milliseconds later) and recovered to within 2° of upright by 20.404 s. **The tote overturned.** All six parts registered floor contacts between 20.116 and 21.136 s. Some remained under the inverted tote. A floor contact alone cannot show that a part escaped. At the 34 s timeout no part passed the settled-load test.

[Contact sensitivity](SENSITIVITY.md) checks the 19.42–21.40 s interval starting from the recorded state without solver warm-start history. The original control law tipped the tote at each tested integration step (2, 1 and 0.5 ms). Six, four and four parts respectively touched the floor during these short branches. Removing the steering speed cut produced mixed outcomes. Peak soft-contact overlaps in the recorded interval included 2.70 mm against the tote wall and 7.62 mm between a tug support and the floor on recovery. Impact peaks and individual contacts depend on the solver, timestep and controller. This is one stress test. It gives no universal speed limit.

## Physical scope and acceptance

- [One MuJoCo model](world.py) integrates all bodies at 500 Hz. A [four-wheel trolley](shop.py) follows a trapezoidal velocity profile with torque-limited wheel servos. The [tug](rough.py) has two powered wheels, low-friction spherical supports and no suspension. Three pairs of 7 and 19 mm high plates have 35 mm ramps. The tote (130 g) and all six bearing proxies (20 g each) have independent free joints. Solid cylinders approximate the parts. The floor, rack hulls, trolley, ramps, wheels, loads and aircraft use collision geometry. Cosmetic labels, outer stations and rack contents are scenery.
- [Aircraft control](air.py) starts from hover. Four separate hub forces and signed reactions follow [filtered motor RPM](../flight_lab/motors.py) squared, with a 72 ms time constant and per-motor limits. The wind enters MuJoCo passive fluid dynamics for the entire scene. The model combines parameters from different sources, including a yaw coefficient about 5.52 times one published estimate. It omits firmware, sensor noise, blade aerodynamics, downwash and battery dynamics. There is no joint hardware calibration.
- [Acceptance](report.py) requires the settling phase. Across the last 0.5 s the horizontal tug and tote errors must stay within 40 and 60 mm of (1.45, 0) m, planar tug speed below 5 mm/s and tote height above 120 mm. Recorded tug contact with the rack or trolley, aircraft contact or any dropped-load floor contact fails the run. At the final sample, the [inspection](rough.py) checks each oriented cylinder against the interior half-widths of 65 and 50 mm and the lip at 35 mm using a 2 mm tolerance. The bottom must be within 2 mm of the 2 mm support plane. All six must pass. These are simulated geometric checks. The receiving station does not unload or test the parts for damage.

## Data and attribution

Each `runs/mission2/<mode>.json` contains events, first incident contacts, forward ranges, final inspection and a dense `frames` array. Each frame records the incoming state at time `t` in seconds and the commands applied for the next 2 ms. The controller advances the RPM filter before applying that step's forces. Positions are metres in a Z-up world. Body poses append a wxyz quaternion. Wheel angles accumulate in radians. Motor indices correspond to visual hubs 2, 0, 1, 3.

The logger copies `qpos` and `qvel` before integration. The poses, contact loads and acceleration retained after `mj_step` describe the pre-integration configuration. First contacts are first reported solver samples. The `crossing_N` map sums normal force by plate geometry, opposing body and opposing geometry ID. `cart_az_m_s2` is vertical generalized acceleration in world coordinates. The [audit](audit.py) starts from the model's initial state and reapplies only logged actuator commands and wind. It reproduces positions and velocities exactly in the recorded environment. Small numerical differences on other builds may affect later contacts.

Original procedural geometry and code use the [project license](../../LICENSE). The [pinned Crazyflie 2 model](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2) is MIT licensed, © 2024 whoenig. The [loader](../warehouse/world.py) verifies downloaded assets against the [manifest](../../robotfoundry/menagerie_lock.json). Its [upstream license](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2/LICENSE) accompanies the cached files.

## Optional landing after acceptance

[Touchdown checks](landing_results.json) · [Continuation code](landing.py)

```sh
python -m examples.mission2.landing
```

This command requires the local `main.json` and cached model. It replays all 15,216 incoming states and commands, checking positions and velocities at each step. The same model, state and solver history continue the run with the last applied rotor speeds. A smooth descent reference takes the vehicle toward the floor below its starting hover at (−1.10, 0) m. The tug remains parked. Neither the model nor the nine delivery records change.

The original aircraft collision meshes first carried a positive floor load at 34.224 s, at a speed of 0.0559 m/s. The motor commands went to zero one physics tick later. The RPM filter decays exponentially. All shafts dropped below 1 RPM at 34.916 s and 0.001 RPM at 35.414 s. The first accepted contact must occur below 0.10 m/s. Over the last 0.50 s of the continuation, acceptance requires more than 0.20 N total normal support, less than 10 mm horizontal error, tilt below 5°, translation below 5 mm/s, angular speed below 0.01 rad/s and every rotor below 0.001 RPM. All six parts must still pass inspection. This uses exact contact feedback and has no near-ground aerodynamic correction.

`runs/mission2/landing.json` repeats the last delivery frame at 30.430 s for alignment and adds 3,100 frames through 36.630 s. Omit the repeated frame when joining the two logs. The added frames include normal forces in newtons by aircraft collision mesh. The command also writes `landing_results.json`.

On Windows with MuJoCo 3.3.7 and NumPy 2.2.6, Python 3.10.11 reproduced every value in the saved landing report. A Python 3.12 rerun gave the same event times and verdict. Five floating-point values differed by less than 6e-17 in their recorded units.

## Try a controller change

Can you deliver the six parts over the raised plates sooner than the 0.35 m/s run? Change only the speed command in the crossing. Keep the same initial state, observation inputs, controller update rate, 34 s budget and delivery checks. Repeat the comparison on flat ground. Report the time to acceptance, peak roll and pitch, first floor contacts and final load count for both controllers on both surfaces. Include your code revision, commands, environment and attribution with the [contribution](../../CONTRIBUTING.md).
