# RoboHatchery

[简体中文](README.zh-CN.md) · [Website](https://satoriyoukai.github.io/RoboHatchery/) · [Resource catalog](catalog/README.md) · [Open in Colab](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) · [Benchmark](docs/benchmark.md) · [Contribute](CONTRIBUTING.md)

**Find a robot and a controller, see which combinations people have tried, and rerun the experiment.** RoboHatchery is an open catalog of robotics simulations. Each recipe links the resources, instructions and checks for one experiment. Share your own through a [pull request](CONTRIBUTING.md).

## [One delivery, three surprises](https://satoriyoukai.github.io/RoboHatchery/mission2/?lang=en)

A trolley blocks the aisle. A crosswind hits the drone on its way to recheck the route, and the cart takes six loose bearings over three pairs of staggered cable protectors. All six arrive. What happens with a higher speed limit? This film shows the delivery and separate trials rendered from MuJoCo logs. [Reproduce the experiment](examples/mission2/README.md) · [Inspect the recipe](catalog/resources/mission2-crossing.json)

## Warehouse routing comparison

**[Watch the drone and cart in a 3D warehouse](https://satoriyoukai.github.io/RoboHatchery/warehouse/?lang=en)** · [Interactive replay](https://satoriyoukai.github.io/RoboHatchery/flight/?lang=en) · [Reproduce the experiments](examples/warehouse/README.md)

[![A drone and a loaded cart in the warehouse. Play the demonstration.](docs/media/warehouse-cycles-cover.jpg)](https://satoriyoukai.github.io/RoboHatchery/warehouse/?lang=en)

A pallet blocks the north aisle. The cart waits 4.2 seconds for the drone’s readings and still gets back 7.41 seconds earlier than when it relies on its onboard sensor. A fixed sensor at 1.5 m saves another 4.2 seconds. [Ride with the cart at 5.66 seconds](https://satoriyoukai.github.io/RoboHatchery/flight/?lang=en&run=local&view=cart&t=5.66) to see why it turns back.

The film uses Blender to render MuJoCo records. Separate trials explore [friction under the bin](examples/warehouse/CARTCHECK.md) and [feedback delay in a four-motor flight model](examples/flight_lab/README.md). The interactive viewer replays the two opening trips.

**[Can a Fetch arm use experience from a Panda?](examples/experience/README.md)** Try a controller fitted to Panda movements in PyBullet on a Fetch arm in MuJoCo. [Open the transfer notebook](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/transfer.ipynb) or [run it locally](#try-a-controller-on-another-robot).

[G1 walking comparison](docs/media/walk.mp4) · [Swap robot models](examples/bridge/README.md) · [Try a neural controller](examples/neural/README.md)

![A gantry gripper loads a controller and battery onto a rover before its driving test in MuJoCo](assets/preview.gif)

**First challenge · Robots that build robots.** Can the gripper seat both modules well enough for the rover to drive and stop without losing either one? [Video guide](docs/video.md).

**[Same starting scene, opposite placement corrections](examples/feedback/README.md).** At seed 921002, a −8 mm error in the grasp command required a −9 mm correction to place the battery. A +8 mm error required +9 mm. Only one of five tested corrections worked in each case. On 18 new layouts with both drift directions, a learned correction and a simple geometric rule each passed **36/36** trials. The uncorrected policy passed **12/36**.

## Two surprising results

- [Does the sensor need to fly?](examples/airground/README.md) In three layouts without screens, a fixed sensor 0.4 m above the floor sent the same lane information as a flight completed before dispatch. The cart completed all three runs four seconds sooner by skipping the flight. With screens in place, the low readings became ambiguous. A fixed sensor at 1.5 m still distinguished the three layouts. [Measurements](examples/airground/report.json)
- [Will the pin seat and come back out?](examples/industrial/README.md) With a 50 µm initial offset in the tighter bore, the simulated insertion completed with 256 faces. At 512 faces it hit the experiment’s force cutoff. Halving the timestep alone missed that change. [Recorded results](catalog/results/industrial-fit.json)

[Twin-arm insertion](examples/robosuite_assembly/README.md) · [Shaft, bearing and plug assembly](examples/upstream_assembly/README.md) · [Test a gear train under load](examples/drivetrain/README.md) · [Start driving during the flight](examples/airground/PARALLEL.md)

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

Check the evidence on each card. A source link identifies the original work. A file check verifies its size and digest. Loading a model or stepping a simulator tells you whether it runs. For task results, open the evaluation report and check the conditions and failed trials.

Contributors can keep files in their own repositories. For supported GitHub downloads, `catalog fetch --remote` checks the pinned file's size and SHA-256 digest. Other external links are for reference. Third-party assets retain their own licenses.

## Run the challenge

Open the [assembly notebook](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) on a CPU runtime and choose **Runtime → Run all**. For both local examples, start in a fresh Python 3.12 environment. The assembly example also supports Python 3.10.

```sh
git clone https://github.com/SatoriYoukai/RoboHatchery.git
cd RoboHatchery
python -m pip install -e ".[video,test]"
python -m catalog list --kind recipe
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

### Try a controller on another robot

The [Panda-to-Fetch experiment](examples/experience/README.md) fits a 3 × 3 matrix to 355 pairs of actions and measured movements from Panda. Fetch uses this matrix to turn the three components of its position error into a movement command. The data and weights are included. Run these commands from the same checkout.

```sh
python -m pip install -e ".[gymtasks]"
python -m catalog plan panda-to-fetch
python -m examples.experience evaluate --out runs/transfer
```

In the [recorded run](examples/experience/report.json), both the transferred controller and a hand-written proportional rule were on target at step 50 in **32/32** trials. Shuffling the action–movement pairs before fitting gave **0/32**. Sending zero actions gave **1/32**. Both arms take Cartesian movement commands. This test covers reaching only.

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

[Try the assembly challenge](CONTRIBUTING.md#challenge-to-recover-the-placement-without-losing-clean-runs) · Improve a retrieval rule with eight demonstrations and check what still works on clean layouts.

Run a [community check](CONTRIBUTING.md#recheck-the-published-weights) on the bundled gantry weights. It prints a short JSON report and sends nothing.

```sh
python -m examples.community.recheck
```


- [Example extension](examples/community/transfer.py) · Change the gripper mass, swap the supply positions and compare two policies on the same scene.
- [Robot models](docs/bodies.md) · Download the Unitree G1 or Wonik Allegro Hand for separate actuator checks. These models have their own licenses and do not run the assembly policy.
- [Contributing](CONTRIBUTING.md) · Add a resource card or share a reproducible experiment.

Project code is available under the [MIT License](LICENSE).
