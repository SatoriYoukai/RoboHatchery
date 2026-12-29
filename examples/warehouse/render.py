"""Render both warehouse trials from their measured poses, without re-simulating."""

from __future__ import annotations

import argparse
import json
from bisect import bisect_right
from contextlib import ExitStack, contextmanager
from pathlib import Path

import imageio_ffmpeg
import mujoco as mj
import numpy as np
from PIL import Image, ImageFilter

from . import cinema, rotors, world

SIZE = 1920, 1080
FPS = 24
# Four clean two-second excerpts from the master, in film seconds.
EXCERPTS = (0, 13.25, 19.5, 24.75)


def pose(model, data, frames, times, t):
    """Seek a measured trace. Use short-arc quaternion interpolation for each body."""
    i = min(len(times) - 1, max(1, bisect_right(times, t)))
    a, b = frames[i - 1], frames[i]
    f = np.clip((t - times[i - 1]) / (times[i] - times[i - 1]), 0, 1)
    for name in ("cf2", "cart", "bin"):
        q = model.jnt_qposadr[model.body(name).jntadr[0]]
        start, end = np.array(a[name], float), np.array(b[name], float)
        if start[3:] @ end[3:] < 0:
            end[3:] *= -1
        data.qpos[q:q + 7] = start + f * (end - start)
    mj.mj_normalizeQuat(model, data.qpos)
    for j, name in enumerate(("left", "right")):
        data.joint(name).qpos[0] = (1 - f) * a["wheels"][j] + f * b["wheels"][j]
    data.time = t
    rotors.animate(model, t)
    mj.mj_forward(model, data)


def _poster(model, data, renderer, opt, trial, times, out):
    """One viewpoint at 8.69 s on the local-ranging trial."""
    pose(model, data, trial["frames"], times, 8.69)
    drone = data.body("cf2").xpos
    cart = data.body("cart").xpos + np.array([0, 0, .08])
    eye = drone + (drone - cart) * .155 + np.array([-.104, -.069, 0])

    def unit(vector):
        return vector / np.linalg.norm(vector)

    forward = unit(unit(drone - eye) + unit(cart - eye))
    cam = mj.MjvCamera()
    mj.mjv_defaultFreeCamera(model, cam)
    cam.lookat[:] = eye + forward * .4
    cam.distance = .4
    cam.azimuth = np.degrees(np.arctan2(forward[1], forward[0]))
    cam.elevation = np.degrees(np.arcsin(forward[2]))
    renderer.update_scene(data, camera=cam, scene_option=opt)
    Image.fromarray(renderer.render()).save(out / "warehouse.png")


def _focus(renderer, frame, distance):
    """Keep the aircraft in focus using the same camera's metric depth buffer."""
    renderer.enable_depth_rendering()
    try:
        depth = renderer.render()
    finally:
        renderer.disable_depth_rendering()
    mask = Image.fromarray((depth > distance + .09).astype(np.uint8) * 255)
    # Premultiply before blurring so the near silhouette cannot bleed into the rack.
    layer = frame.copy()
    layer.putalpha(mask)
    layer = layer.convert("RGBa").resize((480, 270), Image.Resampling.BOX)
    layer = layer.filter(ImageFilter.GaussianBlur(1.6)).resize(SIZE).convert("RGBA")
    return Image.composite(layer.convert("RGB"), frame, mask.filter(ImageFilter.GaussianBlur(.6)))


@contextmanager
def _video(path, count):
    """Publish only after the encoder has closed and the frame count checks out."""
    temp = path.with_suffix(".partial.mp4")
    writer = imageio_ffmpeg.write_frames(
        str(temp), SIZE, fps=FPS, codec="libx264", quality=None, macro_block_size=2,
        output_params=["-preset", "medium", "-crf", "20", "-threads", "4",
                       "-movflags", "+faststart"],
    )
    writer.send(None)
    try:
        yield writer
    finally:
        writer.close()
    frames, _ = imageio_ffmpeg.count_frames_and_secs(str(temp))
    if frames != count:
        raise RuntimeError(f"{temp}: expected {count} frames, got {frames}")
    temp.replace(path)


def render(run: Path, out: Path, cache=None, preview_only=False, english_only=False):
    trials = {key: json.loads((run / f"{key}.json").read_text(encoding="utf-8"))
              for key in ("fresh", "local")}
    if any(trial["blocked"] != 1 or trial["mode"] != key for key, trial in trials.items()):
        raise ValueError("The shot list requires fresh and local trials with north blocked.")
    times = {key: [row["t"] for row in trial["frames"]] for key, trial in trials.items()}
    sequence = list(cinema.story(trials["fresh"], trials["local"], FPS))
    out.mkdir(exist_ok=True, parents=True)
    stills = {round(s * FPS) for s in (0, *cinema.PREVIEW_S)}
    excerpts = {round(s * FPS) + k for s in EXCERPTS for k in range(2 * FPS)}
    model = world.build(blocked=1, cache=cache)
    data = mj.MjData(model)
    opt = mj.MjvOption()
    opt.geomgroup[3:] = 0
    opt.sitegroup[:] = 0
    with ExitStack() as stack:
        renderer = stack.enter_context(mj.Renderer(model, height=SIZE[1], width=SIZE[0],
                                                   max_geom=max(5000, model.ngeom + 100)))
        _poster(model, data, renderer, opt, trials['local'], times['local'], out)
        if not preview_only:
            master = stack.enter_context(_video(out / "warehouse.mp4", len(sequence)))
            short = stack.enter_context(_video(out / "warehouse-preview.mp4", len(excerpts)))
            if not english_only:
                chinese = stack.enter_context(_video(out / "warehouse-zh.mp4", len(sequence)))
        for i, (key, t, cam, caption) in enumerate(sequence):
            if preview_only and i not in stills:
                continue
            pose(model, data, trials[key]["frames"], times[key], t)
            renderer.update_scene(data, camera=cam, scene_option=opt)
            image = Image.fromarray(renderer.render())
            if caption.shot in ("macro", "flight"):
                image = _focus(renderer, image, cam.distance)
            frame = cinema.overlay(image, caption)
            if preview_only:
                frame.save(out / f"shot-{i:04d}-{caption.shot}.jpg", quality=94)
                continue
            master.send(frame.tobytes())
            if i in excerpts:
                short.send(image.tobytes())
            if not english_only:
                chinese.send(cinema.overlay(image, caption, zh=True).tobytes())
            if (i + 1) % (4 * FPS) == 0:
                print(f"{i + 1}/{len(sequence)} frames", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=Path("runs/warehouse"))
    parser.add_argument("--out", type=Path, help="Defaults to the input directory")
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--preview-only", action="store_true", help="Save representative JPEGs only")
    parser.add_argument("--english-only", action="store_true", help="Skip the Chinese edition")
    args = parser.parse_args()
    render(args.run, args.out or args.run, args.cache, args.preview_only, args.english_only)


if __name__ == "__main__":
    main()
