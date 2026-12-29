"""Sample immutable MuJoCo mission trajectories for the Cycles camera cut."""

from pathlib import Path
import argparse
import gzip
import hashlib
import json
import math
import shutil
from bisect import bisect_right
import numpy as np
import mujoco as mj
from examples.warehouse import rotors
from examples.warehouse import world as basis
from examples.mission2 import world
from .shots import make_cuts, choose_camera

FPS = 24
ROOT = Path(__file__).resolve().parent


def stage(cache, pack):
    model = world.build(cache=cache)
    folder = cache / basis.REVISION / "bitcraze_crazyflie_2"
    shutil.copyfile(folder / "LICENSE", pack / "CF2_LICENSE")
    (pack / "CF2_SOURCE.txt").write_text(
        "Meshes adapted from Bitcraze Crazyflie 2 via MuJoCo Menagerie\nhttps://github.com/google-deepmind/mujoco_menagerie/tree/"
        + basis.REVISION
        + "/bitcraze_crazyflie_2\nThe rotor mesh has been separated for rotation.\n",
        encoding="utf-8",
    )
    for src in (basis.ROOT / "assets").glob("plant_*.png"):
        shutil.copy(src, pack / src.name)
    scene = dict(rotors=rotors._ROTORS, mesh={}, geoms=[], mats={}, bodies=[])
    for i in range(model.nbody):
        scene["bodies"].append(
            [
                model.body(i).name,
                model.body_pos[i].tolist(),
                int(model.body_parentid[i]),
            ]
        )
    for i in range(model.ngeom):
        if model.geom_group[i] == 3:
            continue
        g = model.geom(i)
        b = int(model.geom_bodyid[i])
        kind = mj.mjtGeom(model.geom_type[i]).name[7:].lower()
        matid = int(model.geom_matid[i])
        assert matid >= 0
        mat = model.mat(matid).name
        scene["mats"][mat] = list(map(float, model.mat_rgba[matid, :3]))
        mesh = None
        if kind == "mesh":
            m = int(model.geom_dataid[i])
            mesh = model.mesh(m).name
            start = model.mesh_vertadr[m]
            end = start + model.mesh_vertnum[m]
            sf = model.mesh_faceadr[m]
            ef = sf + model.mesh_facenum[m]
            scene["mesh"][mesh] = [
                model.mesh_vert[start:end].astype("float64").round(10).tolist(),
                model.mesh_face[sf:ef].tolist(),
            ]
        scene["geoms"].append(
            [
                g.name,
                b,
                kind,
                mat,
                mesh,
                g.pos.tolist(),
                g.quat.tolist(),
                g.size.tolist(),
            ]
        )
    (pack / "scene.json").write_text(json.dumps(scene, separators=(",", ":")))
    print(len(scene["geoms"]), "visible geometries,", len(scene["bodies"]), "bodies")
    return model


class Flight:
    def __init__(self, model, source):
        self.model = model
        self.data = mj.MjData(model)
        log = json.loads(source.read_text(encoding="utf-8"))
        fs = log.pop("frames")
        self.meta = log
        self.times = np.array([x["t"] for x in fs])
        self.q = np.array([x["qpos"] for x in fs])
        self.names = [model.body(i).name for i in range(1, model.nbody)]
        self.rpm = np.array([x["rpm"] for x in fs])
        self.values = {
            k: np.array([f[k] for f in fs])
            for k in ("wind", "target", "cart_speed_m_s", "cf2_roll_deg", "cf2_error_m")
            if k in fs[0]
        }
        dtheta = (
            (self.rpm[1:] + self.rpm[:-1]) * math.pi / 60 * np.diff(self.times)[:, None]
        )
        self.phase = np.vstack([np.zeros((1, 4)), np.cumsum(dtheta, axis=0)])
        # Inverse of CF2X visual rotor order (2, 0, 1, 3).
        self.ids = [1, 2, 0, 3]
        self.vel = np.empty(model.nv)
        if not np.all(np.diff(self.times) > 0):
            raise RuntimeError("Non-monotone log")
        if self.q.shape != (len(fs), model.nq):
            raise RuntimeError("Model and log dimensions differ")
        errors = []
        for index in range(0, len(fs), 100):
            f = fs[index]
            self.data.qpos[:] = self.q[index]
            mj.mj_kinematics(model, self.data)
            for name in ("cart", "bin", "cf2"):
                errors.append(np.linalg.norm(self.data.body(name).xpos - f[name][:3]))
        print(source.name, "total", self.times[-1], "pose check", max(errors))
        if max(errors) > 0.00001:
            raise RuntimeError("Unexpected pose convention")

    def stats(self, t, poses):
        index = max(0, min(len(self.times) - 1, round((t - self.times[0]) * 500)))
        r = {k: data[index] for k, data in self.values.items()}
        r.update(
            source_time=self.times[index],
            rpm=self.rpm[index],
            drone=poses["cf2"][:3],
            cart=poses["cart"][:3],
            parts=[poses["bearing_" + str(n)][:3] for n in range(6)],
        )
        base = poses["bin"]
        p = poses["bearing_4"]

        def normal(x):
            rot = np.empty(9)
            mj.mju_quat2Mat(rot, x[3:])
            return rot.reshape(3, 3)[:, 2]

        a = normal(base)
        z = normal(p)
        c = abs(a @ z)
        radius, half = self.model.geom("bearing_4_case").size[:2] * 1000
        floor = (
            self.model.geom("tote_base").pos[2] + self.model.geom("tote_base").size[2]
        )
        r["gap_mm"] = (
            1000 * ((p[:3] - base[:3]) @ a - floor)
            - half * c
            - radius * math.sqrt(max(0, 1 - c * c))
        )
        r["tote"] = base
        return r

    def sample(self, t):
        if t < self.times[0] - 1e-5 or t > self.times[-1] + 1e-5:
            raise ValueError(t)
        j = max(1, min(len(self.times) - 1, bisect_right(self.times, t)))
        dt = self.times[j] - self.times[j - 1]
        delta = t - self.times[j - 1]
        q = self.data.qpos
        q[:] = self.q[j - 1]
        mj.mj_differentiatePos(self.model, self.vel, dt, q, self.q[j])
        mj.mj_integratePos(self.model, q, self.vel, delta)
        mj.mj_kinematics(self.model, self.data)
        poses = np.concatenate((self.data.xpos[1:], self.data.xquat[1:]), axis=1)
        speed = self.rpm[j - 1] + 0.5 * (self.rpm[j] - self.rpm[j - 1]) * delta / dt
        spin = self.phase[j - 1] + delta * math.tau / 60 * speed
        return dict(zip(self.names, poses)), spin[self.ids], speed[self.ids]


def native(x):
    if isinstance(x, np.ndarray):
        return x.tolist()
    if isinstance(x, np.generic):
        return x.item()
    raise TypeError(type(x))


def bake(model, runs, pack, work, cuts):
    timeline = []
    track_cache = {}
    index = 0
    clip_index = []
    with gzip.open(
        pack / "animation.gz", "wt", encoding="utf-8", compresslevel=3
    ) as out:
        for cut in cuts:
            n, clip, key, t0, t1 = cut
            if key not in track_cache:
                track_cache[key] = Flight(model, runs / (key + ".json"))
                if key == "landing":
                    main = track_cache["main"]
                    land = track_cache[key]
                    if abs(main.times[-1] - land.times[0]) > 1e-8 or not np.allclose(
                        main.q[-1], land.q[0], atol=1e-8
                    ):
                        raise RuntimeError(
                            "Landing must continue the accepted main state"
                        )
                    land.phase += main.phase[-1]
            track = track_cache[key]
            rate = (t1 - t0) * FPS / max(n - 1, 1)
            print(index, index + n, clip, key, round(t0, 3), round(t1, 3), flush=True)
            clip_index.append([index, index + n, clip, key, t0, t1])
            for j in range(n):
                samples = []
                for off in (-0.19, 0, 0.19):
                    u = max(0, min(1, (j + off) / (n - 1)))
                    t = t0 + (t1 - t0) * u
                    poses, spin, rpm = track.sample(t)
                    cam = choose_camera(clip, u, t, poses, track)
                    record = dict(
                        i=index,
                        t=t,
                        clip=clip,
                        case=key,
                        rate=rate,
                        rel=j,
                        frames=n,
                        **cam,
                    )
                    if off == 0:
                        center = {**record, **track.stats(t, poses)}
                    samples.append(
                        dict(
                            frame=record,
                            poses=np.stack(list(poses.values())).round(10),
                            rotor=np.remainder(spin, math.tau).tolist(),
                            rpm=rpm.tolist(),
                        )
                    )
                timeline.append(center)
                out.write(
                    json.dumps(samples, default=native, separators=(",", ":")) + "\n"
                )
                index += 1
    # The cutaway is rendered as a separate contiguous pass and inserted in the edit.
    extra = clip_index.pop()
    at = next(j for j, c in enumerate(clip_index) if c[2] == "accelerate")
    clip_index.insert(at, extra)
    edit = []
    shots = []
    for a, b, *info in clip_index:
        start = len(edit)
        for row in timeline[a:b]:
            edit.append({**row, "source_i": row["i"], "i": len(edit)})
        shots.append([start, len(edit), *info])
    (work / "source_cuts.json").write_text(json.dumps(clip_index), encoding="utf-8")
    timeline = edit
    clip_index = shots
    (work / "timeline.json").write_text(
        json.dumps(timeline, default=native, separators=(",", ":")), encoding="utf-8"
    )
    (work / "cuts.json").write_text(json.dumps(clip_index, indent=2), encoding="utf-8")
    (work / "sources.json").write_text(
        json.dumps(
            {
                k: hashlib.sha256((runs / (k + ".json")).read_bytes()).hexdigest()
                for k in track_cache
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print("Duration", index / FPS, "Frames", index)


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--cache", type=Path, default=Path.home() / ".cache" / "robotfoundry"
    )
    p.add_argument("--runs", type=Path, default=Path("runs/mission2"))
    p.add_argument("--pack", type=Path, default=Path("package"))
    p.add_argument("--work", type=Path, default=Path("work"))
    p.add_argument("--export-only", action="store_true")
    a = p.parse_args()
    for target in (a.pack, a.work):
        target.mkdir(exist_ok=True)
    pack = a.pack
    for module in ("render.py", "warehouse_art.py"):
        shutil.copyfile(ROOT / module, pack / module)
    model = stage(a.cache, pack)
    if not a.export_only:
        bake(model, a.runs, pack, a.work, make_cuts(a.runs))


if __name__ == "__main__":
    main()
