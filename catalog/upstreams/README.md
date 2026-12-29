# Trace an upstream card to its release

The four ecosystem collections use a reviewed set of files and fixed Git
commits. [build.py](build.py) contains the revisions and the selection logic.
[sources.json](sources.json) lists SHA-256 hashes of every input, including
licenses. The hashes cover file bytes as published, with no newline conversion.

| Collection | Selection and license scope |
| --- | --- |
| [Control Suite](../collections/ecosystem-dmc.json) | Apache-2.0 task source. The [recorder](../../examples/control_suite/README.md) exercised all tasks. Separate third-party models retain their own notices. |
| [LeRobot](../collections/ecosystem-lerobot.json) | Policy implementation and registered configuration keys from v0.7.0. We checked the Apache-2.0 headers of both files. The g05 and longwam modules have different terms and were excluded. No weights are included. |
| [ManiSkill](../collections/ecosystem-maniskill.json) | Python registration, horizon, named downloads and controller classes. Each task card points to a representative registration. See the [asset conditions](https://github.com/mani-skill/ManiSkill/blob/a4a4f9272ad64b1564035874b605ceb687b63ed8/README.md#license) and [third-party terms](https://github.com/mani-skill/ManiSkill/blob/a4a4f9272ad64b1564035874b605ceb687b63ed8/LICENSE-3RD-PARTY). |
| [robosuite](../collections/ecosystem-robosuite.json) | MIT task implementations. Links point to the actual success predicates. The source cards exclude assets. |

Source-level cards contain no commands or payloads. A source link or shared
profile alone does not certify runtime compatibility. Installation, model
weights and datasets can each have separate requirements.

## Rebuild locally

Use Python 3.12 to parse LeRobot syntax. Place the four upstream trees under
the same source directory as `dmc`, `lerobot`, `maniskill` and `robosuite`,
respectively. For each upstream, check out the exact commit listed in
`SOURCES` with Git newline conversion disabled. Only the paths listed in
`sources.json` are needed. The builder works offline and reads Python
syntax trees without executing any upstream modules.

```sh
python -m catalog.upstreams.build --sources ../sources
python -m catalog check
python -m pytest -q tests/test_ecosystem.py
```

The builder checks source digests before writing. For a release upgrade,
review each changed implementation, applicable notices, configuration keys,
default values and success criteria. Update the allowlists and pins, regenerate
the probe report if needed, and pass `--update-lock` to record the reviewed
files. Inspect the resulting diff before rebuilding the website index.
