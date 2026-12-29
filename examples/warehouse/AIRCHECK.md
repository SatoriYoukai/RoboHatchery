# What the warehouse flight simulates

This check covers the opening warehouse run and the cargo test, which both use collective thrust and moments. The [feedback experiment](../flight_lab/README.md) at the end of the film uses a separate four-motor model.

The 27 g Crazyflie flies under closed-loop control in the cart's MuJoCo world. Its rigid body experiences gravity and passive fluid forces. The controller commands total thrust and three body moments directly. The propeller animation illustrates rotation. Blade aerodynamics, motor response, propeller wash and ground effect are outside this model.

## Reproduce the check

From a source checkout with the package installed, run the following command. Use `--fetch` for the first run with an empty cache. Omit it for offline runs. Use `--cache PATH` for a custom Menagerie cache.

```sh
python -m examples.warehouse.aircheck --fetch
```

Compare `runs/warehouse/aircheck.json` with the [recorded result](aircheck.json). The [check](aircheck.py) runs without a renderer. It holds the cart's wheel commands at zero, starts a fresh simulation for each flight and samples position every 2 ms for 9.2 s. Both flights follow the same reference with feedback active. The controller can change its commands in response to the state.

| Measurement | Default air | Passive fluid forces disabled |
| --- | ---: | ---: |
| Density (kg/m³) | 1.225 | 0 |
| Dynamic viscosity (Pa·s) | 0.000018 | 0 |
| Peak aircraft fluid force (mN) | 1.776 | 0 |
| Height at 4.2 s (m) | 1.498924 | 1.499881 |
| Detected obstruction | North | North |

The largest distance between the two aircraft positions at matching times was **11.45 mm at 2.488 s**. The gap was 1.57 mm at the survey and 1.56 mm at the end. These are differences between two simulations. No measured flight data were used to estimate real-world accuracy.

The compiled model has zero wind and no active per-geometry fluid coefficients. MuJoCo's [inertia model](https://mujoco.readthedocs.io/en/3.3.7/computation/fluid.html#inertia-model) estimates drag and viscous resistance from mass and inertia. We measured the linear and angular components of `qfrc_fluid` at the aircraft free joint separately. Turning both fluid parameters off leaves the direct thrust actuator available, so the second flight tests passive drag only. In a separate check with default air and all actuator commands zero, the craft dropped **49.89 mm in 100 ms**.

## Control and sensing

The [pilot](pilot.py) reads the simulator's exact pose and velocity. It combines trajectory feedforward with proportional and derivative feedback for position and attitude. It runs in Python without onboard firmware, sensor fusion or an individual motor mixer. The [cart controller](run.py) uses the simulated cart pose, two wheel velocity servos and a forward range ray. The loose bin moves through contact and friction.

At 4.2 s the drone's survey camera centre supplies the ray origin, about 2 cm below the body. [Two ideal rays](run.py) point toward known aisle centres in world coordinates and test group 0 geometry. A return more than 8 cm short of the expected floor range flags the aisle. With default air the north beam hit the pallet seam at 1.23793 m and the south beam reached the floor at 1.63622 m. The camera images are for replay. Neither controller reads image pixels.
