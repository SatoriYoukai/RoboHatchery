# Resource catalog

A checkout contains the manifests, the offline CLI and small training assets.
Run these commands from a **trusted repository root** with Python 3.10 or later.
The registry itself needs only the standard library. Simulation, fitting and
`catalog.repack` use the [project environment](../README.md).

## Find a combination

```sh
python -m catalog list
python -m catalog list --kind weights --with gantry
python -m catalog list cloning --json
python -m catalog show gantry-ab
python -m catalog plan gantry-l2 --json
python -m catalog check
```

`list --with` checks dependency closure, version pins, shared profiles, filenames
and any declared interfaces. A match is a candidate. It does not predict a
successful rollout. Try `python -m catalog plan g1 gantry-ab` for an incompatible
combination. Profiles such as `maniskill-3` may describe a shared codebase,
even when two controllers expect different action vectors. Check the original
interfaces before connecting them.

`plan` prints the dependency order and the selected resources' example commands.
With `--json` it includes every manifest in that order, plus any explicit control
contract. It never executes the commands. A nonzero exit indicates an error.
Machines can also read [the generated snapshot](../docs/catalog.json). Record
the repository commit with `git rev-parse HEAD` to preserve the exact local sources,
which use links to the default branch for browsing.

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

Copy [a source-only task](resources/fetch-pick.json) or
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
| `compatibility`, `interface` | At least one shared profile throughout a plan. Optional contracts specify observation, action, phase and timing. Declared contracts must match exactly. |
| `artifacts` | An array of path, bytes and sha256 records. Use a file under `catalog/assets/` or a basename with an immutable raw GitHub `url`. Accepted extensions include NPZ, ONNX, safetensors, Parquet, CSV and JSONL. |
| `commands` | Plain Python module invocations for review. Use an empty array for source-only entries. |
| `title_zh`, `summary_zh` | Optional Chinese text. The site falls back to the English fields. |
| `preview`, `video` | Optional existing files directly under `docs/media/`. Use a local PNG, JPG or WebP still and an MP4 clip. The CLI checks paths and extensions. Review the content and redistribution rights separately. |

See [the feedback recipe](resources/feedback-replay.json) for a bilingual
example. Its [experiment report](../examples/feedback/README.md) includes both
successes and controls. The runner trains a fresh level 1 policy. No level 2
checkpoint is needed.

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
python -m pytest -q tests/test_catalog.py tests/test_payload.py
```

The versioned format lives in [registry.py](registry.py) and [payload.py](payload.py).
Each snapshot is a JSON object with `schema` equal to 1 and a `resources`
array sorted by ID. Treat all manifest strings as untrusted text in clients.
Use [the contribution guide](../CONTRIBUTING.md) for runnable examples.
