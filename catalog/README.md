# Resource catalog

A checkout contains the manifests, the offline CLI and small training assets.
Run these commands from a **trusted repository root** with Python 3.10 or later.
The registry itself needs only the standard library. Simulation, fitting and
`catalog.repack` use the [project environment](../README.md).

## Find a combination

```sh
python -m catalog stats
python -m catalog list --kind weights --with gantry
python -m catalog list --collection menagerie --verification stepped
python -m catalog list cloning --json
python -m catalog show gantry-ab
python -m catalog recipes g1 g1-policy
python -m catalog recipes panda-reach fetch-reach --json
python -m catalog plan panda-to-fetch
python -m catalog check
```

Start with `recipes` to find a tested combination or an independent check
that uses **all the named components in one run**. Read its evidence to see
which settings passed or failed. A recipe may exercise only part of a resource.
For example, [the G1 bridge](../examples/bridge/README.md) maps actuators by
name and compares two servo settings. A body and a checkpoint alone do not
supply this adapter.

Use `list --with` to discover more candidates, including untested ones.
It checks dependencies, versions, filename collisions, shared profiles and
any explicitly declared I/O contracts. Profile names can denote a codebase
or a specific transfer experiment. Two candidates that each match a third
resource can still conflict with one another. Try
`python -m catalog plan g1 gantry-ab` for an incompatible combination.
A multi-ID plan lists the separate examples. It never rewires policies,
invents adapters or runs any contributor commands.

`plan --json` returns the dependency order, resolved manifests and example
commands. `list`, `stats` and `recipes` also support `--json`. A nonzero exit
indicates an error. Machines can also read [the generated snapshot](../docs/catalog.json).
Record the repository commit with `git rev-parse HEAD` to preserve the exact
local sources. Project links to the default branch are for browsing.

## Repeat one check

An independent check covers one selected resource and its dependencies.
For example, find the Acrobot check, inspect the plan and record two traces
in a fresh directory using the [Control Suite example](../examples/control_suite/README.md).

```sh
python -m catalog recipes dmc-acrobot
python -m catalog plan dmc-trajectories --case dmc-acrobot
python -m pip install -e ".[dmc]"
python -m examples.control_suite.record --domain acrobot --steps 32 --seed 42 --out runs/dmc-acrobot
```

The last command writes and reads back the trajectories. The catalog prints
commands for review. Without `--case`, the plan describes the default example.
See the linked instructions for each environment, download and result.

| Recipe | Example case | Default check |
| --- | --- | --- |
| [`dmc-trajectories`](../examples/control_suite/README.md) | `dmc-acrobot` | Record and reload 32 random steps per task across 19 domains and 51 tasks. |
| [`gym-task-scores`](../examples/gymtasks/README.md) | `fetch-pick` | Score 160 episodes across 15 tasks, including scripted feedback on five. |
| [`menagerie-stepping`](../docs/menagerie.md) | `mj-bitcraze-crazyflie-2` | Run 100 physics steps on Crazyflie 2. Choose from 71 scenes. |
| [`lerobot-shards`](../examples/learning/README.md) | `demos-pusht` | Check the first PushT table. The 43 dataset cards share 42 distinct first files. |
| [`onnx-inference`](../examples/learning/README.md) | `playground-go1-policy` | Run Go1 on two synthetic inputs. Choose from five ONNX policies. |

In [the manifest](collections/probes.json), each key under `cases` is a
separate choice. The catalog resolves each choice with the shared
`requires` and uses that target's commands. For instance,
`python -m catalog recipes demos-pusht demos-libero` finds no joint run.
JSON results include `matching_cases` for independent checks.
`stats` counts combination recipes, groups of checks and cases separately.
Case counts describe checks on existing resources, so never add them to the
number of catalog entries.

## What was verified?

`verification` records the scope of a check. Filter by the exact value using
`list --verification LEVEL`. Counts refer to catalog entries. Several entries
may share an experiment, a task family or even a data shard.

| Value | Supported conclusion |
| --- | --- |
| `source` | External reference, possibly with inspected metadata. No local run of the resource is claimed. |
| `integrity` | The recorded bytes were checked against a digest. |
| `loaded` | The stated sample, trace or model loaded. See the report for the exact subset or inference check. |
| `stepped` | Physics or an environment advanced for the recorded number of steps. |
| `evaluated` | An explicit task or comparison was scored. Results can include zero successes. |
| `absent` in stats | A standalone card omits this field. Bundled resources can still be used in other evaluated recipes. |

A model loading does not validate a control policy. Reading a first shard does
not validate the remaining dataset. The offline checker verifies declarations,
local file integrity and evidence paths. It cannot establish scientific claims
or the continued availability of an upstream host.

## Try the cross-simulator example

With Python 3.12 and a fresh output directory, refit a three-axis displacement
map using the [Panda exploration data](../examples/experience/README.md).
Evaluate on Fetch with a hand-written feedback loop and an adapter for its
fourth control channel.

```sh
python -m pip install -e ".[gymtasks]"
python -m catalog fetch panda-exploration --out runs/panda
python -m examples.experience fit --assets runs/panda
python -m examples.experience evaluate --assets runs/panda --out runs/refit
```

The recorded comparison includes shuffled labels, zero actions and a
hand-written scale rule. This uses the bundled exploration table. Collecting
new Panda data requires the separate environment described in the example.

## Try the trained controller

```sh
python -m catalog fetch gantry-l2 --out runs/registry
python -m robotfoundry eval --out runs/registry --policy AB --level 2 --seed 500 --count 16
```

The first command checks and exports six local files. Keep the three models
and two training tables separate from the evaluation trajectory.

| File | Contents |
| --- | --- |
| `A.npz` | Pick heads for phases 0–3 |
| `B.npz` | Placement heads for phases 4–7, fitted with A controlling picks |
| `AB.npz` | Both sets of heads, combined without refitting |
| `pick.npz` | 3,072 scripted pick rows from seeds 100–123 |
| `place.npz` | 6,432 placement labels from seeds 124–147 |
| `rollout-500.npz` | Complete development episode with simulator state |

Training tables include `obs` (N × 7), `action` (N × 4), `phases`, `seed`,
`part_index` and `sample_frame`. Coordinates are in metres. For the fields and
timing see [the pick manifest](resources/pick-demos.json) and [trace guide](../docs/cli.md).
The controller uses supplied geometry, phase and progress. A script drives
the rover. The [development report](results/gantry-l2.json) covers seeds 500–515.
The [benchmark](../docs/benchmark.json) uses seeds 1000–1063 for the main comparison.

Refit both sets of heads from the exported rows without collecting new episodes.

```python
from pathlib import Path
import numpy as np
from robotfoundry.policy import Policy

out = Path("runs/registry")
def fit(name):
    with np.load(out / name, allow_pickle=False) as data:
        return Policy.fit(data["obs"], data["action"], data["phases"])

ab = Policy.merge(fit("pick.npz"), fit("place.npz"))
with np.load(out / "rollout-500.npz", allow_pickle=False) as trace:
    pred = ab.predict_batch(trace["obs"], trace["phases"])
    np.testing.assert_allclose(pred, trace["action"], atol=1e-8)
```

For new demonstrations run the commands printed by `python -m catalog plan gantry-l2`
in order. `catalog.repack` selects only the rows used to fit each stage. Compare
metrics across platforms, as numerical libraries can produce different bytes.

| To explore | Inspect the plan |
| --- | --- |
| Compare AB, joint fitting and the mean control | `python -m catalog plan gantry-holdout` |
| Fit a neural controller on the same data | `python -m catalog plan timing-mlp` |
| Replay a coaching session with failed picks | `python -m catalog plan coach-replay` |
| Reproduce a nearest-neighbour placement failure | `python -m catalog plan community-transfer` |
| Transfer a walking policy between G1 bodies | `python -m catalog plan g1-bridge` |

## Fetch third-party weights

```sh
python -m catalog show g1-policy
python -m catalog fetch g1-policy --remote --out runs/registry
```

Review [the weight source and license](resources/g1-policy.json) first.
The CLI allows network access only with `--remote` and only to
`raw.githubusercontent.com` at an exact 40-character Git commit. Redirects are
rejected. Each file needs an exact byte count and SHA-256 digest. The CLI
verifies existing files instead of overwriting them. Limits are 100 MiB per file,
1 GiB and 1,024 files per batch. Use a private output directory.

The catalog copies opaque bytes. It never extracts, executes or deserializes a
payload. Checksums establish agreement with a card. Review both before opening
third-party data in a loader. Separately, the G1 bridge requires the `bridge`
extra and its own `--fetch` option to populate a checksum-pinned model cache.
See [the reference and two failure cases](../examples/bridge/report.json).

## Add one resource

Copy [a tested task](resources/fetch-pick.json) or
[a versioned dependency](resources/maniskill-pd-position-velocity.json) to
`catalog/resources/<id>.json`. Use lowercase words joined by hyphens for IDs,
tags and compatibility profiles. Run `python -m catalog check` and open a PR
with the new file. Leave the generated index to the maintainer. A fork can
publish its own index with the same CLI.

| Fields | Meaning |
| --- | --- |
| `id`, `title`, `summary`, `maker`, `version`, `tags` | Stable ID matching the filename, attribution, scope, release and discovery labels |
| `kind` | simulator, robot, architecture, weights, dataset, task, benchmark or recipe |
| `source`, `license`, `license_url` | HTTPS origin, SPDX ID and license evidence. Include the URL for upstream resources and any `LicenseRef-*`. Check assets separately. |
| `status` | `upstream` links to untested sources. `bundled` ships with this checkout. `tested` requires a relative `evidence` file and can document failures. |
| `requires`, `pins` | Direct IDs and an object mapping each ID to its exact version. Omit pins for an empty dependency list. |
| `cases` | Optional map from each independently tested target to its exact version. Only tested recipes can declare cases. Each target needs evidence and a replay command. Keep shared dependencies in `requires`. |
| `compatibility`, `interface` | At least one shared profile throughout a plan. Optional contracts specify observation, action, phase and timing. Declared contracts must match exactly. |
| `artifacts` | An array of path, bytes and sha256 records. Use a file under `catalog/assets/` or a basename with an immutable raw GitHub `url`. Accepted extensions include NPZ, ONNX, safetensors, Parquet, CSV and JSONL. |
| `verification` | Exact scope of the local check, or `source`. Required on collection members. |
| `external_artifacts` | Optional metadata for files outside the generic fetcher. Each item needs an HTTPS `url`, `bytes` and `sha256`. The CLI lists these separately. It does not download or verify the remote bytes. Check the individual example for supported retrieval methods. |
| `commands` | Plain Python module invocations for review. Use an empty array for source-only entries. |
| `title_zh`, `summary_zh` | Optional Chinese text. The site falls back to the English fields. |
| `preview`, `video` | Optional existing files directly under `docs/media/`. Use a local PNG, JPG or WebP still and an MP4 clip. The CLI checks paths and extensions. Review the content and redistribution rights separately. |

See [the feedback recipe](resources/feedback-replay.json) for a bilingual
example. Its [experiment report](../examples/feedback/README.md) includes both
successes and controls. The runner trains a fresh level 1 policy. No level 2
checkpoint is needed.

### Add an upstream collection

For many related resources, use `catalog/collections/<slug>.json` instead of
one file per card. Both formats use the same check and build commands.
[Control Suite](collections/ecosystem-dmc.json) shows shared metadata,
[Menagerie](collections/menagerie.json) links models to local previews
and [the ecosystem importer](upstreams/build.py) demonstrates how to derive
cards from pinned upstream sources.

Use `defaults` (optional object) and `resources` (nonempty array).
Each row supplies its own unique `id`. Row fields replace defaults
**as a whole**, including arrays and nested objects. The loader applies
ordinary card checks to the result, enforces `verification` on every
collection member and derives `collection` from the filename. Never write
this derived field yourself. IDs and dependency pins are global.

* For sources, use `status: upstream`, `verification: source`, a fixed revision,
  a specific HTTPS source and its license URL, and no example commands.
* For a local check, use `status: tested`, the actual verification level and
  a report under `catalog/`, `docs/` or `examples/`. Group reports should map
  the records to card IDs, domains or tasks. Record the implementation
  revision, environment, seeds, scope, outcomes and how to repeat the check.
* For a general physics engine, use `kind: simulator` and `engine: true`.
  Pin its exact version in each consumer. An engine dependency is excluded
  from the intersection of control profiles. Bodies, scenes and controllers
  still have to agree. Leave this flag off task-specific simulators.

### Maintainers

Use a trusted checkout for review. To evaluate a data-only PR, copy its manifest
into that checkout and inspect changes to dependencies, licenses and all claims
of successful runs. The offline validator checks file presence and integrity,
not the scientific validity of a report. Plans never confirm that an upstream
link is still available. Keep large or externally licensed blobs upstream.

After merging, rebuild the static index once and include it in the published
tree. The site reads this snapshot without a server-side registry.

```sh
python -m catalog build
python -m catalog check --index
python -m pytest -q tests/test_catalog.py tests/test_payload.py tests/test_collections.py tests/test_discovery.py
```

The versioned format lives in [registry.py](registry.py) and [payload.py](payload.py).
Each snapshot is a JSON object with `schema` equal to 1 and a `resources`
array sorted by ID. Treat all manifest strings as untrusted text in clients.
Use [the contribution guide](../CONTRIBUTING.md) for runnable examples.
