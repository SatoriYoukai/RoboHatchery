"""Render a side-by-side replay of a single held-out drift case."""

import argparse
import json
from pathlib import Path

import imageio_ffmpeg
import mujoco as mj
import numpy as np
from PIL import Image, ImageDraw

from robotfoundry.policy import Policy
from robotfoundry.scene import layout_for, make_xml
from robotfoundry.sim import run
from robotfoundry.video import _font

from .run import Pick, Place

SEED, DRIFT = 922005, 17
SIZE = (1280, 720)
INK, WHITE, MINT, CORAL = "#0D2033", "#F4FAFF", "#5CE7C0", "#FF967D"


def episodes(folder):
    fit = json.loads((folder / "fit.json").read_text(encoding="utf-8"))
    if fit["kind"] != "drift":
        raise ValueError("Use a drift training directory")
    base = Policy.load(folder / "base.npz")
    records = []
    for learned in (False, True):
        place = Place(base, lambda x, early: fit["slope"] * x + fit["intercept_mm"] if learned else 0.)
        report, trace = run(SEED, 1, pick=Pick(base, DRIFT), place=place, capture=place.observe)
        if learned and not report["success"] or not learned and report["failure"] != "place_battery":
            raise ValueError(f"Unexpected outcome for seed {SEED}")
        records.append((report, trace, place))
    end_pick = np.flatnonzero(records[0][1]["stage"] == "lift")[-1] + 1
    np.testing.assert_array_equal(records[0][1]["qpos"][:end_pick], records[1][1]["qpos"][:end_pick])
    return records


def pose(model, data, trace, index):
    # Reconstruct a saved state for visualization only, without stepping physics.
    data.qpos[:] = trace["qpos"][index]
    data.qvel[:] = trace["qvel"][index]
    data.ctrl[:] = trace["ctrl"][index]
    mj.mj_forward(model, data)


def shot(renderer, data, camera):
    renderer.update_scene(data, camera=camera)
    return Image.fromarray(renderer.render())


def compose(images, time, measured, correction, failed, seated):
    canvas = Image.new("RGB", SIZE, INK)
    draw = ImageDraw.Draw(canvas)

    def label(x, y, text, size, color=WHITE, mono=False, anchor="lm"):
        font = _font(size, mono)
        draw.text((x, y), text, fill=color, font=font, anchor=anchor)

    label(26, 41, "One pick, 17 mm off center", 46)
    label(1252, 30, "RoboHatchery", 28, MINT, anchor="rm")
    label(1252, 62, f"MuJoCo  /  seed {SEED}", 20, "#BCD1E1", True, "rm")
    for i, (x, picture, color, title) in enumerate(zip(
            (16, 644), images, (CORAL, MINT), ("Nominal placement", "Learned correction"))):
        draw.rectangle((x, 91, x + 619, 94), color)
        label(x + 10, 119, title, 29)
        command = 0 if not i else correction
        label(x + 606, 119, f"{command:+.1f} mm" if i else "0.0 mm", 27, color, True, "rm")
        canvas.paste(picture, (x, 146))
        if (i and seated) or (not i and failed):
            status = "SEATED" if i else "FAILED  /  FROZEN"
            end = x + (142 if i else 272)
            draw.rounded_rectangle((x + 15, 533, end, 575), 8, fill=color)
            label(x + 30, 554, status, 24, INK, True)
    if seated:
        title = f"The {correction:.1f} mm correction seated the battery."
        note = "A direct geometric correction also passed this case."
    elif failed:
        title = "The battery caught the left rim."
        note = "The nominal replay stops at the simulator's failed release check."
    elif time >= 2.56:
        title = f"Battery center measured {abs(measured):.1f} mm left of the wrist."
        note = f"Only the right policy uses that reading. It shifts placement {correction:.1f} mm right."
    else:
        title = "The gripper picks up the battery off center."
        note = "Both replays use identical pick commands in the same scene."
    label(26, 629, title, 32)
    label(26, 675, note, 24, "#BCD1E1")
    label(1250, 674, f"0.5x  /  {time:.2f} s", 23, MINT, True, "rm")
    return canvas


def frames(records, indices):
    model = mj.MjModel.from_xml_string(make_xml(layout_for(SEED, 1)))
    data = mj.MjData(model)
    camera = mj.MjvCamera()
    mj.mjv_defaultFreeCamera(model, camera)
    nominal, corrected = [r[1] for r in records]
    place = records[1][2]
    with mj.Renderer(model, width=620, height=444) as renderer:
        for index in indices:
            frame = min(index, len(nominal["qpos"]) - 1)
            pose(model, data, nominal, frame)
            wrist = data.body("wrist").xpos
            blend = np.clip((index - 128) / 54, 0, 1)
            blend = blend**2 * (3 - 2 * blend)
            camera.lookat[:] = wrist + np.array([-.007 * (1 - blend), 0, .004])
            camera.distance = .285 - .05 * blend
            camera.azimuth = 58 + 21 * blend
            camera.elevation = -17 - 2 * blend
            left = shot(renderer, data, camera)
            pose(model, data, corrected, index)
            right = shot(renderer, data, camera)
            yield compose((left, right), corrected["time"][index], place.measured_mm, place.command_mm,
                          index >= len(nominal["qpos"]) - 1, bool(corrected["seat_count"][index]))


def render(folder, out):
    records = episodes(folder)
    stop = len(records[0][1]["time"]) - 1
    end = np.flatnonzero(records[1][1]["stage"] == "drive")[0] - 1
    out.mkdir(exist_ok=True, parents=True)
    writer = imageio_ffmpeg.write_frames(
        out / "feedback.mp4", SIZE, fps=25, codec="libx264", pix_fmt_out="yuv420p",
        quality=None, output_params=["-crf", "17", "-movflags", "+faststart"],
    )
    writer.send(None)
    try:
        indices = range(48, end + 1)
        for i, frame in zip(indices, frames(records, indices)):
            rgb = frame.tobytes()
            writer.send(rgb)
            if i == stop:
                for _ in range(28):
                    writer.send(rgb)
            if i == end:
                frame.save(out / "feedback.png", optimize=True)
                for _ in range(36):
                    writer.send(rgb)
    finally:
        writer.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="Drift calibration output directory")
    parser.add_argument("--out", type=Path, required=True, help="Video and poster directory")
    args = parser.parse_args()
    render(args.folder, args.out)
