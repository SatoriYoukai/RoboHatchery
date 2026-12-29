# Four motors in the warehouse

[Recorded results](results.json) · [Source and calibration notes](SOURCES.md) · [Independent checks](AUDIT.md) · [Offline interactive report in Chinese](report.zh-CN.html)

Do four motors reproduce the original flight? They do with an instantaneous response on this route. A 72 ms motor time constant increased position error at inspection from **1.79 to 3.80 mm** in still air. Both passed the 10 mm check. With 40 ms of delayed state feedback, the direct controller still passed while the 72 ms rotor simulation missed its target by **2.79 m** and contacted the shelf deck about 6.19 s into the run.

The aircraft starts at a level hover, crosses the central storage rack, checks the two aisle centres at 4.2 s and returns to its initial hover at 9.2 s. Wheel commands are zero throughout. These flight trials isolate aircraft behaviour from the [cart dispatch comparison](../warehouse/README.md).

## Reproduce from a source checkout

```sh
python -m pip install -e ".[test]"
python -m examples.flight_lab.run --fetch
python -m examples.flight_lab.film
python -m examples.flight_lab.report --out report.zh-CN.html
python -m pytest -q tests/test_flight_lab.py
```

Only the Menagerie model is downloaded. Omit `--fetch` after the cache is populated. The first two experiment commands accept `--cache PATH`. With a custom cache, set `ROBOHATCHERY_CACHE` to that root for the tests. All commands run without rendering, and no hardware interface is involved.

## Measure the distinction

Each of the 17 cases is deterministic. Position passes require both scheduled position errors below 10 mm and no body contact. Peak path error and the raw two-beam label are separate diagnostics. The first 12 cases include hover, the original trajectory, crosswind, feedback lag, an RPM cap and an unspun start. Five follow-ups explore the failed 40 ms feedback case. The [audit](AUDIT.md) details the sensitivity comparisons.

| Feedback delay | Direct | Four instantaneous | Four at 25 ms | Four at 72 ms |
| --- | ---: | ---: | ---: | ---: |
| 0 ms | 1.786 | 1.786 | 2.325 | 3.799 |
| 20 ms | 2.167 | — | — | 4.343 |
| 40 ms | 2.632 | 2.632 | 3.352 | 2789.592 |

Values are inspection error in millimetres, with unrun cells left blank. The 40 ms failure depends on the combined model and controller. It does not establish a general stability threshold. A 0.6 m/s crosswind pushed both direct and 72 ms cases just outside the tolerance. Starting with stationary rotors passed the checkpoints despite a peak path error of almost 230 mm.

The [motor model](motors.py) uses the same controller as the original. Its requested thrust and three moments retain the controller's limits. A separate, unstepped buffer provides feedback at the selected age while the reference clock stays current. In rotor trials only four shaft actuators act on the physical aircraft. Each receives an upward force from the square of its filtered RPM and applies a signed yaw reaction. MuJoCo computes the moment arm. The original total-thrust and moment actuators are absent from this model. Existing passive fluid forces remain active.

The shaft geometry, inertia, motor coefficients and response time come from different sources. The selected yaw torque per unit thrust is about **5.52 times** a published Crazyflie 2.1 estimate. RPM and thrust are simulated. This experiment has no joint hardware calibration, battery, per-blade airflow, rotor wash, state estimator or onboard firmware.

## Traces and cutaway views

The [runner](run.py) writes `runs/flight-lab/results.json` and one CSV per case. Each CSV row describes a 2 ms step. The position and error use the end time, motor RPM is the filtered value applied over that step, and the fluid force and contact checks come from the beginning of the step. The report records both endpoints of the first step with aircraft contact. RPM columns are empty for direct actuation.

The [film exporter](film.py) reruns the 20 and 40 ms feedback trials at the 72 ms motor setting. It saves `runs/warehouse/flight/delay20.json` and `delay.json`. Each frame carries time in seconds, world positions in metres, wxyz quaternions, wheel angles in radians and the four rotor speeds in RPM. The motor-to-visual index order is 2, 0, 1, 3. Rendered blade phase may be slowed for visibility.

The simulation checks the floor, task rack and pallet. Outer workstations and cartons inside the rack are decorative. A cutaway can hide these items to show the physical deck. At 4.2 s in the failed trial the world-aimed probes returned the correct aisle label even though both targets fell outside the replay camera's horizontal field of view. This is a failed inspection. No image processing drives the controller.
