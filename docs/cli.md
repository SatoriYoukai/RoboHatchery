# RoboHatchery command line

Run `python -m pip install -e .` from the repository root. Start with one
full episode under the scripted teacher. This also saves the trajectory.

```bash
python -m robotfoundry eval --out runs/check --policy teacher --level 1 --seed 500 --count 1 --traces
```

Open `runs/check/eval-teacher.json` and inspect `episodes[0]` for the outcome.
Level 1 uses a battery. Level 2 requires both a controller and a battery.

## Train a pick policy, then add placement

Use a fresh output directory per experiment. Each command reads and writes
models under `--out`. **Files with matching names are overwritten**, even when
you change the level, fault or seed. There is no automatic cleanup of older
model or trace files.

```bash
python -m robotfoundry train --out runs/primary --level 2 --skill A --seed 100 --count 24
python -m robotfoundry train --out runs/primary --level 2 --skill B --seed 124 --count 24
python -m robotfoundry train --out runs/primary --level 2 --skill AB --seed 100 --count 48
```

| Training command | Who acts during collection | Training rows from successful episodes | Files written |
| --- | --- | --- | --- |
| `--skill A` | Teacher stops after picking the first part | Phases 0–3 | `A.npz` |
| `--skill B` | Saved A picks each part and the teacher places it | Phases 4–7 | `B.npz`, `AB.npz` |
| `--skill AB` | Teacher performs the full task | Phases 0–7 | `joint.npz`, `mean.npz` |

The **B** command also merges the saved pick model with the new placement
model. Evaluate that combination with `--policy AB`. The independent
**AB** training command fits two baselines and leaves the merged model
intact. `joint` uses the same [per-phase regression](policy.md) on complete
teacher demonstrations. `mean` predicts one constant action for each phase.
The two training routes use different amounts of teacher supervision even
when they cover the same scene seeds.

## Evaluate policies

```bash
python -m robotfoundry eval --out runs/primary --level 2 --seed 500 --count 16 --policy A
python -m robotfoundry eval --out runs/primary --level 2 --seed 500 --count 16 --policy AB --traces
python -m robotfoundry eval --out runs/primary --level 2 --seed 500 --count 16 --policy joint
python -m robotfoundry eval --out runs/primary --level 2 --seed 500 --count 16 --policy mean
python -m robotfoundry eval --out runs/primary --level 2 --seed 500 --count 16 --policy teacher
```

A's score covers **only the first pick**, including at level 2. Every other
policy runs the full task. To inspect a failure, pass `--fault` to `eval` or
`demo`. For example, try the following with a separate report directory.

```bash
python -m robotfoundry eval --out runs/no-power --level 2 --seed 500 --count 1 --policy teacher --fault no_power --traces
```

The commands above use training seeds 100–147 and development seeds 500–515.
Reserve 1000–1063 for the final test. To retain development results, copy
the selected model into a fresh `--out` directory before running `eval` with
`--seed 1000 --count 64`. You choose the seeds yourself in this CLI.

## Read the data

Each command prints a JSON summary including the report path. Batch reports
are named `train-{skill}.json` or `eval-{policy}.json`. The simulator can fail
a task even when the command exits successfully. Use the report to score it.

- `seed` starts a consecutive block of `count` scenes at the specified `level`.
- `successes` counts completed goals. `success_rate` is the fraction of all
  attempts that succeeded. `failures` counts each failure reason.
- `episodes` preserves the individual outcomes in seed order. Training saves
  every trajectory, including failures. Evaluation saves them with `--traces`.
  The optional `trace` field gives a path relative to `--out`.
- Training reports describe **collection** success. Read `training_seeds`,
  `training_rows`, `rows_by_phase` and `models` to audit the fit. When any
  required phase has no successful examples the command writes the report
  and exits with code 2. Existing checkpoints remain unchanged.

Read traces using the report for the current run. For example, inspect every
placement-training attempt, including the pick that generated its starting state.
The `obs`, `action`, `phases` and `part_index` arrays cover assembly commands.
The `time`, `stage`, `ctrl`, `qpos` and `qvel` arrays cover the whole simulation
at 20 ms intervals, including scripted motion. Index these with `sample_frame`
to find the step for each assembly command.

```python
import json
from pathlib import Path
import numpy as np

out = Path("runs/primary")
report = json.loads((out / "train-B.json").read_text(encoding="utf-8"))
for episode in report["episodes"]:
    with np.load(out / episode["trace"], allow_pickle=False) as trace:
        frames = trace["sample_frame"]
        np.testing.assert_allclose(trace["action"], trace["ctrl"][frames, :4])
        print(episode["seed"], episode["success"], trace["obs"].shape,
              trace["action"].shape, np.unique(trace["phases"]))
```

## Record a single episode

Install [video support](video.md) first. MP4 and GIF paths are relative to
the working directory unless absolute. The episode report goes to
`--out/demo-{policy}.json`.

```bash
python -m robotfoundry demo --out runs/primary --level 2 --policy AB --seed 500 --video runs/demo.mp4 --gif runs/preview.gif
```

## Defaults

| Option | Default |
| --- | --- |
| `--out` | `runs/demo` |
| `--level` | `1` |
| `--seed` | `100` for training, `1000` for evaluation and recording |
| `--count` | `12` for training and evaluation, unavailable for recording |
| `--policy` | `teacher` for evaluation and recording |
| `--video` | `demo.mp4` for recording, GIF only when requested |

Use one fault at a time with `--fault`. The simulator supports `open_grip`,
`no_power`, `skip_controller` (level 2 only), `wrong_slot`, `reverse_drive`
and `no_friction`. Choose a task that reaches the affected stage. A pick-only
episode finishes before the drive test.
