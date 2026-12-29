# Record a Control Suite trajectory

Run from a trusted checkout in a fresh Python environment. The optional
dependency installs DeepMind's [Control Suite](https://github.com/google-deepmind/dm_control/tree/3831fa523c160fe653d83a829d0a0c59715f5725/dm_control/suite).
The example runs on CPU without rendering or downloading a policy.

```sh
python -m pip install -e ".[dmc]"
python -m catalog plan dmc-manipulator
python -m examples.control_suite.record --domain manipulator --task insert_peg --steps 32 --seed 42 --out runs/peg-probe
```

Use a new output directory for each run. Omit `--task` for every task in the
domain. Omit both selectors to reproduce the [full probe](report.json).

```sh
python -m examples.control_suite.record --out runs/dmc-all
```

The probe uses independent uniform actions within each actuator's limits.
It exercises environment construction, reset, physics steps, finite observations
and storage. It does not train a policy or test task completion. An episode stops
at its first final step or the requested step count, whichever comes first.
The 19 domain cards group 51 tasks, including alternative rewards and sizes.

## Inspect the data

Each NPZ contains named `obs_*` arrays with T+1 observations. All other arrays
have T rows. At row i, `action[i]` takes observation i to observation i+1 and
produces `reward[i]`, `discount[i]` and `last[i]`. A truncated probe can end
with `last[-1]` false. Read the per-task shapes before combining traces.

```python
import numpy as np

with np.load("runs/peg-probe/manipulator-insert_peg.npz", allow_pickle=False) as t:
    print({k: t[k].shape for k in t.files})
    print(t["action"][0], t["reward"][0])
```

Compare runs by domain and task, then compare `arrays_sha256` in the JSON
reports. This digest covers the array names, types, shapes and bytes. It
ignores ZIP metadata. Exact floating-point agreement may depend on the
platform. Compare total returns with a numerical tolerance because Python
versions can sum the same rewards differently. The recorded reference used
Python 3.10 on Windows, dm-control 1.0.34, MuJoCo 3.3.7 and NumPy 2.2.6.
