"""Compile reviewed release sources as data. No imports from upstream code."""
import argparse
import ast
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    # repository, revision, version, creator, code license
    "lerobot": ("huggingface/lerobot", "410c095eacc0011d998a73383eb94abed2715af0",
                "0.7.0", "Hugging Face", "Apache-2.0"),
    "maniskill": ("mani-skill/ManiSkill", "a4a4f9272ad64b1564035874b605ceb687b63ed8",
                  "3.0.1", "ManiSkill", "Apache-2.0"),
    "robosuite": ("ARISE-Initiative/robosuite", "824ac14cefcfb7ec125fe5eb2e0bad7364466154",
                  "1.5.2", "ARISE Initiative", "MIT"),
    "dmc": ("google-deepmind/dm_control", "3831fa523c160fe653d83a829d0a0c59715f5725",
            "1.0.34", "Google DeepMind", "Apache-2.0"),
}
REPORT = "examples/control_suite/report.json"


def slug(key):
    return key.lower().replace("_", "-")


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


class Collection:
    def __init__(self, name, directory):
        repo, revision, version, maker, license_id = SOURCES[name]
        self.root = directory / name
        self.name = name
        self.url = f"https://github.com/{repo}/blob/{revision}/"
        self.hashes = {}
        self.rows = []
        license_text = self.read("LICENSE")
        if ("Apache License" if license_id == "Apache-2.0" else "MIT License") not in license_text:
            raise ValueError(name)
        self.defaults = dict(kind="task", maker=maker, license=license_id, version=version,
                             status="upstream", verification="source", license_url=self.url + "LICENSE",
                             commands=[], requires=[], artifacts=[])

    def read(self, filename):
        data = (self.root / filename).read_bytes()
        self.hashes[filename] = sha256(data).hexdigest()
        return data.decode("utf-8")

    def add(self, key, title, zh, file, line, summary, summary_zh, tags, **other):
        rid = self.name + "-" + slug(key)
        row = dict(id=rid, title=title, title_zh=zh, source=f"{self.url}{file}#L{line}",
                   tags=tags, summary=summary, summary_zh=summary_zh, compatibility=[rid])
        self.rows.append({**row, **other})

    def write(self):
        rows = sorted(self.rows, key=lambda x: x["id"])
        dump(ROOT / "catalog/collections" / f"ecosystem-{self.name}.json",
             {"defaults": self.defaults, "resources": rows})
        print(self.name, len(rows))


def classes(source):
    return [node for node in ast.parse(source).body if isinstance(node, ast.ClassDef)]


# One card per domain. Variants share a card even where their action spaces differ.
DOMAINS = {
    "acrobot": "欠驱动双摆", "ball_in_cup": "杯接小球", "cartpole": "小车倒立摆",
    "cheetah": "平面奔跑", "dog": "仿生犬", "finger": "指尖旋转",
    "fish": "鱼体姿态与游动", "hopper": "单腿跳跃", "humanoid": "人形步态",
    "humanoid_CMU": "CMU 人形步态", "lqr": "线性二次调节", "manipulator": "机械臂搬运与插入",
    "pendulum": "单摆起立", "point_mass": "质点到达", "quadruped": "四足运动",
    "reacher": "平面臂到达", "stacker": "机械臂堆叠", "swimmer": "多节游动", "walker": "双足行走",
}


def control_suite(c):
    report = json.loads((ROOT / REPORT).read_text(encoding="utf-8"))
    groups = defaultdict(list)
    for row in report["records"]:
        groups[row["domain"]].append(row)
    if groups.keys() != DOMAINS.keys() or report["versions"]["dm-control"] != c.defaults["version"]:
        raise ValueError("Recheck Control Suite coverage")
    c.defaults.update(status="tested", verification="stepped", evidence=REPORT,
                      requires=["mujoco"], pins={"mujoco": report["versions"]["mujoco"]})
    for domain, runs in groups.items():
        file = f"dm_control/suite/{domain}.py"
        source = c.read(file)
        line = next(n for n, s in enumerate(source.splitlines(), 1) if s.startswith("SUITE ="))
        tasks = ", ".join(r["task"] for r in runs)
        dims = "/".join(map(str, sorted({r["shapes"]["action"][-1] for r in runs})))
        command = (f"python -m examples.control_suite.record --domain {domain} "
                   f"--steps 32 --seed 42 --out runs/dmc-{slug(domain)}")
        c.add(domain, "Control Suite · " + domain.replace("_", " "), "Control Suite · " + DOMAINS[domain],
              file, line,
              f"{tasks}. Action width {dims}. Record 32 random steps per task with the dmc extra. "
              "Each trace was read back. No policy score or completion claim.",
              f"任务 {tasks}。动作维度 {dims}。安装 dmc 可选依赖后可导出轨迹。"
              "已为每个任务随机控制 32 步并读回数据，未评测策略或任务达成。",
              ["dm-control", "mujoco", "continuous-control", "trajectory"],
              commands=[command], compatibility=["dmc-suite"],
              interface=dict(observation=f"Named arrays from suite.load('{domain}', task).observation_spec()",
                             action=f"Continuous vector of width {dims}, bounds from action_spec()",
                             phase="No external phase", timing="Per-task control_dt in the report"))


# g05 and longwam have separate file licenses.
POLICIES = """
act cosmos3 diffusion dm05 eo1 evo1 fastwam fineart_vla flux3 gaussian_actor groot
lawam lingbot_va lingbot_vla_v2 molmoact2 multi_task_dit pi0 pi05 pi0_fast smolvla
tdmpc vla_jepa vqbet wall_oss_05 wall_x xvla
""".split()


def policies(c):
    c.defaults.update(kind="architecture")
    for key in POLICIES:
        stem = "src/lerobot/policies/" + key + "/"
        model = stem + f"modeling_{key}.py"
        src = c.read(model)
        cfg = c.read(stem + f"configuration_{key}.py")
        if any("Licensed under the Apache License" not in t[:1200] for t in (src, cfg)):
            raise ValueError(f"Review file licenses for {key}")
        impl = next(x for x in classes(src) if x.name.endswith("Policy"))
        names = [dec.args[0].value for cls in classes(cfg) for dec in cls.decorator_list
                 if isinstance(dec, ast.Call) and ast.unparse(dec.func) == "PreTrainedConfig.register_subclass"]
        if not names:
            raise ValueError(f"Missing configuration key for {key}")
        settings = []
        for cls in classes(cfg):
            for item in cls.body:
                if (isinstance(item, ast.AnnAssign) and isinstance(item.value, ast.Constant)
                        and type(item.value.value) is int and isinstance(item.target, ast.Name)
                        and item.target.id in {"chunk_size", "horizon", "action_horizon", "action_chunk_size",
                                               "n_obs_steps", "action_dim", "max_action_dim", "n_action_steps"}):
                    settings.append(f"{item.target.id}={item.value.value}")
        info = ", ".join(names) + (". " + ", ".join(settings[:3]) if settings else "")
        title = "LeRobot · " + impl.name
        c.add(key, title, title, model, impl.lineno,
              f"Policy key {info}. Inspect configuration_{key}.py for defaults and sensors. "
              "Python 3.12+. Source only. Checkpoint licenses are separate.",
              f"策略标识及配置声明 {info}。传感器与具体配置见同目录 configuration_{key}.py。"
              "需要 Python 3.12 或更高版本。仅收录实现，权重另行授权。",
              ["lerobot", "policy", "pytorch", slug(key)])


# One representative registration per family, without duplicating difficulty variants.
MANI = {
    "tabletop/assembling_kits": "套件形状装配",
    "tabletop/lift_peg_upright": "夹取并立起销钉",
    "tabletop/peg_insertion_side": "侧向插销",
    "tabletop/pick_clutter_ycb": "杂物堆目标抓取",
    "tabletop/pick_cube": "抓取方块并移至目标",
    "tabletop/pick_single_ycb": "单个 YCB 物体抓取",
    "tabletop/place_sphere": "放置球体",
    "tabletop/plug_charger": "插入充电器",
    "tabletop/poke_cube": "用工具拨动方块",
    "tabletop/pull_cube": "拉动方块",
    "tabletop/pull_cube_tool": "用工具拉动方块",
    "tabletop/push_cube": "推动方块",
    "tabletop/push_t": "推动 T 形物体",
    "tabletop/roll_ball": "滚动小球",
    "tabletop/stack_cube": "堆叠方块",
    "tabletop/stack_pyramid": "金字塔堆叠",
    "tabletop/turn_faucet": "转动水龙头",
    "tabletop/two_robot_pick_cube": "双臂协作搬运方块",
    "tabletop/two_robot_stack_cube": "双臂协作堆叠",
    "humanoid/humanoid_pick_place": "人形机器人将苹果放入碗中",
    "humanoid/humanoid_stand": "人形机器人站立",
    "humanoid/transport_box": "人形机器人搬箱",
    "quadruped/quadruped_reach": "四足机器人到达目标",
    "quadruped/quadruped_spin": "四足机器人旋转",
    "dexterity/rotate_valve": "灵巧手旋转阀门",
    "dexterity/insert_flower": "灵巧手插花",
    "dexterity/rotate_single_object_in_hand": "手内物体旋转",
    "digital_twins/so100_arm/grasp_cube": "SO100 数字孪生抓取",
    "digital_twins/bridge_dataset_eval/put_on_in_scene": "Bridge 场景物体放置",
    "drawing/draw_triangle": "绘制三角形",
    "drawing/draw_svg": "绘制 SVG 轮廓",
    "fmb/fmb": "FMB 配件装配",
    "mobile_manipulation/open_cabinet_drawer": "移动操作开抽屉",
    "control/ant": "四足运动控制",
    "control/hopper": "单腿站立控制",
    "control/humanoid": "人形运动控制",
    "rotate_cube": "三指手调整方块姿态",
}


def maniskill(c):
    if "CC BY-NC 4.0" not in c.read("README.md"):
        raise ValueError("Check ManiSkill asset licensing")
    c.read("LICENSE-3RD-PARTY")
    for path, zh in MANI.items():
        key = path.split("/")[-1]
        file = f"mani_skill/envs/tasks/{path}.py"
        dec = next(d for cls in classes(c.read(file)) for d in cls.decorator_list
                   if isinstance(d, ast.Call) and ast.unparse(d.func) == "register_env")
        name = ast.literal_eval(dec.args[0])
        args = {arg.arg: ast.literal_eval(arg.value) for arg in dec.keywords
                if arg.arg in ("max_episode_steps", "asset_download_ids")}
        limit = args["max_episode_steps"]
        assets = ", ".join(args.get("asset_download_ids", []))
        en_extra = f" Declared asset IDs: {assets}." if assets else ""
        zh_extra = f" 注册时声明了资源 {assets}。" if assets else ""
        c.add(key, "ManiSkill · " + name, "ManiSkill · " + zh, file, dec.lineno,
              f"Import mani_skill.envs and use Gymnasium ID {name}. Cap {limit} steps.{en_extra} "
              "Source only. The README specifies CC BY-NC 4.0 for assets. Check individual terms.",
              f"导入 mani_skill.envs，按 Gymnasium 标识 {name} 查找。上限 {limit} 步。{zh_extra}"
              "仅收录源码。上游说明资产采用 CC BY-NC 4.0，使用前另核各项许可。",
              ["maniskill", "sapien", slug(path.split("/")[0])])

    for key, filename, cls, detail, zh in [
        ("pd-velocity", "pd_joint_vel", "PDJointVelController", "joint velocity targets", "关节速度目标"),
        ("ee-position", "pd_ee_pose", "PDEEPosController", "Cartesian position targets", "末端位置目标"),
        ("ee-pose", "pd_ee_pose", "PDEEPoseController", "Cartesian pose targets", "末端位姿目标"),
        ("pd-base", "pd_base_vel", "PDBaseVelController", "base velocities", "底盘速度目标"),
    ]:
        file = f"mani_skill/agents/controllers/{filename}.py"
        line = next(x.lineno for x in classes(c.read(file)) if x.name == cls)
        c.add(key, "ManiSkill · " + cls, "ManiSkill · " + zh, file, line,
              f"{cls} sets {detail}. Check {cls}Config for limits and joint names. Controller source only.",
              f"用 {cls} 设置{zh}，关节与限制见 {cls}Config。仅收录控制器源码。",
              ["maniskill", "pd-control"], kind="architecture")


ROBOSUITE = {
    "door": ("Open past 0.3 rad", "开门", "门轴转角大于 0.3 弧度"),
    "lift": ("Lift the cube above table height + 0.04 m", "抬起方块", "方块中心超过桌面 4 厘米"),
    "nut_assembly": ("Place nuts on pegs and move the gripper away", "螺母装配", "螺母套上销钉且夹爪离开"),
    "pick_place": ("Sort objects into bins and withdraw", "分拣放置", "物件进入各自分区且夹爪离开"),
    "stack": ("Reach positive stacking-stage reward", "方块堆叠", "堆叠阶段奖励为正"),
    "tool_hang": ("Assemble the frame and hang the tool", "悬挂工具", "支架装配和工具悬挂均通过"),
    "two_arm_handover": ("Transfer the raised hammer by its handle", "双臂交接",
                         "接收臂握柄，递出臂松手且锤子保持抬起"),
    "two_arm_lift": ("Raise the pot bottom over 0.1 m above the table", "双臂抬锅", "锅底高于桌面 10 厘米"),
    "two_arm_peg_in_hole": ("Require d < 0.06, -0.12 <= t <= 0.14 and cos > 0.95",
                            "双臂插销", "同时满足 d < 0.06、-0.12 ≤ t ≤ 0.14 和 cos > 0.95"),
    "two_arm_transport": ("Sort payload and trash into separate target bins", "双臂转运", "载荷和废料各自入箱"),
    "wipe": ("Wipe every marked spot", "擦拭桌面", "所有标记点均擦净"),
}


def robosuite(c):
    registry = c.read("robosuite/__init__.py")
    for key, (goal, zh, condition) in ROBOSUITE.items():
        file = f"robosuite/environments/manipulation/{key}.py"
        cls = classes(c.read(file))[0]
        if f"import {cls.name}" not in registry:
            raise ValueError(cls.name)
        methods = {m.name: m for m in cls.body if isinstance(m, ast.FunctionDef)}
        args = methods["__init__"].args
        defaults = {k.arg: ast.unparse(v) for k, v in zip(reversed(args.args), reversed(args.defaults))}
        hz, limit = defaults["control_freq"], defaults["horizon"]
        c.add(key, "robosuite · " + cls.name, "robosuite · " + zh,
              file, methods["_check_success"].lineno,
              f"{goal}. Use {cls.name} in robosuite.make. Defaults to {hz} Hz and {limit} steps. "
              "Source only. Check model and asset terms separately.",
              f"成功条件为{condition}。robosuite.make 的环境名是 {cls.name}，"
              f"默认控制频率 {hz} Hz，上限 {limit} 步。仅收录任务源码，模型和资产许可另核。",
              ["robosuite", "mujoco", "manipulation", "two-arm" if key.startswith("two_arm") else "single-arm"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--update-lock", action="store_true",
                        help="Replace the source hashes after a reviewed release change")
    args = parser.parse_args()
    hashes = {}
    collections = []
    lock = Path(__file__).with_name("sources.json")
    for name, collect in {
        "dmc": control_suite,
        "lerobot": policies,
        "maniskill": maniskill,
        "robosuite": robosuite,
    }.items():
        collection = Collection(name, args.sources)
        collect(collection)
        hashes[name] = dict(sorted(collection.hashes.items()))
        collections.append(collection)
    if not args.update_lock and hashes != json.loads(lock.read_text(encoding="utf-8")):
        raise ValueError("Source hashes differ. Review the pinned files before rebuilding.")
    for collection in collections:
        collection.write()
    if args.update_lock:
        dump(lock, hashes)


if __name__ == "__main__":
    main()
