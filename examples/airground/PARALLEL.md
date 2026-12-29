# Start driving before the aisle report arrives

[Measured episodes](parallel.json) · [Runner](parallel.py) · [Other controls](README.md)

When the north aisle was blocked, an immediate report from the top of the
flight shortened the loaded round trip from **39.95 to 32.22 seconds**.
After four seconds of communication delay the same message saved no time.
The cart had already detected the obstruction itself.

车和无人机同时出发。北路堵塞时，第 2 秒收到报告，载箱往返用时从 39.95 秒降至
32.22 秒。报告若到第 6 秒才送达，车在第 5.64 秒已经自行发现障碍，收益归零。
南路堵塞或两路畅通时，车本来就走北路，均为 28.42 秒。货箱随车返回，不含卸货。

## Reproduce

From the repository root with the project environment active, use

```sh
python -m pip install -e .
python -m examples.airground.parallel --fetch
python -m examples.airground.parallel --delays-ms 0 250 1500 4000 --out runs/custom-delay
```

The first command that runs the experiment fetches only missing or invalid
[Crazyflie model files](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/bitcraze_crazyflie_2).
Omit `--fetch` after the cache is populated. Set `--cache PATH` if needed.
Delays must be distinct nonnegative multiples of 10 ms. The default output
folder `runs/airground` gets `parallel.json` and `parallel-traces.json`.
A report arriving after the cart has stopped has no effect. Its recorded
arrival time is null.

## One flight trajectory, three static layouts

The aircraft and cart run in separate MuJoCo scenes on a shared simulated
clock. The flight is computed once. At time zero the aircraft starts from
a 0.40 m hover while the cart starts toward the north aisle with no report.
At 2.00 s, the flight reaches 1.502278 m. That measured pose supplies two
ideal world-aligned slant rays into the **moving cart's scene**, aimed at
the lane centres. A return more than 0.08 m short of the floor distance
marks the lane occupied. The same message is held until the assigned
arrival tick. No signal reaches the controller before then.

The cart polls before its local range check on each 10 ms control tick.
When the report identifies the current lane alone as blocked, it turns
toward the other lane. If the cart has advanced more than 5 cm in x past
the fork, it first retraces its path to the fork. This discrete planner
choice contributes to the jump between 2 and 3 seconds of delay.
The forward sensor can independently trigger a detour below 0.45 m.
A later report cannot reverse an existing local detour. The cart passes
the dock with its free 250 g bin, then returns with the same load.
All trials use the [same success checks](ground.py).

## Round-trip time in seconds

| Delay | Receipt time | North blocked | South blocked | Both clear | Wait for packet, estimated |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 2 | 32.22 | 28.42 | 28.42 | 30.42 |
| 1 | 3 | 33.61 | 28.42 | 28.42 | 31.42 |
| 2 | 4 | 33.86 | 28.42 | 28.42 | 32.42 |
| 3 | 5 | 38.49 | 28.42 | 28.42 | 33.42 |
| 4 | 6 | 39.95 | 28.42 | 28.42 | 34.42 |

The three layout columns use simulated motion with concurrent starts.
Each elapsed time is the longer of the 4.00 s flight and the ground
round trip. The last column estimates what happens if the cart departs
only when the packet arrives. The correctly routed cart took 28.42 s
in each static world. Adding its departure time gives 30.42 s plus
the delay. This calculation assumes an unchanged start state while waiting.

With **no message**, the north-first controller needs 39.95 s when north
is blocked and 28.42 s otherwise. For the blocked north aisle, waiting
for the first report can beat an immediate start. For the other two layouts,
starting at once avoids idle time. [The serial experiment](report.json)
waits for the entire flight before driving and takes 32.42 s with a current
report. A fixed overhead sensor matches the correct route without a flight
in these unscreened scenes. A wider route takes 31.75 s in all three
layouts without any overhead reading.

Each result uses one deterministic run per configuration. This isolates
timing and route selection. It does not establish the need for an aircraft,
performance with moving obstacles, radio reliability or a general speedup.
The delay changes delivery time only. The geometry remains static and the
message content is accurate throughout.
