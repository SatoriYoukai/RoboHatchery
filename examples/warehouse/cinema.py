"""Shot list and bilingual titles for the blocked-north warehouse replay.

The cut changes playback speed, never the body poses. All times in the
lower third are elapsed simulation time from the respective trial's start.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache

import mujoco as mj
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class Caption:
    shot: str
    mode: str
    t: float
    en: str
    zh: str
    fresh_s: float
    local_s: float


def _mix(a, b, u):
    return a + (b - a) * u


def _camera(view, cart, drone, u):
    """Free cameras look down at the subject from a moving boom."""
    if view in ("onboard", "survey"):
        return view
    cam = mj.MjvCamera()
    mj.mjv_defaultCamera(cam)
    # Ease the camera, leaving the simulation clock linear within each cut.
    s = u * u * (3 - 2 * u)

    def move(a, b):
        return _mix(a, b, s)

    x, y, _ = cart
    dx, dy, dz = drone
    if view == "macro":
        target = (dx + .006, dy, dz - .012)
        lens = move(.172, .221), move(136, 83), move(-35, -19)
    elif view == "north":
        target = (x, y + .028, .055)
        lens = move(.64, .83), move(44, 74), move(-21, -44)
    elif view == "retreat":
        target = (x + move(.22, .11), y - .055, .07)
        lens = move(1.28, 1.54), move(112, 87), move(-77, -84)
    elif view == "flight":
        target = (dx + .026, dy, dz - .030)
        lens = move(.25, .52), move(62, 104), move(-24, -57)
    elif view == "south":
        target = (x + .025, y - .025, .055)
        lens = move(1.02, .65), move(73, 118), move(-39, -16)
    elif view == "profile":
        target = (x + .035, y, .067)
        lens = move(.59, .48), move(115, 72), move(-14, -6)
    elif view == "dock":
        target = (x, y, .055)
        lens = move(1.19, .86), move(128, 101), move(-50, -31)
    elif view == "wide":
        # Matched views make the extra loop easy to locate in the second cut.
        target = (0, -.10, .12)
        lens = move(3.55, 3.34), move(98, 89), move(-71, -65)
    elif view == "home":
        target = (-1.27, 0, .31)
        lens = move(1.84, 2.20), move(100, 77), move(-21, -28)
    else:
        raise ValueError(view)
    cam.lookat[:] = target
    cam.distance, cam.azimuth, cam.elevation = lens
    return cam


PREVIEW_S = (1.6, 4.5, 7.2, 9.0, 11.3, 13.7, 16.6, 18.5, 20.9, 23.7, 26.5, 30.1)


def story(fresh: dict, local: dict, fps: int = 24):
    """Yield (trial name, simulation seconds, camera, caption) for 32 s."""
    ft, lt = ({e["event"]: e["t"] for e in run["events"]} for run in (fresh, local))
    turn, sample, dock = lt["detour"], ft["sample"], ft["dock"]
    clocks = {m: [row["t"] for row in run["frames"]]
              for m, run in (("fresh", fresh), ("local", local))}
    # Cut-out in film seconds, camera, trial, sim in/out, English and Chinese.
    cuts = [
        (3.25, "macro", "fresh", .15, 2.25,
         "Can a drone save time?", "无人机探路，能省多少时间？"),
        (5.75, "north", "local", 0, turn - 1.45,
         "The cart tries the north aisle first.", "小车先走北侧通道"),
        (7.75, "onboard", "local", turn - 1.45, turn + .10,
         "A pallet blocks the way.", "前方的托盘挡住了去路"),
        (10.25, "retreat", "local", turn + .10, turn + 4.1,
         "The cart has to turn back.", "小车只好掉头折返"),
        (12.25, "wide", "local", turn + 4.1, turn + 11,
         "It passes the start on its way south.", "绕回起点，再走南侧通道"),
        (15.25, "flight", "fresh", .35, sample - .85,
         "This time, the cart waits for a report.", "这一次，小车先等无人机探路"),
        (17.25, "survey", "fresh", sample - .85, sample + .55,
         "Two ideal range beams check the aisles.", "无人机用两束理想测距射线检查两侧通道"),
        (19.5, "south", "fresh", sample + .55, sample + 4.25,
         f"After {sample:.1f} s, the cart heads south.", f"等待 {sample:.1f} 秒后，小车直接向南"),
        (22.25, "profile", "fresh", sample + 4.25, dock - 3.0,
         "The bin rides unsecured.", "货箱没有固定在车上"),
        (24.75, "dock", "fresh", dock - 3.0, dock + 2.75,
         "At the dock, the cart turns with its load.", "经过到货点，小车带着货箱掉头"),
        (27.75, "wide", "fresh", dock + 2.75, ft["stop"],
         "It returns along the same aisle.", "小车沿南侧通道原路返回"),
        (32., "home", "fresh", ft["stop"], ft["stop"], "", ""),
    ]
    first = 0
    for end, shot, mode, t0, t1, en, zh in cuts:
        frames = (fresh if mode == "fresh" else local)["frames"]
        times = clocks[mode]
        last = round(end * fps)
        for index in range(first, last):
            u = (index - first) / max(1, last - first - 1)
            t = _mix(t0, t1, u)
            j = min(len(times) - 1, max(1, bisect_right(times, t)))
            a, b = frames[j - 1], frames[j]
            f = max(0., min(1., (t - a["t"]) / (b["t"] - a["t"])))

            def position(name):
                return [_mix(a[name][k], b[name][k], f) for k in range(3)]

            cam = _camera(shot, position("cart"), position("cf2"), u)
            yield mode, t, cam, Caption(shot, mode, t, en, zh, ft["stop"], lt["stop"])
        first = last


@lru_cache(maxsize=24)
def _font(size, style):
    families = {
        "title": ("segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf"),
        "body": ("seguisb.ttf", "Arial.ttf", "DejaVuSans.ttf"),
        "mono": ("consolab.ttf", "Menlo.ttc", "DejaVuSansMono-Bold.ttf"),
        "zh": ("msyhbd.ttc", "PingFang.ttc", "NotoSansCJK-Bold.ttc"),
    }
    for font in families[style]:
        try:
            return ImageFont.truetype(font, size)
        except OSError:
            pass
    if style == "zh":
        raise OSError("Chinese captions require Microsoft YaHei, PingFang or Noto Sans CJK")
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=2)
def _shade(height):
    alpha = Image.new("L", (1, height))
    alpha.putdata([round(239 * min(1., i / (height * .89)) ** .94) for i in range(height)])
    return alpha.resize((1920, height))


def overlay(image: Image.Image, caption_context: Caption, zh=False) -> Image.Image:
    """Draw a 1080p title-safe lower third. Pass zh=True for Chinese titles."""
    c = caption_context
    out = image.convert("RGB")
    if out.size != (1920, 1080):
        out = out.resize((1920, 1080), Image.Resampling.LANCZOS)
    height = 564 if c.shot == "home" else 415
    out.paste((4, 18, 28), (0, 1080 - height, 1920, 1080), _shade(height))
    draw = ImageDraw.Draw(out)
    white = "#FAFCFD"
    mint = "#71F6D2"
    amber = "#FFCF69"
    accent = amber if c.mode == "local" else mint

    def label(x, baseline, content, size, style="body", fill=white, anchor="ls"):
        if zh and not content.isascii():
            style = "zh"
        draw.text((x, baseline), content, font=_font(size, style), fill=fill, anchor=anchor)

    def kicker(text, y=916):
        draw.rectangle((96, y - 18, 153, y - 12), fill=accent)
        label(173, y, text, 30, "mono", accent)

    if c.shot == "macro":
        kicker("RoboHatchery    /    MuJoCo 仓储仿真" if zh else "RoboHatchery    /    MuJoCo warehouse simulation", 890)
        label(92, 988, c.zh if zh else c.en, 82, "title")
    elif c.shot == "home":
        delta = c.local_s - c.fresh_s
        kicker("北侧通道受阻    /    理想测距" if zh else "NORTH AISLE BLOCKED    /    IDEAL RANGING", 797)
        if zh:
            headline = f"无人机探路{'节省' if delta >= 0 else '多用'} {abs(delta):.2f} 秒"
            detail = f"往返用时含等待   {c.fresh_s:.2f} 秒     /     不用报告   {c.local_s:.2f} 秒"
        else:
            headline = f"The report {'saved' if delta >= 0 else 'cost'} {abs(delta):.2f} s here."
            detail = f"Round trip with wait   {c.fresh_s:.2f} s      /      Without report   {c.local_s:.2f} s"
        label(93, 875, headline, 68, "title")
        label(96, 939, detail, 37)
        note = ("固定在 1.5 米高处的传感器也能判断两侧通道是否畅通" if zh else
                "A fixed sensor at 1.5 m also identified the blocked aisle.")
        label(96, 996, note, 36, fill="#CFE1EB")
    else:
        if c.mode == "local":
            kicker("01    不采用无人机报告" if zh else "01    DRONE REPORT IGNORED")
        else:
            kicker("02    加入无人机报告" if zh else "02    WITH DRONE REPORT")
        label(94, 992, c.zh if zh else c.en, 54)
        label(1824, 916, "仿真时间" if zh else "SIM TIME", 27, "mono", white, "rs")
        label(1824, 992, f"{c.t:04.1f} s", 52, "mono", white, "rs")
    return out
