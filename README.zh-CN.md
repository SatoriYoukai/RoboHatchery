# RoboHatchery

[English](README.md) · [项目网站](https://satoriyoukai.github.io/RoboHatchery/?lang=zh) · [资源目录](catalog/README.md) · [在 Colab 运行](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) · [评测](docs/benchmark.md) · [参与贡献](CONTRIBUTING.md)

**一个共享和复现机器人仿真实验的开源平台。** 选一份配方，查清它依赖哪些资源，在自己的电脑上跑一遍。示例权重、仿真轨迹和资源说明随 Git 仓库一起维护。任何人都可以通过拉取请求补充资源。

[G1 行走对比视频](docs/media/walk.mp4) · [更换机器人模型](examples/bridge/README.md) · [试用神经控制器](examples/neural/README.md)

![MuJoCo 中的龙门机器人将控制器和电池装入小车，随后小车进行行驶测试](assets/preview.gif)

**首个挑战 · 让机器人组装机器人。** 夹爪把控制器和电池装上四轮小车后，小车能带着两个部件驶到目标位置并停稳吗？[视频说明](docs/video.md)。

**[同一个初始场景，放置时要往相反方向修正](examples/feedback/README.md)。** 在种子 921002 的场景中，抓取指令偏了 −8 毫米，放置电池时只有修正 −9 毫米能通过。指令偏了 +8 毫米，五个候选修正量中就只有 +9 毫米能通过。在 18 个新布局上分别测试两种偏移方向，学到的修正策略和简单的几何规则都通过了 **36/36** 次试验，未经修正的策略通过了 **12/36** 次。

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

贡献者可以把数据放在自己的 GitHub 仓库。对包含远程文件的资源，在 `catalog fetch` 命令后加 `--remote`，即可按指定提交取回文件，核对大小和 SHA-256 摘要。标记为 `upstream` 的条目用于索引外部工作，收录不代表本项目已实测或已适配这份配方。

## 运行装配挑战

在 [Colab 快速入门笔记本](https://colab.research.google.com/github/SatoriYoukai/RoboHatchery/blob/main/notebooks/quickstart.ipynb) 中选用 CPU 运行时，点击 **Runtime → Run all**。本地运行建议使用全新的 Python 3.10 环境。

```sh
git clone https://github.com/SatoriYoukai/RoboHatchery.git
cd RoboHatchery
python -m pip install -e ".[video,test]"
python -m catalog list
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

用一条命令[复核龙门机器人的公开权重](CONTRIBUTING.md#recheck-the-published-weights)。命令在本地打印一份简短的 JSON 报告，不上传结果。

```sh
python -m examples.community.recheck
```


- [扩展示例](examples/community/transfer.py) · 改变夹爪质量，对调供料位置，再让两种策略在同一场景下接受测试。
- [机器人模型](docs/bodies.md) · 可按需下载宇树 G1 或 Wonik Allegro 灵巧手，单独测试执行器。模型各有授权，当前装配策略仅用于龙门机器人。
- [参与贡献](CONTRIBUTING.md) · 提交资源卡片，或分享一份可复现的实验。

项目代码采用 [MIT 许可证](LICENSE)。
