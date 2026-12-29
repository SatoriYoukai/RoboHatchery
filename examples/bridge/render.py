"""Render the two actual trajectories. No simulation steps occur in this pass."""

from contextlib import closing, nullcontext
from pathlib import Path

import imageio_ffmpeg
import mujoco as mj
from PIL import Image, ImageDraw, ImageFont


SIZE = (1152, 648)
BACKGROUND = "#0a1c23"
TEXT = "#edf8f6"
MUTED = "#adbec4"
LEFT, RIGHT = "#ffbb7d", "#62ebc6"


def render(model, stock, adapted, results, video: Path | None, poster: Path | None):
    data = mj.MjData(model)
    camera, options = mj.MjvCamera(), mj.MjvOption()
    camera.distance, camera.azimuth, camera.elevation = 2.1, 122, -12
    options.geomgroup[3] = 0
    fonts = {n: ImageFont.load_default(size=n) for n in (17, 19, 25, 30)}
    writer = nullcontext()
    if video:
        video.parent.mkdir(parents=True, exist_ok=True)
        writer = closing(imageio_ffmpeg.write_frames(
            str(video), SIZE, fps=25, codec="libx264", pix_fmt_out="yuv420p",
            output_params=["-threads", "2", "-movflags", "+faststart"],
            quality=8, macro_block_size=1,
        ))
    if poster:
        poster.parent.mkdir(parents=True, exist_ok=True)
    with mj.Renderer(model, height=448, width=568) as renderer, writer as sink:
        if sink:
            next(sink)
        for tick in (range(0, 301, 2) if video else [238]):
            frame = Image.new("RGB", SIZE, BACKGROUND)
            draw = ImageDraw.Draw(frame)
            draw.text((24, 12), "G1   /   43 actuators   +   29 policy outputs", TEXT, fonts[25])
            draw.text((1128, 15), f"0.50 m/s    |    {tick / 50:.2f} s", MUTED, fonts[19], anchor="ra")
            for x, name, label, path, color in (
                (6, "stock", "Stock gains", stock, LEFT),
                (578, "adapted", "Adapted gains", adapted, RIGHT),
            ):
                end = len(path) - 1
                idx = min(tick, end)
                data.qpos[:] = path[idx]
                mj.mj_forward(model, data)
                camera.lookat[:] = (*data.qpos[:2], 0.64)
                renderer.update_scene(data, camera=camera, scene_option=options)
                frame.paste(Image.fromarray(renderer.render()), (x, 100))
                draw.rectangle((x, 52, x + 568, 54), color)
                draw.text((x + 18, 63), label, color, fonts[25])
                if tick >= end:
                    state = "PASS" if results[name]["passed"] else "FAIL"
                    if end < 300:
                        state += f"  /  stopped at {end / 50:.2f} s"
                    draw.text((x + 550, 67), state, color, fonts[19], anchor="ra")
                for i, (title, value) in enumerate((
                    ("Forward", data.qpos[0]), ("Side drift", data.qpos[1]),
                    ("Pelvis height", data.qpos[2]),
                )):
                    pos = x + 18 + 180 * i
                    draw.text((pos, 563), title, MUTED, fonts[17])
                    draw.text((pos, 587), f"{value:.2f} m", TEXT, fonts[30])
                draw.rectangle((x, 638, x + round(568 * idx / 300), 642), color)
            if poster and tick == 238:
                frame.save(poster, quality=95)
            if sink:
                sink.send(frame.tobytes())
        if sink:
            for _ in range(24):  # One second including the final simulation frame.
                sink.send(frame.tobytes())
