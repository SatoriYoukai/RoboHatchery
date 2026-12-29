# Does an overhead aisle check save time?

**Only when the cart would otherwise turn back.** A current report saves 7.53 seconds on the blocked north route. It adds four seconds on the other two layouts. A sensor fixed 40 cm above the floor gets the same information in all three cases and avoids the flight. Even a cart that always takes a wide detour on this open floor beats the serial flight by 0.67 seconds.

[Watch the replay](../../docs/media/airground.mp4) · [Read the results](report.json) · [Inspect the controller](ground.py) · [Try a depot map](#map-a-route-through-the-nav2-depot)

![Top view of measured cart trajectories around the same rack, with fixed and wide-route times below](../../docs/media/airground.png)

## Reproduce the comparison

From a source checkout with Python 3.10 or later, install the base package. The optional video step needs the video extra. The first experiment downloads the [MIT-licensed Menagerie Crazyflie](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2) only when you pass `--fetch`. Files are checked against the [lock](../../robotfoundry/menagerie_lock.json). Omit the flag for offline use after caching.

```sh
python -m pip install -e ".[video]"
python -m catalog plan airground-aisles
python -m examples.airground.run --fetch
python -m examples.airground.render
```

The run writes `report.json` and `traces.json` to `runs/airground`. The replay shows the three primary comparisons at 4× speed. The large numbers show full trip time and cart distance. Trace rows every 0.2 seconds give time since cart departure, cart x and y in metres, yaw in radians and bin x and y in metres.

## Travel time including the full flight

The cart normally tries the north aisle first. Each entry is one deterministic round trip in seconds, including a short stop at base. There is one shared flight trace and 15 separate cart runs.

| Actual aisle state | Cart alone | Current report | Outdated report | Fixed sensor | Wide detour |
| --- | ---: | ---: | ---: | ---: | ---: |
| North blocked | 39.95 | 32.42 | 43.95 | 28.42 | 31.75 |
| South blocked | 28.42 | 32.42 | 43.95 | 28.42 | 31.75 |
| Both open | 28.42 | 32.42 | 32.42 | 28.42 | 31.75 |
| Equal-weight mean | 32.26 | 32.42 | 40.11 | 28.42 | 31.75 |

If the probability of a blocked north aisle is *p*, a perfect report saves **11.53p − 4 seconds** on average against this north-first policy. It pays off above **34.7%**. Equal layout weights yield a loss of 0.16 seconds on average. This threshold assumes sequential flight and driving, unchanged lane states, perfect measurements and no additional latency. The three layouts give no estimate of blockage frequencies in a working plant.

[Start the cart during flight](PARALLEL.md) to test a separate timing policy and communication delays.

### What moves and what the robots know

- The cart uses velocity servos on two driven wheels and two low-friction skids. A free 250 g bin rests on the cart by contact. The controller reads the simulator's exact cart pose. A horizontal forward ray triggers a retreat below 45 cm as the cart drives toward a blockage. The cart uses the open aisle on its way back.
- The aircraft starts level at 0.4 m in a **separate** MuJoCo scene. A vertical thrust controller takes it to 1.502 m after two seconds and returns it to hover in two more. We require less than 1 cm position error and 2 cm/s translational speed at both endpoints.
- Two ideal world-aligned beams use the measured aircraft position over the centre of the cart scene. They aim at known floor points in the aisle centres. A return more than 8 cm short of the expected floor range flags that lane. The cart receives just the blocked lane list. The benchmark assumes shared coordinates and perfect localization. It omits camera perception, radio dynamics and physical interaction between vehicles.
- For an outdated report, the survey sees the opposite aisle blocked. If both aisles are now clear, the survey saw north blocked. This deliberately changes geometry between survey and dispatch.

### What would make height useful?

The fixed sensor and wide detour are follow-up controls. At 0.4 m a fixed sensor sees both aisles over the 0.22 m rack. The scene has no outer walls, so moving the north waypoints from y = 0.70 m to 1.10 m also avoids the pallet.

The separate `occlusion` diagnostic adds two 0.55 m high screens at the rack edges. All three layouts now give two short returns at 0.4 m, an ambiguous reading. Both the 1.5 m fixed sensor and the aircraft distinguish all three layouts correctly. This geometry rewards **height**. A stationary sensor remains sufficient. These are nine sensing checks only. They do not enter the driving results.

### Acceptance checks

The cart passes the dock waypoint and brings the same bin back. It **does not stop to unload**. Passing requires the bin centre within 6.5 cm horizontally of the dock and above 11 cm at the visit, no rack or pallet contacts, peak horizontal bin offset below 5 cm, final bin height above 11 cm and the cart within 5 cm of home below 2 cm/s after a settling interval. All 15 passed. See `dock_s` for time since cart departure and `total_dock_s` for time including any wait. North is +1, south −1 and clear 0.

## Map a route through the Nav2 depot

```sh
python -m catalog plan depot-scan
python -m examples.airground.depot --fetch
```

This independent CPU example uses the [Nav2 depot grid](https://github.com/ros-navigation/navigation2/tree/7d8a187fe539ee978d87b5462b31fd50cca1b879/nav2_bringup/maps) from [nav2_bringup, Apache-2.0](https://github.com/ros-navigation/navigation2/blob/7d8a187fe539ee978d87b5462b31fd50cca1b879/nav2_bringup/package.xml). The [script](depot.py) verifies the PGM and YAML against their SHA-256 digests. It uses the pinned trinary encoding and 5 cm grid spacing. Unknown cells block travel. A four-neighbour breadth-first search on the **full grid** requires a clear 9 × 9 square around the cart centre. The resulting 18.05 m path connects pixels (245, 194) and (570, 194), measured from the top left.

Along that path, 73 known poses supply 180 simulated range beams each, up to 2 m. Each beam reveals cells through its first non-free sample. The [result](depot.json) contains 27,541 observed free cells and 558 occupied cells. Inspect `runs/depot/path.csv` and `runs/depot/observed.pgm` after running. This check assumes exact poses and uses an existing grid for the simulated measurements. It does not run ROS, Nav2 controllers or SLAM.

Use `python -m catalog list --collection airground --verification source` to find the nine additional upstream examples, including ROS localization, mapping, delivery dispatch and Gazebo launch files. These links were checked against pinned source and license files. We have not executed those stacks.

