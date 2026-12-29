# Aerial aisle check in a 3D warehouse

[Watch the demonstration](https://satoriyoukai.github.io/RoboHatchery/warehouse/?lang=en) · [Orbit the recorded scene](https://satoriyoukai.github.io/RoboHatchery/flight/?lang=en) · [Inspect all nine trials](results.json)

![Drone and loaded cart in a warehouse rendered with Blender Cycles](../../docs/media/warehouse-cycles-cover.jpg)

## What the film shows

Blender Cycles renders three separate MuJoCo experiments. The display cameras and lighting play no part in the controllers. The interactive replay covers the opening comparison.

| Experiment | What changes | How to check it |
| --- | --- | --- |
| Two routes through the warehouse | The cart either waits for a report or leaves immediately | [Compare travel times](#compare-round-trips) and [check the aircraft model](AIRCHECK.md) |
| A bin sliding off the cart | Change friction where the bin rests on the deck, keeping wheel traction unchanged | [Inspect the seven cart trials](CARTCHECK.md) |
| Delayed flight feedback | Two state delays in a four-motor model with a 72 ms motor response time constant | [Compare all 17 flight trials](../flight_lab/README.md) |

The opening and cargo experiments use collective thrust and moments. Only the final experiment replaces these with four separate rotor forces and keeps the cart stationary. These runs do not measure a real aircraft’s stability limit.

**The report saved 7.41 seconds in the filmed layout.** A pallet blocked the north aisle. The cart that relied on its forward sensor drove into that aisle and turned back. The other cart waited 4.2 seconds for the aircraft's report and drove directly south. Waiting cost 4.2 seconds in each layout where north was open.

A fixed sensor above the same rack could also see both aisles. A useful overhead view alone gives little reason to choose an aircraft here.

## Run the scene

From a source checkout, use a fresh Python environment. The first run retrieves the aircraft files and checks their SHA-256 digests. Subsequent runs can omit `--fetch`. Rendering requires OpenGL and the video extra.

```sh
python -m pip install -e ".[video,test]"
python -m examples.warehouse.run --fetch
python -m examples.warehouse.render --preview-only
python -m examples.warehouse.aircheck
python -m pytest -q tests/test_warehouse.py
```

The first command after installation runs all nine dispatch trials. Add `--film-only` to run just the two shown. The preview command renders MuJoCo keyframes for comparison. Use `--cache PATH` for a custom model cache. Tests look for the default cache or `ROBOHATCHERY_CACHE` and skip the aircraft checks when the aircraft files are absent.

To reproduce the additional experiments and export the high-rate motion records, run these commands from the same checkout.

```sh
python -m examples.warehouse.cartcheck
python -m examples.warehouse.film_export
python -m examples.flight_lab.run
python -m examples.flight_lab.film
```

The opening uses 50 Hz poses. Both later experiments use 500 Hz poses. The cart export contains 872 poses per case, from 0 to 1.742 seconds, ending just before the first reported floor contact in the slippery case. Its event list still describes the entire trial. The experiments each have their own simulation clock. See the [rendering instructions](cycles/README.md) to rebuild the film.

## Compare round trips

The same aircraft flies in every trial. We change which observation the cart uses and when it departs. Each cell is a single deterministic round trip in simulated seconds, including the wait before departure.

| Pallet position | Local sensor only | Wait for aircraft | Fixed at 1.5 m |
| --- | ---: | ---: | ---: |
| North | 40.03 | 32.62 | 28.42 |
| South | 28.42 | 32.62 | 28.42 |
| No pallet | 28.42 | 32.62 | 28.42 |

- **Local** leaves immediately and tries north first. At 5.66 s in the film it detects the pallet 0.446 m ahead and retreats to the fork.
- **Fresh** waits until 4.2 s. From the aircraft camera position, two ideal rays point at known aisle centres. A return over 8 cm short of the floor flags an obstruction. Only the lane flags reach the cart. After dispatch, the aircraft returns to its starting hover while the cart drives.
- **Fixed** uses the same range rule from a fixed point 1.5 m above the centre at time zero. A lower probe at 0.7 m sees only the rack on both sides. The fixed sensors are virtual probes with no added mass or delay.

Every cart keeps its local range sensor active. The range checks use MuJoCo group 0 geometry and exact world coordinates. The displayed camera images do not enter the controller. No radio, perception noise or traffic is simulated.

For a north blockage probability *p*, the average time saved by waiting instead of immediately trying north is **11.61p − 4.2 seconds** under these conditions. The threshold is about 36.2%. The three layouts do not estimate real blockage frequencies. This scene differs from the [two-scene aisle example](../airground/README.md) in both timing and geometry.

## What is physical?

One [MuJoCo model](world.py) integrates the free aircraft, cart, independent wheels and free 250 g bin every 2 ms. The [flight controller](pilot.py) commands aggregate thrust and three moments. Its simplified air resistance uses MuJoCo's inertia model. [The flight checks](AIRCHECK.md) compare air on and off and test the unpowered aircraft. Rotor phase is a visual effect. The simulation has no individual motor dynamics, downwash or detailed blade aerodynamics.

The [cart](cart.py) uses two velocity servos, wheel contact and low-friction skids. Its 100 Hz controller reads the exact pose and steers between waypoints. The bin can slide off the cart. The six parts inside are fixed to the bin. The [plant](plant.py) uses physical ground, rack and pallet geometry. Outer workstations, shelving details, labels and instruments are decorative.

The [trial checks](run.py) require a visit with the bin centre within 6.5 cm horizontally of the dock and above 11 cm. The cart **does not unload**. It returns with the bin and must stop within 5 cm of home at under 2 cm/s. The bin must remain above 11 cm at the end with a peak sampled horizontal offset under 5 cm during the trip. Rack or pallet contact fails the check. Aircraft position errors at inspection and return must each stay below 1 cm. All nine trials passed.

## Records and assets

The simulation writes `runs/warehouse` by default. The filmed runs are `local.json` and `fresh.json`. Other layouts have suffixes `-south` or `-clear`. The summary omits per-frame data. Each trace records time in seconds, cart, aircraft and bin positions in metres followed by quaternions in wxyz order, and two wheel angles in radians. The [renderer](render.py) interpolates 50 Hz poses, varies playback speed by shot and uses the measured event times.

The [Crazyflie 2 MJCF and meshes](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2) come from Google DeepMind's MuJoCo Menagerie under the [MIT license](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2/LICENSE). The loader uses the [existing lock](../../robotfoundry/menagerie_lock.json), assembles the scene in memory and [splits the propeller visual](rotors.py) without changing the collision model. The cart and warehouse use original procedural geometry. [Rebuild the bundled textures](plant_textures.py) with Pillow and NumPy.
