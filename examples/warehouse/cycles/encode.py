"""Assemble the verified cut and overlay Chinese subtitles and simulation times."""

import ast
import bisect
import json
import math
import subprocess
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

ROOT = Path.cwd()
PACK = ROOT / "package"
D = ROOT / "delivery"
D.mkdir(exist_ok=True)
W, H = 1920, 1080
FPS = 24
N = 480
OUTRO = 144
ZH = D / "warehouse-cycles-zh.mp4"
VTT = D / "warehouse-en.vtt"
cuts = ast.literal_eval(
    next(
        n.value
        for n in ast.parse((ROOT / "render.py").read_text(encoding="utf-8")).body
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "cuts"
    )
)
local, fresh = [
    json.loads((PACK / (k + ".json")).read_text(encoding="utf-8"))
    for k in ("local", "fresh")
]
assert local["passed"] and fresh["passed"] and len(cuts) == 9
assert fresh["message"] == [1] and fresh["sample_s"] == 4.20
delta = local["total_s"] - fresh["total_s"]
assert abs(delta - 7.41) < 1e-7
le = f"{local['total_s']:.2f}"
fe = f"{fresh['total_s']:.2f}"
gap = f"{delta:.2f}"
records = json.loads((PACK / "results.json").read_text(encoding="utf-8"))
fixed = next(x for x in records["trials"] if x["mode"] == "fixed" and x["blocked"] == 1)
assert fixed["passed"] and fixed["total_s"] == 28.42
captions = [
    "无人机探路，能省多少时间？",
    "小车直接出发，先走北侧通道",
    "车载测距发现托盘挡路",
    "小车掉头，绕回起点再走南侧",
    "无人机向两侧测距，发现北侧受阻",
    "等了 4.20 秒，小车收到报告后走南侧",
    "小车沿南侧通道运送零件",
    "到达交付点后，小车带着货箱掉头",
    "小车沿原路返回起点",
]


@lru_cache(48)
def font(size, weight):
    fonts = {
        "medium": "msyh.ttc",
        "bold": "msyhbd.ttc",
        "num": "bahnschrift.ttf",
        "mono": "consolab.ttf",
    }
    fallback = {
        "medium": "NotoSansCJK-Regular.ttc",
        "bold": "NotoSansCJK-Bold.ttc",
        "num": "DejaVuSans.ttf",
        "mono": "DejaVuSansMono-Bold.ttf",
    }
    for f in (fonts[weight], fallback[weight]):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            pass
    raise RuntimeError("Install Microsoft YaHei or Noto Sans CJK, and DejaVu Sans.")


@lru_cache(4)
def grad(footer, header, density):
    alpha = Image.new("L", (1, H))
    alpha.putdata(
        [
            int(density * max(0, 1 - y / header, 1 - (H - 1 - y) / footer) ** 1.44)
            for y in range(H)
        ]
    )
    return alpha.resize((W, H))


def label(d, x, y, content, size, fill="#FAFCFF", weight="bold", anchor="ls"):
    d.text(
        (x, y),
        content,
        font=font(size, weight),
        anchor=anchor,
        fill=fill,
        stroke_width=1 if size < 40 else 0,
        stroke_fill=(30, 47, 52),
    )


MINT = "#77F9D7"
AMBER = "#FFBF5F"
BG = (6, 17, 27)


def overlay(image, index):
    im = image.convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    for i, (first, end, mode, t0, t1) in enumerate(cuts):
        if first <= index < end:
            break
    t = t0 + (t1 - t0) * (index - first) / (end - first - 1)
    accent = MINT if mode == "fresh" else AMBER
    im.paste(BG, (0, 0, W, H), grad(352 if i else 385, 224, 237))
    d = ImageDraw.Draw(im)
    if i == 0:
        label(d, 83, 91, "RoboHatchery", 38, MINT, "mono")
        label(d, 366, 91, "/    MuJoCo 仓储仿真", 30)
        label(
            d,
            1840,
            91,
            "光追渲染    /    变速回放    /    旋翼仅作示意",
            29,
            anchor="rs",
        )
        label(d, 80, 981, captions[i], 72)
        d.rectangle((83, 856, 145, 861), fill=MINT)
        label(d, 168, 870, "北侧通道受阻   /   载货往返对照", 31, MINT)
    else:
        label(d, 82, 87, "MuJoCo", 32, accent, "mono")
        label(d, 216, 87, "仿真   /   变速回放", 28)
        label(d, 1630, 87, "仿真时间", 28, anchor="rs")
        label(d, 1837, 87, f"{t:05.2f} s", 38, accent, "mono", "rs")
        d.rectangle((83, 894, 142, 899), fill=accent)
        label(
            d,
            163,
            908,
            "01    仅用车载测距" if i <= 3 else "02    采用无人机报告",
            30,
            accent,
        )
        label(d, 80, 995, captions[i], 51)
    return im


def summary(image):
    im = image.convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    alpha = Image.new("L", (1, H))
    alpha.putdata([int(242 - 68 * min(1.0, y / 730) ** 1.6) for y in range(H)])
    im.paste(BG, (0, 0, W, H), alpha.resize((W, H)))
    d = ImageDraw.Draw(im)
    d.rectangle((115, 139, 190, 145), fill=MINT)
    label(
        d,
        216,
        158,
        "RoboHatchery    /    MuJoCo 仿真结果    /    北侧通道受阻",
        36,
        MINT,
    )
    label(d, 109, 343, "采用无人机报告，比仅用车载测距节省", 62)
    label(d, 1209, 346, gap, 118, MINT, "num")
    label(d, 1435, 343, "秒", 68)
    for i, (name, n, c) in enumerate(
        [
            ("仅用车载测距", le, AMBER),
            ("采用无人机报告", fe, MINT),
            ("固定高位测距", f"{fixed['total_s']:.2f}", "#ACCEFF"),
        ]
    ):
        y = 510 + 121 * i
        label(d, 116, y, name, 43)
        offset = 503
        d.rectangle(
            (offset, y - 34, offset + round(965 * float(n) / float(le)), y - 8), fill=c
        )
        label(d, 1799, y, n + " s", 60, c, "num", "rs")
    label(
        d,
        116,
        873,
        "无人机组的用时含等待报告的 4.20 秒。固定测距点高 1.5 米，可立即报告。",
        38,
        "#F1F5F9",
        "medium",
    )
    label(
        d,
        116,
        943,
        "高位探测均用两条理想测距射线。按仿真位姿渲染，旋翼转动仅作示意。",
        34,
        "#C8DBE8",
        "medium",
    )
    return im


def framefile(i):
    return ROOT / "final" / f"{i:04d}.png"


def enc(path):
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-s",
        "1920x1080",
        "-pix_fmt",
        "rgb24",
        "-r",
        "24",
        "-i",
        "-",
        "-an",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "6",
        "-preset",
        "medium",
        "-crf",
        "20",
        "-g",
        "48",
        "-color_primaries",
        "bt709",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-movflags",
        "+faststart",
        "-map_metadata",
        "-1",
        str(path),
    ]
    return subprocess.Popen(command, stdin=subprocess.PIPE)


cases = {
    k: json.loads((PACK / (k + ".json")).read_text(encoding="utf-8"))
    for k in ("normal", "slip", "delay20", "delay")
}
clock = {k: [f["t"] for f in c["frames"]] for k, c in cases.items()}
assert cases["delay"]["metrics"]["first_contact_s"] == 6.192
assert cases["delay20"]["metrics"]["inspection_qualified"]
assert all(cases[k]["frames"][-1]["t"] == 1.742 for k in ("normal", "slip"))


def read_at(k, t, key):
    j = min(len(clock[k]) - 1, max(1, bisect.bisect_right(clock[k], t)))
    a, b = cases[k]["frames"][j - 1 : j + 1]
    u = (t - a["t"]) / (b["t"] - a["t"])
    return [x * (1 - u) + y * u for x, y in zip(a[key], b[key])]


def at(k, t):
    return math.dist(read_at(k, t, "cart")[:2], read_at(k, t, "bin")[:2]) * 1000


def section(is_air, j):
    if is_air:
        return 2.25 + 1.37 * j / 59 if j < 60 else 5.85 + 0.342 * (j - 60) / 71
    return 0.92 + 0.822 * j / 131


def draw_rpm(draw, x, case, t):
    colors = ["#72EFD3", "#8EBDFB", "#FFC167", "#FB927F"]
    # Fixed axes on both panels, full simulation history from 0 s to 6.192 s.
    label(draw, x + 46, 1000, "四电机转速", 31)
    label(draw, x + 46, 1043, "RPM", 29, "#AFC0CD", "mono")
    left = x + 330
    top = 963
    bottom = 1055
    right = x + 909
    for yy, val in [(top, "18k"), (bottom, "13k")]:
        draw.line((left, yy, right, yy), fill="#465865", width=2)
        label(draw, left - 13, yy + 9, val, 27, "#AFC0CD", "mono", "rs")
    now = left + round((right - left) * t / 6.192)
    for i in range(4):
        pts = [
            (
                left + round((right - left) * state["t"] / 6.192),
                bottom - round((bottom - top) * (state["rpm"][i] - 13000) / 5000),
            )
            for state in cases[case]["frames"][
                : bisect.bisect_right(clock[case], t) : 5
            ]
        ]
        y = bottom - round((bottom - top) * (read_at(case, t, "rpm")[i] - 13000) / 5000)
        pts.append((now, y))
        draw.line(pts, width=3, fill=colors[i])
        draw.ellipse((now - 5, y - 5, now + 5, y + 5), fill=colors[i])


def panel_img(k, j):
    with Image.open(ROOT / k / f"{j:04d}.png") as im:
        assert im.size == (960, 816)
        return im.convert("RGB")


def split(is_air, j, source=panel_img):
    hold = j >= 132
    j = min(j, 131)
    t = section(is_air, j)
    out = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(out)
    left, right = ("delay20", "delay") if is_air else ("normal", "slip")
    tag = "04   飞行复测" if is_air else "03   载货复测"
    title = "四电机模型，改变反馈延迟" if is_air else "只改箱底摩擦，货箱还能稳住吗？"
    label(d, 48, 80, tag, 39, MINT)
    label(d, 960, 81, title, 49, anchor="ms")
    label(
        d,
        1874,
        80,
        ("定格  " if hold else "慢放  ") + f"{t:.3f} s",
        36,
        "#F6F7F8",
        anchor="rs",
    )
    for k, x, color in [(left, 0, MINT), (right, 960, AMBER)]:
        p = source(k, j)
        p.paste(BG, (0, 0, 960, 816), grad(192, 185, 218).resize((960, 816)))
        out.paste(p, (x, 122))
        if is_air:
            dt = cases[k]["metrics"]["case"]["delay_ms"]
            item = f"反馈延迟  {dt} ms"
            if hold:
                item += "    /    " + ("巡检通过" if k == left else "接触货架承板")
            detail = "电机时间常数 72 ms    /    货架剖视"
            draw_rpm(d, x, k, t)
        else:
            item = "箱底摩擦系数   " + ("1.0" if k == left else "0.005")
            if hold:
                item += "    /    " + ("货箱保持在车上" if k == left else "货箱滑落")
            detail = "货箱 250 g    /    轮地摩擦系数 1.0"
            shift = at(k, t)
            label(d, x + 47, 1023, "箱心相对车心的水平偏移", 34)
            label(d, x + 909, 1027, f"{shift:.2f} mm", 51, color, "mono", "rs")
            d.rectangle((x + 47, 1052, x + 909, 1058), fill="#475C67")
            d.rectangle(
                (x + 47, 1052, x + 47 + int(shift / 250 * 862), 1058), fill=color
            )
        label(d, x + 45, 197, item, 43, color)
        label(d, x + 45, 898, detail, 31, "#F0F3F4", "medium")
    d.rectangle((957, 122, 962, H - 1), fill=BG)
    return out


def endtitle():
    im = Image.open(ROOT / "cover" / "0013.png").convert("RGB")
    assert im.size == (W, H)
    im.paste(BG, (0, 0, W, H), Image.new("L", (W, H), 177))
    d = ImageDraw.Draw(im)
    label(d, 960, 496, "RoboHatchery", 122, weight="mono", anchor="ms")
    d.rectangle((890, 556, 1030, 563), fill=MINT)
    label(d, 960, 682, "同一任务，换条件复测", 57, MINT, anchor="ms")
    return im


def subtitle():
    lines = ["WEBVTT\n"]
    times = [
        0,
        2.5,
        4.5,
        6.5,
        8.5,
        10.5,
        12.5,
        15,
        17.5,
        20,
        23,
        26,
        29,
        31.5,
        33.5,
        36,
        39,
        41,
        44,
    ]
    messages = [
        "Can a drone save time?\nMuJoCo simulation. Rotor motion is illustrative.",
        "The cart tries the north aisle first.",
        "Its range sensor detects a pallet.",
        "The cart turns back to take the south aisle.",
        "The drone checks both aisles using two ideal range rays.",
        "After a 4.20 s wait, the cart takes the south aisle.",
        "The cart carries parts past the rack.",
        "At the dock, the cart turns with the bin still aboard.",
        "It returns along the same aisle.",
        "North blocked. The report cut this trip from 40.03 s to 32.62 s.",
        "An ideal, zero-delay probe at 1.5 m did better at 28.42 s.",
        "New runs. Only the bin-deck friction coefficient changes.",
        "The bin on the right slips as the cart accelerates.",
        "At 1.742 s its horizontal offset reaches 228 mm.",
        "New four-motor model. Feedback delay is 20 vs 40 ms.",
        "Cutaway. The drone on the right pitches toward the deck.",
        "Rack contact at 6.192 s with 40 ms delay.",
        "RoboHatchery. Same task, different conditions.",
    ]
    for a, b, msg in zip(times, times[1:], messages):
        lines.append(
            f"00:00:{a:06.3f} --> 00:00:{b:06.3f} line:12% position:50% align:center\n{msg}\n"
        )
    VTT.write_text("\n".join(lines), encoding="utf-8")


def make():
    subtitle()
    titled = enc(ZH)

    def write(im):
        titled.stdin.write(im.tobytes())

    try:
        for i in range(N):
            with Image.open(framefile(i)) as f:
                im = f.convert("RGB")
            assert im.size == (W, H)
            last = overlay(im, i)
            write(last)
            if i % 120 == 0:
                print(f"{i}/1056", flush=True)
        ending = summary(im)
        for j in range(OUTRO):
            write(Image.blend(last, ending, (j + 1) / 8) if j < 8 else ending)
        for air in [False, True]:
            print("stress", air, flush=True)
            for j in range(132):
                write(split(air, j))
            last = split(air, 132)
            for _ in range(48):
                write(last)
        card = endtitle()
        for j in range(72):
            write(Image.blend(last, card, (j + 1) / 8) if j < 8 else card)
    finally:
        titled.stdin.close()
        if titled.wait():
            raise RuntimeError("FFmpeg failed")


if __name__ == "__main__":
    make()
