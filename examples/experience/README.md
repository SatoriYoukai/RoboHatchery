# Can Fetch use Panda's experience?

**Yes, for this simple reach task.** The two robots have different bodies
and simulators, but both accept commands to move a gripper along the same
world axes. A controller fitted on 355 random Panda movements finished within
5 cm of the goal in all 32 Fetch trials. A hand-written rule did just as well.

## Try the transfer

Use a fresh Python 3.12 environment at the repository root. Only the target
simulator is needed. The Panda data and weights together occupy 13,204 bytes.

```sh
python -m pip install -e ".[gymtasks]"
python -m catalog plan panda-to-fetch
python -m examples.experience evaluate --out runs/transfer
```

Compare `runs/transfer/report.json` with [the reference report](report.json).
Each controller gets the same 32 target seeds (500–531) and 50 steps per
target. The primary score is Fetch's `info["is_success"]` at the last step.

| Controller | Successful at step 50 | Ever reached | Median final error |
| --- | ---: | ---: | ---: |
| Transfer from Panda | 32/32 | 32/32 | 0.28 mm |
| Shuffled action labels | 0/32 | 1/32 | 1,038 mm |
| Zero command | 1/32 | 1/32 | 154 mm |
| Hand-written rule | 32/32 | 32/32 | 0.22 mm |

Look at seed 527. The shuffled controller reached the goal on step 2 but
ended about 84 cm away. The zero command happened to finish inside the
success radius. The report's `median_steps_to_success` includes only trials
that hit the goal at least once. A low value there can hide many misses.

## Fit from data alone

```sh
python -m catalog fetch panda-exploration --out runs/panda
python -m examples.experience fit --assets runs/panda
python -m examples.experience evaluate --assets runs/panda --out runs/refit
```

The first command copies only `panda-steps.npz`. Each row stores an episode
seed, zero-based step `t`, the gripper's `start` and `end` positions in
metres, and its three-dimensional `action` in [−1, 1]. There are no Fetch
examples. The second command writes nine coefficients to `panda-inverse.npz`.
Evaluation checks those weights against a fresh fit before scoring them.

[The implementation](__main__.py) fits a matrix W by least squares.

```text
Panda training      (end − start) @ W ≈ action
Fetch evaluation    xyz = clip((goal − current) @ W, −1, 1)
                    action = [x, y, z, 0]
```

The feedback loop, coordinate alignment and fourth channel for Fetch's
blocked gripper are supplied by hand. Only W is learned. The shuffled
control permutes the command rows once (seed 31) and repeats the fit.
The hand-written controller uses W = 20 I because both APIs nominally request
5 cm of motion for a unit command. Actual displacement depends on physics.

The comparison shows that paired observations and commands can be reused in
a compatible task. This gives no evidence of an advantage over the known
command scale, joint-level transfer, grasping ability or real-world control.

## Generate a new experience file

Use a **separate Linux x86-64 Python 3.10 environment** for this optional
step. The tested Panda setup uses NumPy 1.26.4. The Fetch environment uses
NumPy 2.2.6. Run both from a checkout and pass only the numeric file between
them. No display or GPU is needed.

```sh
python -m pip install panda-gym==3.0.7 pybullet==3.2.7 gymnasium==1.1.1 numpy==1.26.4 scipy==1.15.3
python -m examples.experience collect --assets runs/new-panda
```

The collector samples uniform random XYZ actions independently of the goal
and reward. Scene seeds are 0–15. Each action generator uses 100 plus the
scene seed. Collection stops at 25 steps or the end of an episode. Panda
ended seeds 6 and 14 early, after 3 and 2 steps. Two local runs produced
identical archives. See the [collection record](collection.json).

Return to the Fetch environment and run

```sh
python -m examples.experience fit --assets runs/new-panda
python -m examples.experience evaluate --assets runs/new-panda --out runs/new-transfer
```

A human or coding agent can repeat this cycle with a different exploration
policy. Keep the seeds and step budget fixed for comparison. Record what
changed and include the controls. Once you tune on the public scenes,
reserve fresh seeds for any claims about generalization.

## Sources and reuse

The example code, generated movements, fitted parameters and numeric
results are original contributions under the [project MIT license](../../LICENSE).
No upstream model files, meshes or pre-trained policies are bundled here.

- [PandaReach-v3](https://github.com/qgallouedec/panda-gym/blob/14d944120037a5bb637e629965f88bb9e13dba3b/panda_gym/envs/tasks/reach.py)
  and the [Panda action convention](https://github.com/qgallouedec/panda-gym/blob/14d944120037a5bb637e629965f88bb9e13dba3b/panda_gym/envs/robots/panda.py)
  come from [panda-gym 3.0.7 (MIT)](https://github.com/qgallouedec/panda-gym/blob/14d944120037a5bb637e629965f88bb9e13dba3b/LICENSE).
  [PyBullet 3.2.7](https://pypi.org/project/pybullet/3.2.7/) runs the source
  simulation. See [Bullet's Zlib license and exceptions](https://github.com/bulletphysics/bullet3/blob/master/LICENSE.txt).
- [FetchReach-v4](https://robotics.farama.org/envs/fetch/reach/) runs in
  [MuJoCo](https://github.com/google-deepmind/mujoco/blob/3.3.7/LICENSE).
  The [Gymnasium-Robotics task guide](../gymtasks/README.md) lists the
  MIT task code and separate Fetch asset notices.

