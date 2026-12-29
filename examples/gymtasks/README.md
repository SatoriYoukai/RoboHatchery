# Fifteen Gymnasium-Robotics tasks

Run a full MuJoCo episode with the same observations, action bounds and
success flags another controller would see. [The report](results.json)
covers **160 episodes** across 15 tasks. All 15 ran to termination or
their time limit. Scripted feedback was tested on five. In the puck task
it reached the goal region three times and finished there **zero** times.

本机跑完了 15 项任务、160 个回合。每项都测随机动作，其中 5 项再用相同种子测脚本控制。
成绩只看末步是否达标。滑盘脚本有 3 局中途命中，最终全部滑出目标区。
可用下面的单项命令复现种子 126 的抓放失败。

## Run from a source checkout

Use Python 3.11 or 3.12 in a fresh environment. The upstream package
requires at least 3.11. These runs used Python 3.12 on Windows and the CPU,
without a renderer, training or a hardware connection.

```sh
python -m pip install -e ".[gymtasks]"
python -m catalog plan fetch-pick gymtasks-baseline
python -m examples.gymtasks.run --task fetch-pick --seed 126 --count 1 --report runs/failure.json
python -m examples.gymtasks.run --report runs/gymtasks.json
```

Choose any task ID below with `--task`. Omitting it runs the suite.
Each run prints final success counts. The optional report includes seeds,
environment IDs, observation and action shapes, action dtype, per-episode
return, first goal hit, final success and termination flags.
The runner checks every observation, reward and action for valid values.
It exits with an error on invalid data. A policy miss is a valid result.

## Fixed-seed comparison

| Catalog ID | Environment | Steps allowed | Random | Script |
| --- | --- | ---: | ---: | ---: |
| `fetch-reach` | `FetchReach-v4` | 50 | 0/8 | 8/8 |
| `fetch-push` | `FetchPush-v4` | 50 | 1/8 | 8/8 |
| `fetch-pick` | `FetchPickAndPlace-v4` | 50 | 0/8 | 7/8 |
| `fetch-slide` | `FetchSlide-v4` | 50 | 0/8 | 0/8 |
| `shadow-reach` | `HandReach-v3` | 50 | 0/8 | — |
| `shadow-block` | `HandManipulateBlock_ContinuousTouchSensors-v1` | 100 | 0/8 | — |
| `shadow-egg` | `HandManipulateEgg-v1` | 100 | 0/8 | — |
| `shadow-pen` | `HandManipulatePen-v1` | 100 | 0/8 | — |
| `adroit-door` | `AdroitHandDoor-v2` | 200 | 0/8 | — |
| `adroit-hammer` | `AdroitHandHammer-v2` | 200 | 0/8 | — |
| `adroit-pen` | `AdroitHandPen-v2` | 200 | 0/8 | — |
| `adroit-relocate` | `AdroitHandRelocate-v2` | 200 | 0/8 | — |
| `franka-kitchen` | `FrankaKitchen-v1` | 280 | 0/8 | — |
| `point-maze` | `PointMaze_UMaze-v3` | 300 | 3/8 | 8/8 |
| `ant-maze` | `AntMaze_UMaze-v5` | 700 | 0/8 | — |

A dash means that only random actions were tested. Each policy starts
from the same eight reset seeds, 120 through 127. Random actions are
uniform across the action box, drawn with NumPy seed `10000 + reset_seed`.
The [feedback scripts](feedback.py) use public observations and elapsed
steps. Fetch tracks Cartesian targets and gripper commands. PointMaze
uses a known U-shaped layout and proportional and derivative feedback.
The scripts were developed on seeds 40–47. These small public tests are
for reproduction and do not estimate performance on new tasks.

- A **final success** uses the environment's last `is_success` for Fetch
  and Shadow Hand or `success` for Adroit and the mazes. The two mazes use
  `continuing_task=False` so reaching the goal ends the episode.
- Franka Kitchen requires all seven subtasks in one episode. The report
  lists partial completions separately.
- The first hit is the earliest successful step, counted from one.
  Fetch Slide hit the target at steps 24, 26 and 31 on seeds 120, 126
  and 127 respectively. The puck kept moving. Fetch Pick missed on seed
  126 with 0.368 m of final position error.
- Reported returns sum native rewards with no discount. Reward scales,
  horizons and state representations vary by task. Compare controllers
  on the same task and seeds.

## Supply a controller

Pass a factory that receives the task ID and initial observation. Each
episode gets a new controller. This minimal example holds all four Fetch
actions at zero.

```python
import numpy as np
from examples.gymtasks.run import evaluate

def hold(task, initial):
    return lambda obs, step: np.zeros(4, dtype=np.float32)

spec, score = evaluate("fetch-reach", range(120, 128), hold)
print(spec, score["successes"])
```

## Sources and rendering

![Franka Kitchen reset showing the robot, kettle, cabinets and microwave](../../docs/media/gymtasks.jpg)

This local render shows the initial state of `FrankaKitchen-v1` on seed
120. It illustrates the scene. No kitchen episode solved all seven
subtasks. Recreate the view with a working OpenGL context.

```sh
python -m pip install -e ".[gymtasks,video]"
python -m examples.gymtasks.render runs/kitchen.jpg
```

[Gymnasium-Robotics 1.4.3](https://pypi.org/project/gymnasium-robotics/1.4.3/)
from the Farama Foundation supplies the environments. The Python modules
were checked against the [pinned source tree](https://github.com/Farama-Foundation/Gymnasium-Robotics/tree/e75ce7b14b60c19113434f939b3bedae9c614236/).
Gymnasium 1.4.0, MuJoCo 3.3.7 and NumPy 2.2.6 were used in the report.
The [task cards](../../catalog/collections/gymnasium.json) and the existing
[Fetch Pick card](../../catalog/resources/fetch-pick.json) link to the
specific modules. This checkout includes the runner, original scripts,
scores and local preview. Install the upstream package for models,
meshes, textures and environment code.

- Fetch and Shadow Hand use the [repository MIT license](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/LICENSE)
  for task code. Read the separate [asset notices](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/gymnasium_robotics/envs/assets/LICENSE.md)
  for Fetch Robotics, Shadow Robot and Vikash Kumar's contributions.
- The [Adroit](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/gymnasium_robotics/envs/adroit_hand/adroit_door.py#L1-L12),
  [maze](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/gymnasium_robotics/envs/maze/point_maze.py#L1-L15) and
  [Franka Kitchen](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/gymnasium_robotics/envs/franka_kitchen/kitchen_env.py#L1-L17) modules name
  Apache-2.0 in their own headers and credit their original authors.
  For the rendered scene, see the Apache-2.0 notices for
  [Franka assets](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/gymnasium_robotics/envs/assets/kitchen_franka/franka_assets/LICENSE.md)
  and [kitchen assets](https://github.com/Farama-Foundation/Gymnasium-Robotics/blob/e75ce7b14b60c19113434f939b3bedae9c614236/gymnasium_robotics/envs/assets/kitchen_franka/kitchen_assets/LICENSE.md)
  (copyright 2019 The DSuite Authors). The card licenses describe task code.
  They do not grant separate rights to redistribute upstream assets.
