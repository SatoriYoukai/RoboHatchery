# Contributing to RoboHatchery

You can start with a failed rollout. A second machine that reproduces the
failure, or a case where the outcome changes, helps us narrow down the cause.
An issue with the seed and commands is enough.

## Recheck the published weights

Start from the root of a checkout in a fresh Python 3.10 environment.

```sh
python -m pip install -e ".[test]"
python -m examples.community.recheck
```

This checks the SHA-256 of the bundled AB weights against the catalog,
runs 16 level 2 development scenes (seeds 500–515), and prints a small JSON
result. The reference run passed all 16 scenes. To try just one,
append `--seed 500 --count 1`.
The result records versions, a short code fingerprint, the weight digest,
configuration, successes and failed seeds. A matching result is useful too.
You can [share that JSON](https://github.com/SatoriYoukai/RoboHatchery/issues/new?template=reproduction.md)
without collecting local logs. The command sends nothing.

To check whether the shared training data reproduce the published actions,
run `python -m pytest -q tests/test_community.py -k retrain`. This fits the two
skills from `pick.npz` and `place.npz`, merges their parameters and compares
both the fitted and published policies against the saved seed 500 actions.

## Reproduce one failure

```sh
python -m examples.community.transfer record runs/community
python -m examples.community.transfer compare runs/community
```

Use a fresh output directory for each experiment. Reruns replace files with
the same names. No renderer, cloud account or model download is needed.

[This example](examples/community/transfer.py) mirrors the supply pads and
adds 100 g to the robot's palm. The rover sockets stay in place. The first
command after installation records eight complete level 2 teacher episodes
(seeds 700–707). The second process only needs those eight NPZ files.
It compares two controllers on seed 900 using the same demonstrations.

* **nearest** retrieves the closest observation in the current phase and
  repeats its action. The stored demonstrations are its parameters.
* **joint** fits the built-in regressors, saves `joint.npz` and reloads it
  before the episode.

On the reference run, **nearest** lifted the controller but failed to seat
it (`place_controller`). **joint** installed both parts and passed the road
test. Both used 4,192 training rows. No fault was injected.

Read `runs/community/probe-900.json` and check `results` for each controller's
`success`, `failure` and `trace`. This single public case checks that the
components work together. It cannot establish which architecture works
better across tasks.

To contribute a new case, keep the training files and vary only the probe.

```sh
python -m examples.community.transfer compare runs/community --seed 901
```

Search [open and closed issues](https://github.com/SatoriYoukai/RoboHatchery/issues)
for the same case. Add your result there or
[open a rollout report](https://github.com/SatoriYoukai/RoboHatchery/issues/new?template=reproduction.md).
Paste the JSON printed by `compare`.
If you changed anything, say exactly what. Omit private paths and credentials.

## Challenge to recover the placement without losing clean runs

Can you fix the failed placement at seed 900 with the same eight
demonstrations? First [record the demonstrations and run the baseline](#reproduce-one-failure). Save the
following as `probe.py` at the checkout root. It compares two controllers
on eight level 2 layouts, each with and without the heavier gripper and
mirrored pads.

```python
import json
from pathlib import Path
import numpy as np
from examples.community.transfer import COLUMNS, TRAIN, Nearest, episode
from robotfoundry.policy import Policy
from robotfoundry.sim import run

folder = Path("runs/community")
demos = []
for seed in TRAIN:
    with np.load(folder / f"{seed}.npz", allow_pickle=False) as data:
        demos.append(tuple(data[k] for k in COLUMNS))
rows = tuple(np.concatenate(parts) for parts in zip(*demos))
policies = {"nearest": Nearest(*rows), "joint": Policy.fit(*rows)}
# Add a third entry here, for example policies["mine"] = MyPolicy(*rows)
for seed in range(900, 908):
    for name, policy in policies.items():
        for condition, simulate in (("changed", episode), ("clean", run)):
            args = (seed,) if condition == "changed" else (seed, 2)
            result, _ = simulate(*args, pick=policy, place=policy)
            print(json.dumps([seed, name, condition, result["success"], result["failure"]]))
```

Run `python probe.py`. The reference run scored 0/8 in each condition for
`nearest` and 8/8 in each for `joint`. Try a different retrieval rule.
Can it recover seed 900, beat `nearest` on the changed layouts and keep
all eight clean successes of `joint`?

Add a third controller to the dictionary. Give each controller the same
4,192 rows, the same observations, one fit and no extra training rollouts.
Keep the simulator, control rate and scoring fixed. Reset any controller
state between episodes. These are public development cases. If you tune
on them, say which cases you used.

Report successes out of eight for each condition and controller. List
the seeds you recovered and any new failures, including clean runs.
Reproductions and negative results are useful. In a [rollout report](https://github.com/SatoriYoukai/RoboHatchery/issues/new?template=reproduction.md)
or pull request, include your public handle, what you changed, the commit,
commands, versions and all 16 results per controller. Credit the original
authors and link to the sources and licenses of reused code and data.
Share only files you can distribute.

## Change one component

Keep the other inputs fixed. The example uses ordinary Python functions,
so a new experiment can live outside the simulator package.

| Resource | Starting point | What a reviewer can check |
| --- | --- | --- |
| Robot | Supply `xml_factory(layout)` as in `heavy_gripper`. | Compile the MJCF and verify a physical parameter. Preserve the joint names, actuators and sensors used by your runner. |
| Architecture | Pass an object with `predict(obs, phase)` as `pick` or `place` to `robotfoundry.sim.run`. | Return four finite setpoints in metres for every supported phase. Describe any extra inputs. |
| Weights | See `Policy.save` and `Policy.load` for the included model. | Name the matching architecture, version and training data. Reload the file before scoring it. |
| Synthetic data | Save numeric `obs`, `action` and `phases` arrays plus `seed` and `level` for each episode. | Document the generator, scene seeds, units and success labels. Keep failed attempts distinguishable from training demonstrations. |
| Training task | Pass `task_factory(seed, level)` as in `crossed_parts`. | Preserve the layout fields and show a feasible rollout. Explain how success is measured. |
| Benchmark | Adapt `compare` with a declared set of evaluation seeds. | Keep entire scenes separate from training, report all attempts and retain the failed traces. |

See [the array shapes and action conventions](docs/policy.md). The example
uses the gantry interface. A humanoid or a hand needs a compatible runner
and controller before it can attempt this assembly task. Document which
combinations you actually tested.

## Share a resource

1. Start with a small test or a command another person can run. For the
   example above, run `python -m pytest -q tests/test_community.py`.
2. State who created the resource, its source, version and license. This
   example uses [original MIT-licensed code](LICENSE) and simulated data generated
   locally. Third-party assets, weights and datasets can have separate
   terms. Link to the upstream copy if redistribution is unclear.
3. For a [catalog entry](catalog/README.md), copy a card of the same kind
   into `catalog/resources/<id>.json`. Give it a unique ID. For each dependency
   in `requires`, pin its version in `pins`. Include the commands and evidence
   for combinations you tested. For a link-only entry, use `upstream` and
   include the license URL. Downloadable artifacts need a byte count and
   SHA-256. The catalog guide lists supported formats and hosts.
4. Run `python -m catalog check` and your reproduction command. Open a pull
   request with the card, any small example or test, and the observed result.
   Maintainers generate the site index. An issue alone is welcome if you
   are reporting a failure.
