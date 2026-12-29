"""Fixed overhead camera for one unbroken delivery and landing."""

import argparse
import hashlib
import json
from math import tau, cos, sin
from pathlib import Path

import imageio_ffmpeg as ff
import mujoco as mj
import numpy as np
from PIL import Image

from examples.mission2 import world
from examples.flight_lab import motors
from examples.warehouse import rotors


def load(runs):
    def read(name):
        log = json.loads((runs / (name + ".json")).read_bytes())
        if log["mode"] != name:
            raise ValueError(name)
        return log["frames"]

    frames, landing = read("main"), read("landing")
    if len(frames) != 15216 or frames[-1] != landing[0]:
        raise ValueError("Expected the uninterrupted accepted route")
    frames.extend(landing[1:])
    if len(frames) != 18316 or any(f["t"] != i / 500 for i, f in enumerate(frames)):
        raise ValueError("Missing 2 ms samples")
    rpm = np.array([f["rpm"] for f in frames])
    # Commands in a row apply to the following 2 ms interval.
    angles = np.zeros_like(rpm)
    angles[1:] = np.cumsum(rpm[:-1] * [1, -1, 1, -1] * tau / 30000, axis=0)
    return frames, angles


def position_blades(model, angles):
    for theta, i in zip(angles, motors.VISUAL_INDEX):
        geom = model.geom(f"cf2_rotor_{i}")
        mesh = model.geom_dataid[geom.id]
        x, y, _ = rotors._ROTORS[i]
        px, py, pz = model.mesh_pos[mesh]
        c, s = cos(theta), sin(theta)
        geom.pos[:] = (
            x + c * (px - x) - s * (py - y),
            y + s * (px - x) + c * (py - y),
            pz,
        )
        spin = np.array([cos(theta / 2), 0, 0, sin(theta / 2)])
        mj.mju_mulQuat(geom.quat, spin, model.mesh_quat[mesh])


def inset_clock(timeline):
    """Follow the delivery only. Hold when the cut rewinds or changes trial."""
    if len(timeline) != 1509 or timeline[44]["clip"] != "reveal":
        raise ValueError("Expected the 19 Millimetres camera timeline")
    t = timeline[44]["t"]
    result = []
    for i, row in enumerate(timeline):
        clip, case = row["clip"], row["case"]
        if i != row["i"] or not 0 <= row["t"] <= 36.63:
            raise ValueError("Invalid playback frame")
        hold = (
            clip in ("bite", "brake", "scan")
            or case not in ("main", "landing")
            or row["t"] < t - 1e-8
        )
        if not hold:
            t = max(t, row["t"])
        result.append(dict(i=i, t=t, hold=hold, clip=clip, case=case))
    if t != 36.63:
        raise ValueError("The landing continuation is missing")
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=Path, default=Path("runs/mission2"))
    p.add_argument("--out", type=Path, default=Path("runs/mission2/overhead"))
    p.add_argument("--cache", type=Path)
    timing = p.add_mutually_exclusive_group()
    timing.add_argument("--timeline", type=Path, help="Director playback timeline")
    timing.add_argument("--clock", type=Path, help="Previously exported inset clock")
    args = p.parse_args()
    out = args.out
    out.mkdir(exist_ok=True, parents=True)
    m = world.build(cache=args.cache)
    m.vis.global_.orthographic = 1
    m.vis.global_.fovy = 3.25
    d = mj.MjData(m)
    cam = mj.MjvCamera()
    mj.mjv_defaultFreeCamera(m, cam)
    cam.lookat[:] = (0, 0.40, 0.0)
    cam.distance, cam.azimuth, cam.elevation = 4.62, 90, -82
    opt = mj.MjvOption()
    opt.geomgroup[3:] = 0
    opt.sitegroup[:] = 0
    frames, angles = load(args.runs)
    with mj.Renderer(m, height=720, width=1280, max_geom=5000) as renderer:

        def render(k):
            d.qpos[:] = frames[k]["qpos"]
            d.time = k / 500
            position_blades(m, angles[k])
            mj.mj_forward(m, d)
            renderer.update_scene(d, camera=cam, scene_option=opt)
            return renderer.render()

        sync = args.clock is not None or args.timeline is not None
        if sync:
            if args.timeline:
                timeline = inset_clock(json.loads(args.timeline.read_bytes()))
                (out / "clock.json").write_text(
                    json.dumps(timeline, indent=1), encoding="utf-8"
                )
            else:
                timeline = json.loads(args.clock.read_bytes())
            name, fps, size = "sync", 24, (960, 540)
        else:
            timeline = [dict(i=i, t=i / 100, hold=False) for i in range(3664)]
            name, fps, size = "main100", 100, (1280, 720)
        metadata = []
        writer = ff.write_frames(
            str(out / f"{name}.partial.mp4"),
            size,
            fps=fps,
            quality=None,
            macro_block_size=2,
            codec="libx264rgb" if sync else "libx264",
            pix_fmt_out="rgb24" if sync else "yuv420p",
            output_params=[
                "-crf",
                "0" if sync else "15",
                "-preset",
                "veryfast",
                "-threads",
                "4",
                "-movflags",
                "+faststart",
            ],
        )
        writer.send(None)
        last = -1
        try:
            for i, cue in enumerate(timeline):
                t = cue["t"]
                k = round(500 * t)
                if (
                    i != cue["i"]
                    or not last <= k < len(frames)
                    or abs(k / 500 - t) > 0.00100001
                ):
                    raise ValueError((i, cue, last, k))
                if k != last:
                    rgb = render(k)
                    if sync:
                        rgb = np.asarray(
                            Image.fromarray(rgb).resize(size, Image.Resampling.LANCZOS)
                        )
                    digest = hashlib.sha256(rgb.tobytes()).hexdigest()
                writer.send(rgb)
                last = k
                x, y, z = frames[k]["cf2"][:3]
                h = (y - cam.lookat[1]) * sin(np.deg2rad(82)) + z * cos(np.deg2rad(82))
                scale = size[1] / m.vis.global_.fovy
                center = [
                    float(size[0] / 2 + scale * x),
                    float(size[1] / 2 - scale * h),
                ]
                metadata.append(
                    dict(
                        i=i,
                        t=t,
                        k=k,
                        hold=cue["hold"],
                        cf2_px=center,
                        source_s=k / 500,
                        rgb_sha256=digest,
                    )
                )
                if i % 200 == 0:
                    print(i, len(timeline), flush=True)
        finally:
            writer.close()
        temp = out / f"{name}.partial.mp4"
        n, _ = ff.count_frames_and_secs(str(temp))
        if n != len(metadata):
            raise ValueError("frame count")
        (out / f"{name}.json").write_text(
            json.dumps(metadata, indent=1), encoding="utf-8"
        )
        temp.replace(out / f"{name}.mp4")


if __name__ == "__main__":
    main()
