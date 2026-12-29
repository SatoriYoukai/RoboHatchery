# RoboHatchery

[简体中文](README.zh-CN.md) · [Website](https://satoriyoukai.github.io/RoboHatchery/) · [Resource catalog](catalog/README.md) · [Open in Colab](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) · [Benchmark](docs/benchmark.md) · [Contribute](CONTRIBUTING.md)

**An open platform for sharing robotics experiments in simulation.** Start with a recipe, inspect its dependencies and run it on your own machine. Git tracks resource descriptions, example weights and simulation traces. Anyone can propose an addition with a pull request.

[G1 walking comparison](docs/media/walk.mp4) · [Swap robot models](examples/bridge/README.md) · [Try a neural controller](examples/neural/README.md)

![A gantry gripper loads a controller and battery onto a rover before its driving test in MuJoCo](assets/preview.gif)

**First challenge · Robots that build robots.** Can the gripper seat both modules well enough for the rover to drive and stop without losing either one? [Video guide](docs/video.md).

**[Same starting scene, opposite placement corrections](examples/feedback/README.md).** At seed 921002, a −8 mm error in the grasp command required a −9 mm correction to place the battery. A +8 mm error required +9 mm. Only one of five tested corrections worked in each case. On 18 new layouts with both drift directions, a learned correction and a simple geometric rule each passed **36/36** trials. The uncorrected policy passed **12/36**.

## Explore a recipe

A recipe pairs a simulator with six kinds of resources. The [catalog](catalog/README.md) records how they fit together for a particular experiment. Here is one built for MuJoCo.

| Resource | Inside `gantry-l2` |
| --- | --- |
| Robot | Gantry, two-finger gripper and four-wheeled rover |
| Controller architecture | [Phase-conditioned behavioral cloning](docs/policy.md) |
| Weights | Combined pick-and-place policy |
| Synthetic data | Simulation traces with observations and actions |
| Training task | Install the controller, then the battery |
| Benchmark | Check assembly and driving on fresh scene seeds |

Contributors can keep data in their own GitHub repositories. For a resource with remote files, add `--remote` to `catalog fetch` to retrieve the pinned revision and verify the file sizes and SHA-256 hashes. Entries marked `upstream` point to external work. Their inclusion does not imply local testing or compatibility with this recipe.

## Run the challenge

Open the [quickstart notebook](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) on a CPU runtime and choose **Runtime → Run all**. For a local run, start in a fresh Python 3.10 environment.

```sh
git clone https://github.com/SatoriYoukai/RoboHatchery.git
cd RoboHatchery
python -m pip install -e ".[video,test]"
python -m catalog list
python -m catalog plan gantry-l2
```

**Use the shared weights.** Fetch the recipe, evaluate it on 16 development scenes and record the first episode. Rendering requires [OpenGL](docs/video.md). The command writes `demo.mp4` and `preview.gif` in the current directory.

```sh
python -m catalog fetch gantry-l2 --out runs/registry
python -m robotfoundry eval --out runs/registry --level 2 --seed 500 --count 16 --policy AB
python -m robotfoundry demo --out runs/registry --level 2 --seed 500 --policy AB --video demo.mp4 --gif preview.gif
```

**Train your own.** Skill A learns to pick up a part. To train B, the simulator runs A, then a scripted teacher demonstrates how to place the part. Training B also writes `AB.npz`, combining the two sets of phase parameters.

```sh
python -m robotfoundry train --out runs/demo --level 2 --seed 100 --count 24 --skill A
python -m robotfoundry train --out runs/demo --level 2 --seed 124 --count 24 --skill B
python -m robotfoundry eval --out runs/demo --level 2 --seed 500 --count 16 --policy AB
```

Compare `eval-AB.json` in `runs/registry` and `runs/demo` for individual trials and failure counts. These development seeds are for iteration. Reserve a separate set for final evaluation. To watch one of your trials, rerun the demo with `--out runs/demo` and its seed. The [CLI guide](docs/cli.md) covers baselines and fault tests.

### Train with a coding agent

Give a coding agent the [coach instructions](docs/COACH.md) to choose a curriculum, revise the controller and compare it with a baseline. The coach records training decisions for replay.

In the [first session](docs/COACH.md#first-session), increasing pick demonstrations from 2 to 24 raised first-lift success from **2/16 to 16/16**. On the same development scenes, both the combined policy and the directly fitted `joint` baseline completed **16/16** full tasks. The per-phase `mean` baseline completed **0/16**. These scenes informed training decisions. See the [four-round record](examples/coach/recipe.json) to reproduce the comparison.

## What the experiment measures

Level 1 (*Battery installation*) requires a battery. Level 2 (*Dual-module commissioning*) adds a controller before the battery. In both levels, the rover must reach a target in either direction and stop with its parts seated.

In the [benchmark](docs/benchmark.md) on seeds 1000–1063, AB completed **64/64 at each level**. On level 2, the teacher and `joint` also scored 64/64, while `mean` scored 0/64. Each of six injected faults caused all 20 of its trials to fail. A separate [internal AI replication](docs/paired-check.md) found a tie on 24 more level 2 scenes. The regression basis matches the teacher’s cubic trajectories, so these results tell us little about transfer to a different controller or task.

MuJoCo simulates the grasp through contact and friction. The learned policy receives scene coordinates and a phase clock, then predicts the gripper position and jaw opening. A script returns the gripper home between parts, checks the fit, enables power and controls the wheels. These trials test simplified assembly in simulation. They do not test vision, real hardware or self-replication.

## Try another body or controller

### Same walking policy, different G1 model

[Side-by-side video](docs/media/walk.mp4) · [Transfer guide](examples/bridge/README.md) · [Trial report](examples/bridge/report.json)

The [Playground policy](catalog/resources/g1-policy.json) passed on its 29-actuator reference model. On a 43-actuator G1 with hands, we mapped the same 29 actions by joint name. With stock gains, the pelvis dropped below the fall threshold at **3.18 s**. With the weights unchanged and the mapped servos retuned, it walked **3.40 m in 6 s** at a commanded 0.5 m/s. At a commanded 1.5 m/s it drifted 3.27 m sideways and failed. Each setting used a single fixed start. This walking test downloads pinned third-party models and weights on request.

```sh
python -m pip install -e ".[bridge]"
python -m examples.bridge.walk --fetch --check
```

### Same demonstrations, different controller

The [neural example](examples/neural/README.md) learns a timing curve from phase progress. Its joint model completed **16/16** development scenes. Clamping the timing signal to a constant caused **16/16** first-lift failures. The [comparison report](examples/neural/report.json) also shows how two models can finish every trial while producing very different commands. Check the bundled model locally.

```sh
python -m examples.neural check
```

## Extend the platform

Run a [community check](CONTRIBUTING.md#recheck-the-published-weights) on the bundled gantry weights. It prints a short JSON report and sends nothing.

```sh
python -m examples.community.recheck
```


- [Example extension](examples/community/transfer.py) · Change the gripper mass, swap the supply positions and compare two policies on the same scene.
- [Robot models](docs/bodies.md) · Download the Unitree G1 or Wonik Allegro Hand for separate actuator checks. These models have their own licenses and do not run the assembly policy.
- [Contributing](CONTRIBUTING.md) · Add a resource card or share a reproducible experiment.

Project code is available under the [MIT License](LICENSE).
