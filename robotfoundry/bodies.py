"""Optional Menagerie models with a deterministic, actuator-driven bench exercise."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass
import hashlib
import json
from math import cos, pi
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.request import urlopen

import mujoco as mj
import numpy as np


_LOCK = json.loads(Path(__file__).with_name("body_lock.json").read_text(encoding="utf-8"))
REVISION = _LOCK["revision"]
_SOURCE = f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/{REVISION}"


@dataclass(frozen=True)
class Preset:
    folder: str
    xml: str
    license: str
    start: dict[str, float]
    goal: dict[str, float]
    camera: tuple[float, float, float, float, float, float]
    key: str | None = None
    support: str | None = None


PRESETS = {
    "g1": Preset(
        "unitree_g1", "g1_with_hands.xml", "BSD-3-Clause",
        # The upstream stand key rounds these two thumb targets past the joint limits.
        {"left_hand_thumb_1_joint": 1.0472, "right_hand_thumb_1_joint": -1.0472},
        {
            "right_shoulder_pitch_joint": -0.95,
            "right_shoulder_roll_joint": -0.47,
            "right_elbow_joint": -0.54,
            "right_wrist_roll_joint": 1.15,
            "right_hand_index_0_joint": 0.63,
            "right_hand_middle_0_joint": 0.63,
        },
        (0.03, -0.11, 0.68, 2.0, 202, -10), "stand", "pelvis",
    ),
    "allegro": Preset(
        "wonik_allegro", "right_hand.xml", "BSD-2-Clause", {"tha0": 0.64},
        {
            **{f"{finger}a{i}": value
               for finger in ("ff", "mf", "rf")
               for i, value in enumerate((0, 0.94, 1.05, 0.56))},
            "tha0": 1.30, "tha1": 0.43, "tha2": 0.55, "tha3": 0.43,
        },
        (0.017, -0.01, 0.025, 0.34, 55, -34),
    ),
}


def _read_asset(path: Path, url: str, expected: str, fetch: bool) -> bytes:
    if path.is_file():
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() == expected:
            return data
        if not fetch:
            raise ValueError(f"SHA-256 mismatch for {path}. Use --fetch to repair the cache.")
    elif not fetch:
        raise FileNotFoundError(f"Missing {path}. Run once with --fetch.")

    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as response:
                data = response.read()
            break
        except OSError:
            if attempt == 2:
                raise
            sleep(2**attempt)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch from {url}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    try:
        Path(tmp.name).replace(path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
    return data


def load_assets(name: str, *, cache: Path | None = None,
                fetch: bool = False) -> dict[str, bytes]:
    """Return verified MJCF and mesh bytes with upstream relative paths."""
    spec = PRESETS[name]
    root = Path(cache or Path.home() / ".cache" / "robotfoundry") / REVISION / spec.folder

    def read(item):
        filename, digest = item
        url = f"{_SOURCE}/{spec.folder}/{filename}"
        return filename, _read_asset(root / filename, url, digest, fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        assets = dict(pool.map(read, _LOCK["files"][spec.folder].items()))
    del assets["LICENSE"]
    return assets


def load_body(name: str, *, cache: Path | None = None, fetch: bool = False,
              bench: bool = False) -> mj.MjModel:
    """Compile verified bytes. By default load the original, unmounted model offline."""
    spec = PRESETS[name]
    assets = load_assets(name, cache=cache, fetch=fetch)
    if not bench:
        return mj.MjModel.from_xml_string(assets.pop(spec.xml).decode(), assets=assets)

    weld = (f'<equality><weld body1="{spec.support}"/></equality>' if spec.support else "")
    scene = f"""
    <mujoco>
      <include file="{spec.xml}"/>
      {weld}
      <visual>
        <headlight ambient=".39 .39 .43" diffuse=".56 .56 .6" specular=".3 .3 .3"/>
      </visual>
      <asset>
        <texture type="skybox" builtin="gradient" rgb1=".10 .19 .29"
                 rgb2=".47 .58 .65" width="256" height="1536"/>
      </asset>
      <worldbody>
        <light pos="1 0 2" dir="-.5 .5 -1" directional="true" diffuse=".46 .39 .30"/>
        <light pos="-1 0 1" dir="1 -.2 -.3" directional="true" diffuse=".50 .75 .94"/>
      </worldbody>
    </mujoco>"""
    return mj.MjModel.from_xml_string(scene, assets=assets)


def run_demo(name: str, *, cache: Path | None = None, fetch: bool = False,
             output: Path | None = None) -> dict:
    """Drive a smooth open-loop excursion and measure a joint's actual travel."""
    spec = PRESETS[name]
    if output and output.suffix.lower() not in {".gif", ".png"}:
        raise ValueError("Choose a .gif or .png output")
    if output:
        try:
            from PIL import Image
        except ImportError as exc:
            raise RuntimeError("Install the video extra to render PNG or GIF images") from exc
    model = load_body(name, cache=cache, fetch=fetch, bench=True)
    data = mj.MjData(model)
    if spec.key:
        mj.mj_resetDataKeyframe(model, data, model.key(spec.key).id)
    for act, value in spec.start.items():
        idx = model.actuator(act).id
        data.ctrl[idx] = value
        data.qpos[model.jnt_qposadr[model.actuator_trnid[idx, 0]]] = value
    start = data.ctrl.copy()
    target = start.copy()
    for act, value in spec.goal.items():
        target[model.actuator(act).id] = value
    low, high = model.actuator_ctrlrange.T
    if np.any((target < low) | (target > high) | (start < low) | (start > high)):
        raise ValueError("Preset outside the actuator control range")
    probe = model.joint(model.actuator_trnid[np.argmax(abs(target - start)), 0]).name
    initial = data.joint(probe).qpos[0]
    travel = 0.0
    camera = mj.MjvCamera()
    camera.lookat[:] = spec.camera[:3]
    camera.distance, camera.azimuth, camera.elevation = spec.camera[3:]
    options = mj.MjvOption()
    options.geomgroup[3] = 0  # Menagerie collision proxies
    frames = []
    steps = round(2.5 / model.opt.timestep)
    capture = {round(i * steps / 50) for i in range(1, 51)}
    if output and output.suffix.lower() == ".png":
        capture = {round(steps * 0.36)}
    with mj.Renderer(model, height=480, width=640) if output else nullcontext() as renderer:
        for step in range(1, steps + 1):
            phase = 0.5 - 0.5 * cos(2 * pi * step / steps)
            data.ctrl[:] = start + phase * (target - start)
            mj.mj_step(model, data)
            travel = max(travel, abs(data.joint(probe).qpos[0] - initial))
            if renderer and step in capture:
                renderer.update_scene(data, camera=camera, scene_option=options)
                frames.append(Image.fromarray(renderer.render()))
    if (np.any(data.warning.number) or not np.isfinite(data.qpos).all()
            or not np.isfinite(data.qvel).all() or travel < 0.1):
        raise RuntimeError("Bench simulation failed its motion or stability check")
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        if len(frames) == 1:
            frames[0].save(output)
        else:
            frames[0].save(output, save_all=True, append_images=frames[1:], duration=50, loop=0)
    return {
        "preset": name, "revision": REVISION, "license": spec.license,
        "nq": model.nq, "nv": model.nv, "nu": model.nu, "steps": steps,
        "seconds": round(data.time, 5), "probe_joint": probe,
        "max_excursion_rad": round(float(travel), 5), "frames": len(frames),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preset", choices=PRESETS)
    parser.add_argument("--fetch", action="store_true", help="Download missing or invalid assets")
    parser.add_argument("--cache", type=Path, help="Cache root (default ~/.cache/robotfoundry)")
    parser.add_argument("--output", type=Path, help="Optional animated GIF or mid-motion PNG")
    args = parser.parse_args()
    try:
        result = run_demo(args.preset, cache=args.cache, fetch=args.fetch, output=args.output)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
