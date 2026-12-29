"""Draw a synchronized top-down replay from the saved 5 Hz cart traces."""

import argparse
import json
from math import cos, sin
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw

from robotfoundry.video import _font
from .ground import HOME, DOCK, LANE

INK = "#11283C"
MUTED = "#516C80"
RED = "#DB5132"
TEAL = "#008571"
BLUE = "#2761BD"
WHITE = "#FFFFFF"
W, H = 1440, 900
FPS = 20


def frame(report, traces, block, elapsed):
    trial = {r["mode"]: r for r in report["trials"] if r["actual_block"] == block}
    flight = report["flight"]["duration_s"]
    image = Image.new("RGB", (W, H), "#F1F5F9")
    draw = ImageDraw.Draw(image)

    def text(x, y, message, size=22, color=INK, anchor="lm"):
        draw.text((x, y), message, fill=color, font=_font(size), anchor=anchor)

    draw.rectangle((0, 0, W, 133), INK)
    text(44, 46, "Does an overhead aisle check save time?", 45, WHITE)
    text(46, 99, "RoboHatchery    /    MuJoCo cart trajectories    /    north first    /    same start and load", 22, "#BBD2E3")
    title = {1: "North blocked", -1: "South blocked", 0: "Both open"}[block]
    text(1390, 47, title, 30, "#67E2C7", "rm")
    text(1390, 100, f"{elapsed:04.1f} s    /    4x playback", 21, WHITE, "rm")

    for col, (mode, name, color) in enumerate((
            ("ground", "Cart alone", BLUE),
            ("fresh", "Current report", TEAL),
            ("stale", "Outdated report", RED))):
        row = trial[mode]
        x0 = 38 + 460 * col
        cx = x0 + 222
        draw.rounded_rectangle((x0, 160, x0 + 444, 680), 22, WHITE)
        text(x0 + 22, 195, name, 30, color)
        subtitle = "Forward range only" if not col else f"{flight:.1f} s survey   +   forward range"
        text(x0 + 22, 234, subtitle, 21, MUTED)
        draw.rounded_rectangle((x0 + 14, 270, x0 + 430, 532), 14, "#EDF2F6")

        def point(x, y):
            return (round(cx + 114 * x), round(400 - 114 * y))

        for y in (LANE, -LANE):
            draw.line([point(-1.45, y), point(1.45, y)], "#CBD8E2", 3)
        draw.rounded_rectangle((*point(-1, .24), *point(1, -.24)), 5, "#364F64")
        text(cx, 400, "STORAGE RACK", 16, WHITE, "mm")
        if block:
            y = block * LANE
            draw.rounded_rectangle((*point(-.19, y + .24), *point(.19, y - .24)), 4, "#F9B99E", RED, 2)
            text(cx, point(0, y)[1], "X", 21, RED, "mm")
        for (x, y), label in [(HOME, "BASE"), (DOCK, "DOCK")]:
            px, py = point(x, y)
            draw.ellipse((px - 11, py - 11, px + 11, py + 11), WHITE, MUTED, 2)
            text(px, 289, label, 14, INK, "mm")

        clock = elapsed - (flight if col else 0)
        path = [s for s in traces[f"{block}_{mode}"] if s[0] <= max(clock, 0)]
        if len(path) > 1:
            draw.line([point(s[1], s[2]) for s in path], color, 7, joint="curve")
        _, x, y, yaw, bx, by = path[-1]
        px, py = point(x, y)
        draw.ellipse((px - 16, py - 16, px + 16, py + 16), color, INK, 2)
        nx, ny = point(x + .18 * cos(yaw), y + .18 * sin(yaw))
        draw.line((px, py, nx, ny), INK, 4)
        px, py = point(bx, by)
        draw.rectangle((px - 7, py - 7, px + 7, py + 7), "#FFC850", INK)
        status = "Driving to dock"
        if clock < 0:
            status = "Survey in progress"
        elif elapsed >= row["total_s"]:
            status = "Back at base" if row["passed"] else "Failed"
        elif row["dock_s"] is not None and clock >= row["dock_s"]:
            status = "Returning with bin"
        text(x0 + 22, 561, status, 21, MUTED)
        text(x0 + 22, 620, f"{row['total_s']:.2f} s", 43, color)
        text(x0 + 416, 625, f"{row['distance_m']:.2f} m", 24, MUTED, "rm")
        w = round(min(elapsed, row["total_s"]) * 400 / 45)
        draw.line((x0 + 22, 659, x0 + 422, 659), "#DCE7EE", 6)
        draw.line((x0 + 22, 659, x0 + 22 + w, 659), color, 6)

    delta = trial["ground"]["total_s"] - trial["fresh"]["total_s"]
    action = "saves" if delta > 0 else "costs"
    text(44, 736, f"A current report {action} {abs(delta):.2f} s on this layout.", 34)
    text(44, 794, f"Fixed sensor at 0.4 m    {trial['fixed']['total_s']:.2f} s      /      Wide detour on open floor    {trial['wide']['total_s']:.2f} s", 25, TEAL)
    text(44, 842, "Flight time included. Separate scenes, known poses, ideal range beams. The cart returns with the bin.", 22, MUTED)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=Path("runs/airground"))
    parser.add_argument("--out", type=Path, default=Path("runs/airground"))
    args = parser.parse_args()
    report, traces = [json.loads((args.run / f"{name}.json").read_text(encoding="utf-8"))
                      for name in ("report", "traces")]
    args.out.mkdir(exist_ok=True, parents=True)
    frame(report, traces, 1, 21.6).save(args.out / "airground.png")
    video = imageio_ffmpeg.write_frames(str(args.out / "airground.mp4"), (W, H),
                                        fps=FPS, codec="libx264", macro_block_size=2)
    video.send(None)
    try:
        for block in [1, -1, 0]:
            end = max(r["total_s"] for r in report["trials"] if r["actual_block"] == block)
            for tick in range(round(end * FPS / 4) + FPS):
                video.send(frame(report, traces, block, min(end, tick * 4 / FPS)).tobytes())
    finally:
        video.close()


if __name__ == "__main__":
    main()

