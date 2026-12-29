"""Run a pinned MuJoCo Menagerie scene from verified, on-demand assets."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

import mujoco as mj
import numpy as np

from .bodies import _read_asset


_LOCK = json.loads(Path(__file__).with_name("menagerie_lock.json").read_text(encoding="utf-8"))
REVISION = _LOCK["revision"]
MODELS = _LOCK["models"]
_SOURCE = f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/{REVISION}"
STEPS = 100


def load_scene(name: str, *, cache: Path | None = None, fetch: bool = False) -> mj.MjModel:
    """Compile one complete upstream scene. Network access requires explicit opt-in."""
    spec = MODELS[name]
    folder = spec["folder"]
    root = Path(cache or Path.home() / ".cache" / "robotfoundry") / REVISION / folder

    def read(item):
        filename, digest = item
        url = f"{_SOURCE}/{folder}/{quote(filename)}"
        return filename, _read_asset(root / filename, url, digest, fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        assets = dict(pool.map(read, spec["files"].items()))
    del assets["LICENSE"]
    if len({Path(f).name.lower() for f in assets}) == len(assets):
        xml = assets.pop(spec["scene"]).decode("utf-8-sig")
        return mj.MjModel.from_xml_string(xml, assets=assets)
    # MuJoCo 3.3.7's in-memory loader flattens names. Preserve subdirectories for
    # distinct collision and visual meshes that have identical basenames.
    with TemporaryDirectory() as folder_name:
        for filename, content in assets.items():
            dest = Path(folder_name) / filename
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        return mj.MjModel.from_xml_path(str(Path(folder_name) / spec["scene"]))


def _camera(model, data, name):
    """Fit the visible robot boxes in the view, leaving out ground and props."""
    cam = mj.MjvCamera()
    mj.mjv_defaultFreeCamera(model, cam)
    if name == "mj-franka-emika-panda-hand":
        cam.azimuth, cam.elevation = 35, -26
    angles = {
        "mj-rainbow-robotics-rby1": (155, -15),
        "mj-shadow-dexee": (-50, -48),
        "mj-google-robot": (145, -14),
        "mj-ufactory-xarm7-hand": (145, -32),
        "mj-dynamixel-2r": (53, -25),
        "mj-aloha": (72, -22),
        "mj-trossen-wxai": (105, -18),
        "mj-hello-robot-stretch-3": (-155, -18),
    }
    if name in angles:
        cam.azimuth, cam.elevation = angles[name]
    corners = np.array(list(product((-1, 1), repeat=3)))
    points = []
    for i, body in enumerate(model.geom_bodyid):
        if not body or model.geom_group[i] > 2 or not model.geom_rgba[i, 3]:
            continue
        if model.body(body).name in {"table", "object", "object1", "object2"}:
            continue
        box = model.geom_aabb[i]
        local = box[:3] + corners * box[3:]
        points.extend(local @ data.geom_xmat[i].reshape(3, 3).T + data.geom_xpos[i])
    if not points:
        return cam
    azimuth, elevation = np.deg2rad([cam.azimuth, cam.elevation])
    side = np.array([np.sin(azimuth), -np.cos(azimuth), 0])
    forward = np.array([np.cos(azimuth) * np.cos(elevation),
                        np.sin(azimuth) * np.cos(elevation), np.sin(elevation)])
    axes = np.stack([side, np.cross(side, forward), forward])
    projected = np.asarray(points) @ axes.T
    center = (projected.min(axis=0) + projected.max(axis=0)) / 2
    cam.lookat[:] = center @ axes
    x, y, depth = (projected - center).T
    height = np.maximum(abs(x) * 0.75, abs(y))
    cam.distance = np.max(1.17 * height / np.tan(np.deg2rad(model.vis.global_.fovy / 2)) - depth)
    if name in angles or name in {"mj-fourier-n1", "mj-unitree-h1", "mj-robotis-op3",
                                 "mj-pal-tiago", "mj-ufactory-lite6", "mj-ufactory-xarm7",
                                 "mj-booster-t1", "mj-berkeley-humanoid"}:
        cam.distance *= 1.15
    return cam


def _render(model, data, name, dest):
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Install the video extra for PNG rendering") from exc
    opt = mj.MjvOption()
    opt.geomgroup[3:] = 0
    opt.sitegroup[:] = 0
    model.vis.quality.shadowsize = min(model.vis.quality.shadowsize, 1024)
    model.vis.global_.offwidth = 640
    model.vis.global_.offheight = 480
    model.vis.headlight.ambient[:] = np.maximum(model.vis.headlight.ambient, 0.44)
    with mj.Renderer(model, height=480, width=640) as renderer:
        renderer.update_scene(data, camera=_camera(model, data, name), scene_option=opt)
        dest.parent.mkdir(exist_ok=True, parents=True)
        Image.fromarray(renderer.render()).save(dest, format="PNG")


def verify(name: str, *, cache: Path | None = None, fetch: bool = False,
           output: Path | None = None) -> dict:
    """Check the first keyframe (or reset state) under the original constant controls."""
    model = load_scene(name, cache=cache, fetch=fetch)
    data = mj.MjData(model)
    if model.nkey:
        mj.mj_resetDataKeyframe(model, data, 0)
    mj.mj_forward(model, data)
    if output:
        _render(model, data, name, output)
    started = data.time
    max_speed = 0.0
    for _ in range(STEPS):
        mj.mj_step(model, data)
        if not (np.isfinite(data.qpos).all() and np.isfinite(data.qvel).all()
                and np.isfinite(data.qacc).all()) or data.warning.number.any():
            raise RuntimeError(f"{name} failed at t={data.time} with {data.warning.number}")
        max_speed = max(max_speed, float(np.max(np.abs(data.qvel))))
    elapsed = data.time - started
    if not np.isclose(elapsed, STEPS * model.opt.timestep):
        raise RuntimeError(f"{name}: simulation time did not advance as expected")
    return {
        "id": name, "revision": REVISION, "scene": MODELS[name]["scene"],
        "license": MODELS[name]["license"], "mujoco": mj.__version__,
        "nq": model.nq, "nv": model.nv, "nu": model.nu,
        "reset": "keyframe-0" if model.nkey else "default",
        "steps": STEPS, "seconds": round(elapsed, 8), "warnings": 0,
        "peak_abs_qvel": round(max_speed, 7),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", help="Scene ID. Omit to list available scenes.")
    parser.add_argument("--cache", type=Path, help="Cache root (default ~/.cache/robotfoundry)")
    parser.add_argument("--fetch", action="store_true", help="Fetch missing or invalid files")
    parser.add_argument("--output", type=Path, help="Optional initial-state PNG")
    args = parser.parse_args()
    if not args.name:
        for name, spec in MODELS.items():
            print(f"{name:35} {spec['category']:20} {spec['bytes']/1e6:6.2f} MB  {spec['title']}")
        return
    if args.name not in MODELS:
        parser.error("Unknown scene. Omit the scene ID for a list.")
    if args.output and args.output.suffix.lower() != ".png":
        parser.error("Choose a .png output.")
    try:
        print(json.dumps(verify(args.name, cache=args.cache, fetch=args.fetch,
                                output=args.output), indent=2))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
