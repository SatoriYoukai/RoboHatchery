# Aerial aisle check in a 3D warehouse

[Watch the 32-second film](../../docs/media/warehouse.mp4) · [Silent preview](../../docs/media/warehouse-preview.mp4) · [Inspect all nine trials](results.json) · [Flight model and checks](AIRCHECK.md)

![The Crazyflie above the cart and its loaded bin, seen from a single camera at 8.69 seconds in the local trial](../../docs/media/warehouse.png)

**The report saved 7.41 seconds in the filmed layout.** A pallet blocked the north aisle. The cart that relied on its forward sensor drove into that aisle and turned back. The other cart waited 4.2 seconds for the aircraft's report and drove directly south. Waiting cost 4.2 seconds in each layout where north was open.

A fixed sensor above the same rack could also see both aisles. A useful overhead view alone gives little reason to choose an aircraft here.

## Run the scene

From a source checkout, use a fresh Python environment. The first run retrieves the aircraft files and checks their SHA-256 digests. Subsequent runs can omit `--fetch`. Rendering requires OpenGL and the video extra.

```sh
python -m pip install -e ".[video,test]"
python -m examples.warehouse.run --fetch
python -m examples.warehouse.render --english-only
python -m examples.warehouse.aircheck
python -m pytest -q tests/test_warehouse.py
```

Use `--film-only` on the simulation command for just the two filmed runs. Omit `--english-only` on the render command to also produce a Chinese edition if you have Microsoft YaHei, PingFang or Noto Sans CJK. For individual keyframes, use `--preview-only`. Both commands support `--cache PATH`. Tests use the default cache or `ROBOHATCHERY_CACHE` and skip aircraft-dependent checks when that cache is empty.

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

The simulation writes `runs/warehouse` by default. The filmed runs are `local.json` and `fresh.json`. Other layouts have suffixes `-south` or `-clear`. The summary omits per-frame data. Each trace records time in seconds, cart, aircraft and bin positions in metres followed by quaternions in wxyz order, and two wheel angles in radians. The [renderer](render.py) interpolates 50 Hz poses, varies playback speed by shot and uses the measured event times. The web preview is a 720p copy of the 1080p excerpts.

The [Crazyflie 2 MJCF and meshes](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2) come from Google DeepMind's MuJoCo Menagerie under the [MIT license](https://github.com/google-deepmind/mujoco_menagerie/blob/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2/LICENSE). The loader uses the [existing lock](../../robotfoundry/menagerie_lock.json), assembles the scene in memory and [splits the propeller visual](rotors.py) without changing the collision model. The cart and warehouse use original procedural geometry. [Rebuild the bundled textures](plant_textures.py) with Pillow and NumPy.
