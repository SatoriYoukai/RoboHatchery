# RoboHatchery

[English](README.md) · [中文入门导览](https://satoriyoukai.github.io/RoboHatchery/guide/) · [项目网站](https://satoriyoukai.github.io/RoboHatchery/?lang=zh) · [资源目录](catalog/README.md) · [在 Colab 运行](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) · [评测](docs/benchmark.md) · [参与贡献](CONTRIBUTING.md)

**找一台机器人，选一个控制器，看看哪些组合已经有人试过，再亲手复现。** RoboHatchery 是一个开放的机器人仿真实验目录。每份配方都列出实验需要的资源、运行步骤和检验方法。你也可以[提交自己的配方](CONTRIBUTING.md)。

## [一趟送货，三次意外](https://satoriyoukai.github.io/RoboHatchery/mission2/)

推车闯入通道，无人机赶去复查时遭遇侧风，小车改道穿过三组错位的过线板。主线六件轴承全部送达。把过坎限速调高，货箱会怎样？短片用 MuJoCo 仿真记录重现主线与独立对照。[复现实验](examples/mission2/README.md) · [查看配方](catalog/resources/mission2-crossing.json)

## 仓库巡检对照实验

**[看三维仓库里的无人机和无人车](https://satoriyoukai.github.io/RoboHatchery/warehouse/)** · [交互回放](https://satoriyoukai.github.io/RoboHatchery/flight/?lang=zh) · [复现实验](examples/warehouse/README.md)

[![三维仓库中的无人机和载货小车，点击播放演示](docs/media/warehouse-cycles-cover.jpg)](https://satoriyoukai.github.io/RoboHatchery/warehouse/)

一块托盘挡住北侧通道。无人车等了 4.2 秒才拿到空中测距结果，却比只用车载测距早 7.41 秒回库。换成 1.5 米高的固定传感器，还能再省 4.2 秒。[切到跟车镜头](https://satoriyoukai.github.io/RoboHatchery/flight/?lang=zh&run=local&view=cart&t=5.66)，看它为什么折返。

影片用 Blender 重绘 MuJoCo 记录。后半段单独改变[货箱与托板的摩擦](examples/warehouse/CARTCHECK.md)，再用[逐电机飞行模型](examples/flight_lab/README.md)比较反馈延迟。交互页只回放开头的两次往返。

**[Fetch 机械臂能用上 Panda 的经验吗？](examples/experience/README.md)** 用 Panda 在 PyBullet 里的运动记录拟合控制器，换到 MuJoCo 里让 Fetch 试一试。[打开迁移实验笔记本](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/transfer.ipynb)或[在本地运行](#把控制器用到另一台机器人上)。

[G1 行走对比视频](docs/media/walk.mp4) · [更换机器人模型](examples/bridge/README.md) · [试用神经控制器](examples/neural/README.md)

![MuJoCo 中的龙门机器人将控制器和电池装入小车，随后小车进行行驶测试](assets/preview.gif)

**首个挑战 · 让机器人组装机器人。** 夹爪把控制器和电池装上四轮小车后，小车能带着两个部件驶到目标位置并停稳吗？[视频说明](docs/video.md)。

**[同一个初始场景，放置时要往相反方向修正](examples/feedback/README.md)。** 在种子 921002 的场景中，抓取指令偏了 −8 毫米，放置电池时只有修正 −9 毫米能通过。指令偏了 +8 毫米，五个候选修正量中就只有 +9 毫米能通过。在 18 个新布局上分别测试两种偏移方向，学到的修正策略和简单的几何规则都通过了 **36/36** 次试验，未经修正的策略通过了 **12/36** 次。

## 两个容易判断错的实验

- [传感器一定要飞起来吗？](examples/airground/README.md) 在三种未加遮挡板的布局中，固定在离地 0.4 米处的传感器与先飞行、再发车的方案提供了相同的通道信息。省去飞行后，小车三次都提前 4 秒完成任务。加上遮挡板后，低位读数无法区分三种布局，但固定在 1.5 米高处仍能区分。[查看测量记录](examples/airground/report.json)
- [销能插进去，再顺利拔出来吗？](examples/industrial/README.md) 在孔径较小、初始偏移 50 微米的仿真中，使用 256 个面时完成了插拔，增加到 512 个面时却触发了实验设定的力阈值。只把仿真步长减半，没能发现这个差异。[查看对照结果](catalog/results/industrial-fit.json)

[双臂插销的两种成功判据](examples/robosuite_assembly/README.md) · [轴、轴承和插头装配](examples/upstream_assembly/README.md) · [齿轮落座后能否带动负载](examples/drivetrain/README.zh-CN.md) · [让小车和飞机同时出发](examples/airground/PARALLEL.md)

## 从配方看资源

[资源目录](catalog/README.md)以仿真器为底座，关联六类资源。下面这份配方使用 MuJoCo。

| 资源 | `gantry-l2` 里有什么 |
| --- | --- |
| 虚拟机器人 | 龙门机构、双指夹爪和四轮小车 |
| 运动控制架构（小脑） | [按动作阶段分别拟合的行为克隆模型](docs/policy.md) |
| 权重 | 组合抓取与放置两项技能的策略参数 |
| 合成数据 | 记录观测和动作的仿真轨迹 |
| 训练任务 | 先装控制器，再装电池 |
| 评测基准 | 更换场景种子，检查装配和行驶结果 |

每张资源卡会说明验证到了哪一步。来源链接指向原作，文件校验核对大小和摘要，加载模型和执行仿真步进检查能否运行。想知道任务完成得怎样，请打开评测报告，查看测试条件和失败案例。

贡献者可以把文件留在自己的仓库。对支持下载的 GitHub 文件，`catalog fetch --remote` 会核对指定版本的文件大小和 SHA-256 摘要。其他外部链接供查阅，第三方资产各有许可。

## 运行装配挑战

在[装配入门笔记本](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb)中选用 CPU 运行时，点击 **Runtime → Run all**。如果要在本地同时体验装配和迁移实验，建议使用全新的 Python 3.12 环境。单独运行装配实验也可使用 Python 3.10。

```sh
git clone https://github.com/SatoriYoukai/RoboHatchery.git
cd RoboHatchery
python -m pip install -e ".[video,test]"
python -m catalog list --kind recipe
python -m catalog plan gantry-l2
```

**直接使用现成权重。** 取出配方里的文件，在 16 个开发场景中评估，录制第一个场景。渲染需要 [OpenGL](docs/video.md)，生成的 `demo.mp4` 和 `preview.gif` 保存在当前目录。

```sh
python -m catalog fetch gantry-l2 --out runs/registry
python -m robotfoundry eval --out runs/registry --level 2 --seed 500 --count 16 --policy AB
python -m robotfoundry demo --out runs/registry --level 2 --seed 500 --policy AB --video demo.mp4 --gif preview.gif
```

**从头训练。** A 学习抓取。训练 B 时，先让 A 抓起部件，再由脚本示范后续的放置动作。训练 B 的命令还会把两组参数按动作阶段合并，生成 `AB.npz`。

```sh
python -m robotfoundry train --out runs/demo --level 2 --seed 100 --count 24 --skill A
python -m robotfoundry train --out runs/demo --level 2 --seed 124 --count 24 --skill B
python -m robotfoundry eval --out runs/demo --level 2 --seed 500 --count 16 --policy AB
```

对照 `runs/registry` 和 `runs/demo` 下的 `eval-AB.json`，查看每次试验的结果和失败统计。这组开发种子可用于迭代，最终评测应另留一组种子。想看自己的策略如何执行，把上面的 demo 命令改为 `--out runs/demo`，并指定对应的种子。基线对照和故障测试见[命令行指南](docs/cli.md)。

### 把控制器用到另一台机器人上

[Panda 到 Fetch 的实验](examples/experience/README.md)用 Panda 的 355 组动作和实测位移拟合出一个 3 × 3 矩阵。Fetch 用它把末端到目标的三轴位置差转换成运动指令。仓库已提供数据和权重，在同一个项目目录里运行下面三条命令即可。

```sh
python -m pip install -e ".[gymtasks]"
python -m catalog plan panda-to-fetch
python -m examples.experience evaluate --out runs/transfer
```

[实测记录](examples/experience/report.json)显示，第 50 步时，迁移控制器和手写比例规则都在 **32/32** 个场景中达标。打乱动作和位移的配对后再拟合，结果是 **0/32**，始终输出零动作则是 **1/32**。两台机械臂都接受笛卡尔坐标下的运动指令，这里只检验了末端到点。

### 用编程智能体训练

把[教练指南](docs/COACH.md)交给编程智能体，让它根据开发集报告自主安排训练课程、修改控制器，再与基线比较。教练工具记录训练决策，供以后重放。

[首次实验](docs/COACH.md#first-session)将抓取示范从 2 次增至 24 次后，抓起首个部件的成功次数由 **2/16 提升到 16/16**。在同一批开发场景中，组合策略和直接拟合的 `joint` 基线都完成了 **16/16** 次完整任务，按阶段取平均动作的 `mean` 基线为 **0/16**。训练决策参考了这些场景的表现。可以根据[四轮训练记录](examples/coach/recipe.json)复现实验。

## 如何解读结果

第一级只装电池，第二级要先装控制器再装电池。两级都要求小车向前或向后行驶，到达目标并停稳，部件仍在位。

在种子 1000–1063 的[正式评测](docs/benchmark.md)中，AB 在两级各完成 **64/64** 次。第二级中，脚本教师和 `joint` 也都完成了 64/64 次，`mean` 为 0/64。分别注入六种故障后，每种故障下的 20 次试验都失败了。另一次[内部 AI 复核](docs/paired-check.md)在第二级新增的 24 个场景中也观察到 AB 和 `joint` 打平。回归基函数与教师使用的三次轨迹匹配，这些结果不足以说明换用其他控制器或任务后仍有同样的表现。

MuJoCo 用接触和摩擦模拟抓取。策略根据仿真器提供的场景坐标和动作阶段计时，预测夹爪位置和开度。脚本负责让夹爪在两次装配之间归位、检查部件是否就位、判断是否上电并控制车轮。实验检验简化装配任务在仿真中的表现，未验证视觉感知、实机部署或机器人自我复制。

## 换一台机器人或一种控制器

### 同一套行走策略，更换 G1 模型

[并排对比视频](docs/media/walk.mp4) · [迁移步骤](examples/bridge/README.md) · [逐次试验记录](examples/bridge/report.json)

[Playground 行走策略](catalog/resources/g1-policy.json)在有 29 个执行器的参考模型上通过测试。换成有 43 个执行器、带手的 G1，按关节名映射 29 个动作，沿用目标模型的默认伺服参数，**3.18 秒**后触发跌倒判据。保持权重不变，调整对应的伺服参数后，给定 0.5 米/秒的速度指令，机器人在 **6 秒内前进 3.40 米**。速度指令提高到 1.5 米/秒后，最大侧偏达 3.27 米，未通过测试。每种设置只在固定初始条件下试验一次。行走实验按需下载指定版本的第三方模型和权重。

```sh
python -m pip install -e ".[bridge]"
python -m examples.bridge.walk --fetch --check
```

### 同一批示范，更换神经控制器

[神经小脑示例](examples/neural/README.md)用小型神经网络从动作阶段进度学习时间曲线。联合训练的模型在开发集完成 **16/16** 次任务。把时间信号固定为常数后，**16/16** 次都在首次抓取时失败。[对照报告](examples/neural/report.json)还展示了两种模型即使都能完成任务，输出的控制指令仍可能相差很大。用下面的命令复核随仓库提供的模型。

```sh
python -m examples.neural check
```

## 继续探索与贡献

[试试装配挑战](CONTRIBUTING.md#challenge-to-recover-the-placement-without-losing-clean-runs) · 只用八组示范改进检索策略，同时检查原始场景中哪些成功案例还能保住。

用一条命令[复核龙门机器人的公开权重](CONTRIBUTING.md#recheck-the-published-weights)。命令在本地打印一份简短的 JSON 报告，不上传结果。

```sh
python -m examples.community.recheck
```


- [扩展示例](examples/community/transfer.py) · 改变夹爪质量，对调供料位置，再让两种策略在同一场景下接受测试。
- [机器人模型](docs/bodies.md) · 可按需下载宇树 G1 或 Wonik Allegro 灵巧手，单独测试执行器。模型各有授权，当前装配策略仅用于龙门机器人。
- [参与贡献](CONTRIBUTING.md) · 提交资源卡片，或分享一份可复现的实验。

项目代码采用 [MIT 许可证](LICENSE)。
