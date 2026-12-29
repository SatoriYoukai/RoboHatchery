# Independent audit of the four-motor experiment

The film uses 50 Hz pose records for the opening and 500 Hz records for both later tests. Only its final flight comparison uses the four-motor model. The cargo test retains the opening flight controller.

The [tests](../../tests/test_flight_lab.py) concern the separate flight lab. The cart dispatch comparison uses direct thrust and moments. The separate delay trials use four motors.

## Reference quantities

The four bores were checked in the [Menagerie OBJ](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2/assets/cf2_0.obj). Each quadrant had 220 central vertices within 1 mm of its shaft. Taking the midpoint of their bounds gives the following centres in millimetres, at a common height of 12.953 mm.

| Motor | x | y | Roll | Pitch | Yaw |
| --- | ---: | ---: | --- | --- | --- |
| 0 | +32.0175 | −33.3620 | − | − | − |
| 1 | −33.2985 | −33.3615 | − | + | + |
| 2 | −33.2985 | +31.9540 | + | + | − |
| 3 | +32.0175 | +31.9560 | + | − | + |

The [CF2X model](https://github.com/utiasDSL/gym-pybullet-drones/blob/cb844bf22426e1ccbc3011a14c61f87e4887978f/gym_pybullet_drones/assets/cf2x.urdf) supplies assumed thrust and reaction coefficients of 3.16e-10 N/RPM² and 7.94e-12 N·m/RPM². The yaw signs follow the [body reaction convention](https://github.com/utiasDSL/gym-pybullet-drones/blob/cb844bf22426e1ccbc3011a14c61f87e4887978f/gym_pybullet_drones/envs/BaseAviary.py). The nominal 2.25 thrust-to-weight ratio yields a speed ceiling of 21,713.71 RPM.

**Calibration limit.** That URDF lists 39.7 mm arms and principal inertias of (1.4, 1.4, 2.17) × 10⁻⁵ kg·m². The Menagerie hub radii span 45.2–47.1 mm and the inertias are (2.3951, 2.3951, 3.2347) × 10⁻⁵ kg·m². The [Crazyflie 2.1 study](https://arxiv.org/pdf/2404.07837) reports a 72 ms motor time constant in Figure 2. Figure 7 gives a yaw torque per unit thrust of 0.004548 m. The lab uses 0.025127 m, about 5.52 times as large. This combination is a simulation assumption and has no joint hardware calibration.

## Tests and independent replay

Run `python -m pytest -q tests/test_flight_lab.py` with the warehouse and base packages on the Python path and `ROBOHATCHERY_CACHE` set to the verified Menagerie cache root. All 13 checks passed with MuJoCo 3.3.7. Missing assets cause skips.

- Each of the four single-motor inputs and an asymmetric combined input produced the expected six-component wrench on a tilted aircraft. The tests transform free-joint linear actuator forces into the body frame and compare the three forces and three moments with a separate sum of axial forces, lever-arm moments and signed reactions. The allocator matrix does not enter this prediction.
- The compiled rotor world has only four shaft actuators and two wheel servos. Only the rotor world advances in the rotor trials. A second state buffer computes the original controller's requests, retaining the original 0.35 N thrust and ±10⁻⁵ N·m per-axis moment limits by default. The 25× diagnostic changes the upstream moment clip only. Instrumentation verified the actual 10-step and 20-step state delays, absence of extra applied forces, state continuity and restoration of limits in the first 250 ms.
- The off-centre hubs require unequal speeds for trim. The aircraft remained stationary under the computed trim. The lower and upper command bounds, individual boundary cases and 72 ms exponential response in RPM all passed. At a 13,000 RPM step the model reaches 8,217.57 RPM after 72 ms. The lag is applied to speed before computing force.
- For a separate audit of the 17 CSV traces from the final run, each world was restarted with its specified wind and zero wheel commands. We applied the logged RPM squared times the thrust coefficient directly to the four sites, or the logged thrust and moments to the original actuators. We ran no feedback controller in this replay. Peak position discrepancy was below 5.25 μm for every moving trial. Replaying the rounded rotor hover speeds open loop produced 0.330 mm of drift. All three contact events repeated. These bounds describe the saved ten-significant-digit CSVs.

## Delay controls

The position check uses the 4.2 s and 9.2 s samples, each below 10 mm, with no prior contact. It does not bound the entire flight. An instantaneous ray match alone gives no guarantee of a successful inspection.

| Feedback delay | Actuation | Sample error (mm) | End error (mm) | Steps at upstream moment limit | Outcome |
| --- | --- | ---: | ---: | ---: | --- |
| 0 ms | 72 ms | 3.799 | 4.126 | 0 | Pass |
| 20 ms | Direct | 2.167 | 2.257 | 0 | Pass |
| 20 ms | 72 ms | 4.343 | 4.958 | 1,813 | Pass |
| 40 ms | Direct | 2.632 | 2.813 | 0 | Pass |
| 40 ms | Instant four motors | 2.632 | 2.813 | 0 | Pass |
| 40 ms | 25 ms | 3.352 | 3.619 | 1,010 | Pass |
| 40 ms | 72 ms | 2,789.592 | — | 2,896 | Rack deck at 6.192 s |
| 40 ms | 72 ms, 25× moment limit | 2,058.513 | — | 1,379 | Floor at 4.690 s |

In the 40 ms + 72 ms trial, pitch reached the upstream limit on 2,895 steps. No RPM request was clipped. The simulated range probes returned the right lane label from a position 2.79 m off target. Both rays were about 61° horizontally off the camera axis, beyond the 55.2° half-field of the 16:9 replay camera. The probes aim in world coordinates and ignore image bounds. The relaxed case still failed and clipped RPM requests on 195 steps. These comparisons identify a failure with the combined delays under this controller. They do not identify a universal stability threshold or a single cause.

The separate 65% RPM cap leaves at most 95.06% of the thrust needed to hover. This case contacted the floor at 0.800 s. Contact times refer to the beginning of the solver step. The corresponding CSV positions carry the end timestamp, 2 ms later. The unspun case passed both position samples despite 229.68 mm of peak error. In 0.6 m/s crosswind both direct and lagged trials completed with correct raw ray labels and both exceeded the position tolerance.
