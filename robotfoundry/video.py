"""Record a simulation callback as a captioned MP4 and optional README GIF."""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import mujoco
from PIL import Image, ImageDraw, ImageFont


_WIDTH, _HEIGHT = 1440, 960
_HEADER, _FOOTER = 80, 152
_INK = "#102338"
_MINT = "#56E6BC"
_SNOW = "#F8FBFE"


@lru_cache(maxsize=16)
def _font(size, mono=False):
    names = (
        ("consolab.ttf", "DejaVuSansMono-Bold.ttf", "Menlo.ttc")
        if mono else ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf")
    )
    for name in names:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=1)
def _frame():
    """Draw the fixed graphics once, including the little robot in its shell."""
    frame = Image.new("RGB", (_WIDTH, _HEIGHT), _SNOW)
    d = ImageDraw.Draw(frame)
    logo = Image.new("RGB", (192, 192), _SNOW)
    mark = ImageDraw.Draw(logo)
    mark.line((96, 15, 96, 58), _INK, 13)
    mark.ellipse((79, 2, 113, 36), _INK)
    mark.rounded_rectangle((14, 43, 178, 125), 38, _INK)
    for x in (55, 115):
        mark.rounded_rectangle((x, 68, x + 22, 100), 11, _MINT)
    mark.chord((16, 42, 176, 190), 0, 180, "#0B9786")
    mark.line([(12, 109), (48, 134), (96, 108), (144, 134), (180, 109)], _SNOW, 14)
    frame.paste(logo.resize((48, 48), Image.Resampling.LANCZOS), (40, 16))
    d.text((104, 38), "RoboHatchery", _INK, _font(38), anchor="lm")
    d.line((414, 23, 414, 57), "#BED1DF", 2)
    d.text((448, 42), "MuJoCo simulation", "#4B677F", _font(26), anchor="lm")
    d.line((1170, 23, 1170, 57), "#BED1DF", 2)
    d.rectangle((0, _HEIGHT - _FOOTER, _WIDTH, _HEIGHT), _INK)
    for x, label in ((765, "SEATED"), (948, "POWER"), (1133, "TRAVEL")):
        d.text((x, 856), label, "#B6CBDA", _font(25, True), anchor="lm")
        d.line((x - 42, 846, x - 42, 925), "#355168", 2)
    return frame


def _caption(info):
    stage = info["stage"]
    if stage in ("drive", "settle"):
        target = f"{100 * info['target']:+.1f} cm"
        return "DRIVE  /  SCRIPTED", f"Target  {target}", _MINT
    part = info["part"]
    color = "#FFB955" if part == "battery" else "#66E1FA"
    if stage in ("retreat", "home"):
        return "ASSEMBLY", "Clear the gripper", color
    picking = stage in ("approach", "descend", "grasp", "lift")
    text = f"Pick up the {part}" if picking else f"Install the {part}"
    title = "ASSEMBLY"
    if info["policy"] in ("A", "AB", "A+B"):
        title = "SKILL A  /  PICK" if picking else "SKILL B  /  PLACE"
    return title, text, color


def _compose(pixels, info):
    frame = _frame().copy()
    frame.paste(Image.fromarray(pixels), (0, _HEADER))
    d = ImageDraw.Draw(frame)
    policy = info["policy"]
    x = 1136 - d.textlength(policy, _font(28)) - 16
    d.text((x, 41), "Policy", "#4B677F", _font(26), anchor="rm")
    d.text((1136, 41), policy, _INK, _font(28), anchor="rm")
    d.text((1392, 42), f"{info['time']:05.2f} s", _INK, _font(30, True), anchor="rm")
    title, subtitle, accent = _caption(info)
    d.rectangle((44, 845, 51, 926), accent)
    d.text((78, 856), title, accent, _font(25, True), anchor="lm")
    d.text((76, 905), subtitle, _SNOW, _font(48), anchor="lm")
    count = f"{info['seated']}/{info['required']}"
    d.text((765, 908), count, _SNOW, _font(40, True), anchor="lm")
    powered = info["powered"]
    d.text((948, 908), "ON" if powered else "OFF",
           _MINT if powered else _SNOW, _font(40, True), anchor="lm")
    travel = round(100 * info["distance"], 1)
    label = f"{travel:+.1f} cm" if travel else "0.0 cm"
    d.text((1133, 908), label, _SNOW, _font(40, True), anchor="lm")
    return frame


def _preview(video, output):
    """Quantize a whole clip to one palette, retry smaller for busy scenes."""
    output.parent.mkdir(parents=True, exist_ok=True)
    for width, fps in ((864, 12.5), (720, 10), (600, 8), (480, 6), (360, 4)):
        graph = (
            f"fps={fps},scale={width}:-2:flags=lanczos,split[a][b];"
            "[a]palettegen=max_colors=192[p];"
            "[b][p]paletteuse=dither=none:diff_mode=rectangle"
        )
        subprocess.run([
            imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-loglevel", "error",
            "-y", "-i", str(video), "-filter_complex", graph, "-loop", "0", str(output),
        ], check=True)
        if output.stat().st_size < 4_000_000:
            return
    raise ValueError("Preview exceeds 4 MB. Try a shorter recording.")


class Recorder:
    """Record one episode at 25 Hz. Always call close() when finished."""

    def __init__(self, path, *, preview=None):
        self.path = Path(path)
        self.preview = None if preview is None else Path(preview)
        self._renderer = self._writer = None
        self._camera = mujoco.MjvCamera()

    def _start(self, model):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._renderer = mujoco.Renderer(
            model, height=_HEIGHT - _HEADER - _FOOTER, width=_WIDTH
        )
        mujoco.mjv_defaultFreeCamera(model, self._camera)
        self._writer = imageio_ffmpeg.write_frames(
            self.path, (_WIDTH, _HEIGHT), fps=25, codec="libx264",
            quality=None, output_params=["-crf", "15", "-movflags", "+faststart"],
        )
        self._writer.send(None)

    def __call__(self, model, data, info):
        if self._renderer is None:
            self._start(model)
        camera = self._camera
        if info["stage"] in ("drive", "settle"):
            # Keep the finish line visible. Follow the rover if it goes astray.
            x, y, _ = model.body("rover").pos
            goal, travel = info["target"], info["distance"]
            offset = min(max(goal / 2, travel - .19), travel + .19)
            camera.lookat[:] = (x + offset, y, .09)
            camera.distance, camera.elevation = .56, -26
            camera.azimuth = 102 if goal < 0 else 78
        elif info["part"] == "battery":
            x, y, _ = model.body("battery").pos
            camera.lookat[:] = (.78 * x, .5 * y, .145)
            camera.distance, camera.azimuth, camera.elevation = .62, 155, -25
        else:
            camera.lookat[:] = (0, -.15, .14)
            camera.distance, camera.azimuth, camera.elevation = .73, 160, -25
        self._renderer.update_scene(data, camera=camera)
        frame = _compose(self._renderer.render(), info)
        self._writer.send(frame.tobytes())

    def close(self):
        if self._renderer is None:
            return
        try:
            if self._writer is not None:
                self._writer.close()
        finally:
            self._renderer.close()
            self._renderer = self._writer = None
        if self.preview is not None:
            _preview(self.path, self.preview)
