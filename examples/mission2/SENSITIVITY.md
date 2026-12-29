# How sensitive is the overturned tote?

The tote overturned with the original controller at all three restart step sizes.
The number of parts touching the warehouse floor changed. In the **recorded**
run all six touched the floor at different times, but only one center passed
outside the tote's inner footprint during this clip. An upside-down tote can
trap parts against the floor. The cart tipped and recovered.

After generating the stress log, run this from the repository root.

```sh
python -m examples.mission2.sensitivity --runs runs/mission2
```

The script reads `stress.json` and the existing asset cache. Pass `--cache PATH`
for a custom cache. It prints a JSON report. [The reference output](sensitivity.json)
uses MuJoCo 3.3.7. No rendering or download is required.

## One recorded clip and six local restarts

The window is 19.420 to 21.400 s of simulated time. The first row recomputes
geometry and contacts from logged states with no integration. The other rows
start from the same pre-impact positions, velocities and crossing phase.
The controller still updates the cart every 10 ms. The trolley retains wheel
feedback. Aircraft motor commands and wind are held between recorded samples.
The saved log omits solver warm starts, so even the 2 ms restart can diverge.
No restart predicts a unique impact sequence.

The original controller sets the forward command to zero at absolute heading
error of at least 0.15 rad. The keep-speed variant disables only that cut in
the 1.8 m/s command zone and retains steering. Actual speed is dynamic.
Tilt is the angle between each body's local up axis and vertical.
Times are first sampled contacts or threshold crossings, in seconds.
Counts are distinct parts with at least one floor contact in the window.

| Run | Step ms | Wheel on plate | Tote past 90 deg | Peak cart tilt | Peak tote tilt | Floor count |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recorded | 2 | 19.578 | 20.030 | 47.25 | 175.40 | 6 |
| Original | 2 | 19.578 | 20.056 | 46.18 | 177.31 | 6 |
| Original | 1 | 19.577 | 20.089 | 30.60 | 172.61 | 4 |
| Original | 0.5 | 19.5755 | 20.0565 | 31.30 | 174.00 | 4 |
| Keep speed | 2 | 19.578 | 20.682 | 15.49 | 166.28 | 6 |
| Keep speed | 1 | 19.577 | - | 15.25 | 21.62 | 0 |
| Keep speed | 0.5 | 19.5755 | 20.4935 | 16.67 | 105.66 | 6 |

The original forward command first reaches zero at 19.710 s in every row
using that rule. Changing this rule reduces peak chassis tilt here. The
tote still overturns in two of the three altered runs. These data leave both
the exact spill outcome and any proposed safe speed unresolved.

## How much can collision shapes overlap?

Peak negative contact distances in millimetres, taken over the same window,
measure soft-contact overlap. They are numerical diagnostics, not measured
material deformation. Cart includes the chassis, supports and wheels.

| Run | Step ms | Part-wall | Part-base | Part-part | Wheel-plate | Cart-floor |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recorded | 2 | 2.70 | 2.65 | 3.70 | 1.87 | 7.62 |
| Original | 2 | 2.43 | 1.63 | 3.31 | 1.87 | 7.86 |
| Original | 1 | 1.78 | 1.23 | 2.51 | 1.94 | 4.04 |
| Original | 0.5 | 1.65 | 2.42 | 3.26 | 1.87 | 6.82 |
| Keep speed | 2 | 1.69 | 1.84 | 1.89 | 2.22 | 5.65 |
| Keep speed | 1 | 1.42 | 2.57 | 2.05 | 2.03 | 5.49 |
| Keep speed | 0.5 | 1.66 | 3.23 | 2.77 | 2.01 | 5.30 |

At 20.114 s in the recorded clip the center of bearing 0 first leaves the
65 by 50 mm half-widths of the cavity in tote coordinates. The lowest point
of its collision cylinder is then 0.30 mm above the 35 mm rim. This is a
sampled geometric check. It cannot exclude inter-step overlap or establish
precise clearance. The largest recorded cart-floor overlap occurs during
recovery at 20.426 s. The contact model has no hardware calibration.
