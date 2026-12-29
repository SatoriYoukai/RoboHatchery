# How the warehouse cart moves

A wheel speed command drives a hinge through a velocity servo capped at
0.16 N m per wheel. Contact between two rigid cylinders and the floor
provides traction. The six free chassis coordinates receive no direct
actuator force in any sampled physics step. Two low-friction spheres fixed
to the frame serve as skids. The 250 g bin has its own free joint.
The parts drawn inside it move with the bin.

## Reproduce

Run [cartcheck.py](cartcheck.py) with the
same checkout, dependencies and verified aircraft cache as the film.
Run from the project root. Pass `--cache PATH` for a non-default cache.

```sh
python -m examples.warehouse.cartcheck --out runs/warehouse/cartcheck.json
```

The check runs the existing north-blocked local controller and aircraft
on CPU, with a fresh model per case. The reference run takes 40.03 s of
simulated time. Failed runs reach the 55 s budget. See [all seven
records](cartcheck.json).

| Controlled change | Effective wheel / floor friction | Outcome |
| --- | ---: | --- |
| None | 1.0 | Round trip, 11.2197 m. Peak bin offset 0.38 mm |
| Limit both wheel torques to zero | 1.0 | No travel |
| Set tire friction alone to 0.001 | 0.9 | Round trip, 39.56 s |
| Set both tires and floor to 0.001 | 0.001 | 12.6441 m rim travel, 0.08 degrees cumulative yaw and under 0.1 mm center travel |
| Set bin and deck friction to 0.005 | 1.0 | Bin hits floor at about 1.75 s |
| Suppress the cart's forward range return | 1.0 | Chassis hits pallet board 0 |
| Override wheel commands with 5 rad/s for 1.5 s, then zero | 1.0 | Chassis hits the west rack end |

The contact records show which coefficient actually reached the solver.
For tires and floor the priorities match, so the larger sliding coefficient
wins. The higher-priority skids retain 0.005 throughout, including during the
low-traction test. Tire and skid contacts remain active. With slippery tires
and floor, peak tangential force at a single tire contact fell from 8.29 N
to 0.0041 N. The bin test changes both surfaces of its interface. A rigid
box represents the chassis and its top face is the physical deck.

## Reading the measurements

- `wheel_rim_m` averages the two absolute rim travel distances. Turning
  also rotates the wheels. To account for yaw, `rolling_error_m` compares
  each signed wheel arc with forward travel plus or minus half the track
  width times yaw change. It sums the absolute discrepancies at 50 Hz and
  averages the two wheels. In the low-traction run, the discrepancy was
  12.6439 m. This planar diagnostic also includes sampling and pitch effects.
- `peak_offset_m` is the runner's largest horizontal bin-to-chassis center
  separation at 100 Hz. After a fall it includes movement apart on the
  floor. The two fields ending in `step_end_s` label the end of the first
  2 ms step reporting each event. After `mj_step`, contacts and world
  positions still describe the pre-integration evaluation. Time, joint
  positions and velocities have advanced. For the slippery deck, the first
  sampled offset above 5 cm was at 1.370 s and the first reported floor
  contact was at 1.744 s. Their step-end labels are 1.372 s and 1.746 s.
  The exact threshold-crossing and impact times are unresolved.
- The rack and pallet have collision boxes. Outer furniture and decorative
  details have no collision response. Separate forced-impact trials check
  collision detection. They are not part of the filmed route.
- The slippery-deck trial reached 9.90 mm of solver overlap. It demonstrates
  cargo loss in the model. Impact forces and timing lack hardware
  calibration. The controller uses exact pose and ideal range rays. There
  is no tire deformation, suspension or measured motor model here.
