"""Export the assembled MuJoCo model once for DCC playback. No networking."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import mujoco as mj

from examples.warehouse import rotors, world


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache", type=Path, default=Path.home() / ".cache" / "robotfoundry"
    )
    parser.add_argument("--runs", type=Path, default=Path("runs/warehouse"))
    args = parser.parse_args()
    cache = args.cache
    work = args.runs / "cycles"
    pack = work / "package"
    pack.mkdir(exist_ok=True, parents=True)
    for src in ("render.py", "encode.py"):
        shutil.copy(Path(__file__).parent / src, work / src)
    model = world.build(cache=cache)
    folder = cache / world.REVISION / "bitcraze_crazyflie_2"
    shutil.copyfile(folder / "LICENSE", pack / "CF2_LICENSE")
    (pack / "CF2_SOURCE.txt").write_text(
        "Meshes adapted from Bitcraze Crazyflie 2 via MuJoCo Menagerie\nhttps://github.com/google-deepmind/mujoco_menagerie/tree/"
        + world.REVISION
        + "/bitcraze_crazyflie_2\nThe rotor mesh has been separated for rotation.\n"
    )
    for src in (world.ROOT / "assets").glob("plant_*.png"):
        shutil.copy(src, pack / src.name)
    for log in (
        "fresh",
        "local",
        "results",
        "cart/normal",
        "cart/slip",
        "flight/delay",
        "flight/delay20",
    ):
        src = args.runs / (log + ".json")
        shutil.copy(src, pack / src.name)
    scene = {
        "rotors": rotors._ROTORS,
        "mesh": {},
        "geoms": [],
        "mats": {},
        "bodies": [],
    }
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
    print(len(scene["geoms"]), len(scene["mats"]), scene["mesh"].keys())
    print([g[:5] for g in scene["geoms"] if g[1] == 1])
    for p in pack.glob("*.json"):
        print(hashlib.sha256(p.read_bytes()).hexdigest(), p.name)


if __name__ == "__main__":
    main()
