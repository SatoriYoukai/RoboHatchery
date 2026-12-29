# Battery installation and dual-module commissioning

[Recorded summary](benchmark.json) · [Internal AI replication](paired-check.md) · [Policy](policy.md) · [Training and traces](cli.md)

The same pick-and-place checkpoint completed 64 of 64 single-module and
64 of 64 dual-module simulations. The fully scripted teacher and the
joint baseline also passed all dual-module scenes. This is a small
reproducibility benchmark with a deliberately simple teacher. It does
not establish an advantage for staged training.

## Repeat the benchmark

From the repository root, after installation, run the following with Python 3.10.
The first command uses the included checkpoints. The second checks physical
replay, the teacher boundary, high drops and disabled motors.

```sh
python -m robotfoundry.bench --models catalog/assets/gantry-l2 --out runs/bench --workers 2
python -m pytest -q tests/test_sim.py
```

To compare a fresh fit, use the three training commands in the
[CLI guide](cli.md), then supply `--models runs/primary`. A single worker
is the default. Each condition produces a JSON file with one entry per
attempt. `summary.json` aggregates those files. Repeated runs overwrite
the same names. Success counts are the comparison of interest. Expect
small numerical differences across machines.

| Test condition | What counts as success | Successes |
| --- | --- | ---: |
| Level 1, AB | Install battery and park | 64/64 |
| Level 2, A | Lift first part only | 64/64 |
| Level 2, AB | Install controller and battery, then park | 64/64 |
| Level 2, joint | Same full task | 64/64 |
| Level 2, scripted teacher | Same full task | 64/64 |
| Level 2, phase means | Same full task | 0/64 |

All full-task runs retain a scripted rover controller. The test varies
the supply coordinates and height, chassis location, deck height and signed
goal. At level 2 there were 31 positive and 33 negative goals. Level 1
uses a different scene generator branch with one center pocket. AB was
trained solely on level 2. The mean baseline returns one constant command
per phase. It failed to pick up the controller in every test.

## Training and evaluation protocol

- **A.** The teacher picked the first module in scenes 100–123. All 24
  attempts passed. A was fitted on 3,072 rows.
- **B.** In scenes 124–147 the saved A picked each module and the teacher
  handled placement. All 24 full simulations passed. B was fitted on the
  6,432 placement rows. AB joins the disjoint phase parameters.
- **Joint and mean.** Both were fitted on 25,152 teacher rows from 48 full
  simulations on scenes 100–147.
- **Development.** Scenes 500–515 were available for debugging. The
  [recording](video.md) is from scene 500.
- **Evaluation.** Both levels use seeds 1000–1063. The six fault controls
  reuse the first 20 dual-module seeds. These are paired comparisons.
  The benchmark accepts arbitrary weights, so check training provenance
  before treating any new scores as held out.

The 9,504 selected rows in the staged fit are also present in the joint
teacher dataset. A changes the physical state and determines which
attempts can qualify. B still sees a planned layout and phase clock, with
no measured pose correction. The staged pipeline generated 15,648
assembly commands, including 6,144 from A during B collection. Full
simulation lengths were 21,696 versus 37,248 control ticks respectively
for the staged and joint routes. Counts of selected rows alone cannot
establish data efficiency.

The cubic basis matches the teacher curve family. Merging stores both
skills in one file. It does not shrink the eight regression heads or
establish a speedup. The simulator already evaluates one batch per phase.
The external clock, jaw servo, high-clearance return between modules,
fit checks, simulated power switch and wheel controller are scripted.
There is no vision, electrical contact model, latch, CAD fit verification
or physical hardware result.

## How a trial is scored

MuJoCo advances 2 ms at a time. Commands, contacts and acceptance checks
are sampled every 20 ms. The sampled maximum penetration is not a bound
on the peaks between samples. The model uses loose bodies with independent
free joints. During execution only the actuator controls are set. A replay
test feeds the saved controls into a fresh model and checks every logged
position and velocity.

1. At the end of lift the part must be at least 120 mm above its starting
   position, with both fingers in contact on at least 30 of 36 lift ticks
   including the last. Both contacts must persist through transfer and
   insertion.
2. At first loss of two-sided contact during release, the part center must
   be within 7 mm on each lateral axis and 10 mm vertically of its seated
   pose, in the rover frame. The relative rotation matrix must have trace
   greater than 2.98, roughly an 8-degree tolerance.
3. A seated part must remain similarly aligned with a tighter 5 mm
   vertical tolerance, contact the deck and touch neither finger. Before
   commissioning, this must hold for all expected parts for 0.4 s while
   the wrist is at least 210 mm high and each jaw is at least 40 mm from
   the center. Pre-drive longitudinal displacement may not exceed 10 mm.
4. For 4 seconds a speed controller reads the goal, displacement and
   velocity and applies axle torques. Every part must stay seated. Rover
   tilt must keep its vertical axis within about 8 degrees of upright.
   The final 0.4 s must stay within 20 mm of the goal and below 15 mm/s
   longitudinal speed. Final lateral drift and wheel-travel mismatch must
   each be at most 40 mm.
5. MuJoCo warnings, non-finite final positions and sampled contact
   penetration above 3 mm disqualify a success.

## Negative controls

| Dual-module AB intervention | Successes | Observed failure |
| --- | ---: | --- |
| Hold jaws open | 0/20 | Controller pickup |
| Remove finger friction | 0/20 | Controller pickup |
| Offset observed socket by 33 mm | 0/20 | Controller placement |
| Leave controller on its pad | 0/20 | Missing module |
| Keep motors off | 0/20 | No power, final displacement below 0.002 mm |
| Send the opposite goal to the rover | 0/20 | Powered and drove to the wrong position |

A development probe raised the release setpoint by 115 mm. An earlier
end-state check accepted a lucky drop into the socket. The current
release check rejects it. The checkpoints were unchanged and all scores
above were recomputed with the stricter checks. The regression tests also
disconnect the motors mechanically. Nonzero motor commands alone cannot
make that trial pass.
