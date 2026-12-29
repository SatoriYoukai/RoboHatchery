"""Overlay measured quantities and encode the 24 fps Chinese film and English cues."""

import argparse
import gzip
import hashlib
import json
import math
import subprocess
import time
import wave
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1920, 1080, 24
MINT = "#79F7D6"
GOLD = "#FFCA69"
RED = "#FF9B72"
WHITE = "#F5FAFF"
BG = (6, 16, 28)
A = np.asarray


@lru_cache(64)
def font(size, weight="bold"):
    pairs = {
        "bold": ("msyhbd.ttc", "NotoSansCJK-Bold.ttc"),
        "cn": ("msyh.ttc", "NotoSansCJK-Regular.ttc"),
        "mono": ("consolab.ttf", "DejaVuSansMono-Bold.ttf"),
        "number": ("bahnschrift.ttf", "DejaVuSans.ttf"),
    }
    for file in pairs[weight]:
        try:
            return ImageFont.truetype(file, size)
        except OSError:
            pass
    raise RuntimeError(
        "Install Microsoft YaHei, Bahnschrift and Consolas or Noto Sans CJK and DejaVu Sans."
    )


def label(d, x, y, s, size, fill=WHITE, weight="bold", anchor="ls", stroke=1):
    d.text(
        (x, y),
        s,
        font=font(size, weight),
        fill=fill,
        anchor=anchor,
        stroke_width=stroke,
        stroke_fill=(7, 18, 28),
    )


@lru_cache(10)
def fade(bottom=334, top=190, depth=236):
    mask = Image.new("L", (1, H))
    mask.putdata(
        [
            round(depth * max(0, 1 - y / top, 1 - (H - y - 1) / bottom) ** 1.42)
            for y in range(H)
        ]
    )
    return mask.resize((W, H))


def normalize(v):
    return v / np.linalg.norm(v)


def projector(f):
    eye = A(f["eye"])
    forward = normalize(A(f["aim"]) - eye)
    right = normalize(np.cross(forward, (0, 0, 1)))
    up = np.cross(right, forward)
    a = f["roll"]
    right, up = (
        right * math.cos(a) + up * math.sin(a),
        up * math.cos(a) - right * math.sin(a),
    )

    def project(point):
        p = A(point) - eye
        scale = W * f["mm"] / 36 / (forward @ p)
        return W / 2 + scale * (right @ p), H / 2 - scale * (up @ p)

    return project


def beam_end(beam):
    start = A(beam["origin"])
    return start + normalize(A(beam["target"]) - start) * beam["range_m"]


def axis_z(q):
    w, x, y, z = q
    return normalize(
        A([2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)])
    )


def clearance(segment):
    # Lowest point of the cylinder collider in the tote's vertical direction.
    b = A(segment[9])
    p = A(segment[14])
    n = axis_z(b[3:])
    u = axis_z(p[3:])
    c = n @ u
    radial = n - u * c
    lowest = p[:3] - 0.0157 * math.copysign(1.0, c) * u
    if np.linalg.norm(radial) > 1e-9:
        lowest -= 0.019 * normalize(radial)
    dh = (lowest - b[:3]) @ n - 0.002
    return lowest, lowest - dh * n, dh * 1000


def acquire(timeline, pack, runs):
    frames = json.loads((timeline / "timeline.json").read_text(encoding="utf-8"))
    cuts = json.loads((timeline / "cuts.json").read_text(encoding="utf-8"))
    results = json.loads((runs / "results.json").read_text(encoding="utf-8"))
    landing = json.loads((runs / "landing_results.json").read_text(encoding="utf-8"))
    sources = json.loads((timeline / "sources.json").read_text())
    for case, sha in sources.items():
        if hashlib.sha256((runs / (case + ".json")).read_bytes()).hexdigest() != sha:
            raise ValueError("Log changed since baking: " + case)
    obs = {e["event"]: e for e in results["observations"]}
    t = results["trials"]
    assert (
        t["main"]["accepted"]
        and t["main"]["final_count"] == 6
        and t["main"]["end_s"] == 30.43
    )
    assert (
        t["fast"]["accepted"]
        and t["flat_stress"]["accepted"]
        and not t["stress"]["accepted"]
    )
    assert t["blind"]["first_contacts"]["cart"]["t"] == 6.96
    assert t["stress"]["first_contacts"]["bin"]["t"] == 19.994
    assert abs(t["main"]["event_s"]["stopped"] - obs["alert"]["t"] - 0.14) < 1e-5
    assert obs["first_scan"]["blocked"] == [] and obs["recheck"]["blocked"] == [1]
    assert round(obs["alert"]["range_m"] * 100, 1) == 39.8
    assert t["main"]["rescan"]["error_at_scan_m"] < 0.0001
    assert round(t["main"]["rescan"]["roll_deg"]["value"], 1) == 13.1
    assert round(t["main"]["rescan"]["pos_error_m"]["value"] * 100, 1) == 15.2
    assert round(t["main"]["rescan"]["wind_m_s"]["value"], 1) == 4.5
    assert round(t["main"]["zone"]["cart_tilt_deg"]["value"], 1) == 7.4
    assert round(t["stress"]["zone"]["max_speed_m_s"]["value"], 2) == 1.76
    assert landing["passed"] and landing["events"][1]["event"] == "touch"
    assert landing["events"][2] == {"t": 34.226, "event": "cut_command"}
    assert landing["events"][1]["t"] == 34.224 and landing["max_rpm"] < 0.001
    assert len(set(results["state_sha256_through_19_11_s"].values())) == 1
    assert {f["source_i"] for f in frames} == set(range(len(frames)))
    assert all(f["i"] == i for i, f in enumerate(frames))
    by_source = {f["source_i"]: f for f in frames}
    with gzip.open(pack / "animation.gz", "rt", encoding="utf-8") as stream:
        for i, line in enumerate(stream):
            f = by_source[i]
            if f["clip"] not in ("clearance", "wind_max", "check", "lateral"):
                continue
            s = json.loads(line)[1]
            poses = A(s["poses"])
            if f["clip"] == "clearance":
                p, floor, dh = clearance(poses)
                assert abs(f["gap_mm"] - dh) < 1e-5
                f["low"], f["floor"] = p, floor
            f["poses"] = poses
    assert (
        round(max(f["gap_mm"] for f in frames if f["clip"] == "clearance"), 2) == 3.57
    )
    readings = json.loads((runs / "main.json").read_text(encoding="utf-8"))["beams"]
    obs["front"] = {round(v["t"] * 100): v for v in readings}
    return frames, cuts, obs


# Caption pairs are a small kicker and one reading line. Only the labels are drawn.
COPY = {
    "bite": (
        "",
        "19 毫米的坎，能把货颠出去吗？",
        "Can a 19 mm bump dislodge the cargo?",
    ),
    "rattle": (
        "",
        "19 毫米的坎，能把货颠出去吗？",
        "Can a 19 mm bump dislodge the cargo?",
    ),
    "pair": ("", "一趟送货，三次意外", "One delivery, three surprises."),
    "establish": (
        "",
        "六件轴承，送到对面的工位",
        "Deliver six loose bearings to the far station.",
    ),
    "launch": (
        "",
        "小车在岔口等，无人机先探路",
        "The tug waits while the drone checks both lanes.",
    ),
    "scan": (
        "理想测距射线",
        "两边都测到地面，先走北道",
        "Both ideal rays reach the floor. Take the north lane first.",
    ),
    "entry": (
        "人为干扰   /   预设调车动作",
        "刚放行，料车就开进来了",
        "A scripted trolley move blocks the route after dispatch.",
    ),
    "firstperson": ("", "车头视角", "View from the front of the tug."),
    "brake": (
        "前向测距触发制动",
        "测到 39.8 厘米，刹车并请求复查",
        "At 39.8 cm the tug brakes and requests a recheck.",
    ),
    "blind": (
        "保留前向测距",
        "这次，两车在 6.96 秒时相撞",
        "Brake disabled in a separate run. The vehicles touch at 6.96 s.",
    ),
    "wind_on": (
        "",
        "复查途中，注入一阵侧风",
        "A simulated crosswind hits during repositioning.",
    ),
    "wind_max": (
        "",
        "机身滚转，最大 13.1°",
        "Peak roll is 13.1°. Tracking error peaks at 15.2 cm.",
    ),
    "wind_reset": (
        "阵风结束",
        "无人机回正，重新对准测点",
        "The gust ends. The drone levels out for the recheck.",
    ),
    "survey": (
        "理想测距射线",
        "北道测到料车，南道测到地面",
        "The north ray hits the trolley rim. The south ray reaches the floor.",
    ),
    "reverse": (
        "",
        "收到复查结果，小车倒回岔口",
        "The report arrives. The tug backs out.",
    ),
    "reroute": (
        "",
        "改走货架另一侧的预设路线",
        "The tug switches to the preset southern route.",
    ),
    "step": (
        "预设路面   /   高度 7 mm 和 19 mm",
        "前面有三道错开的护线板",
        "Three staggered cable protectors ahead. Heights are 7 and 19 mm.",
    ),
    "follow": (
        "目标速度   0.35 m/s",
        "左右轮先后上坎",
        "At a 0.35 m/s setpoint the wheels climb at different times.",
    ),
    "lateral": ("", "车身最大倾角 7.4°", "The body tilts by up to 7.4° from vertical."),
    "bearings": (
        "六件轴承，各自参与碰撞",
        "再快一点，货还留得住吗？",
        "Each bearing moves independently. What if the tug goes faster?",
    ),
    "clearance": (
        "过坎目标速度   1.50 m/s",
        "4 号轴承最多离底 3.57 毫米，六件仍送达",
        "At a 1.50 m/s setpoint, bearing 4 lifts 3.57 mm. All six arrive.",
    ),
    "accelerate": (
        "对照复跑   /   同一路面",
        "再把目标速度调到 1.80 m/s",
        "Repeat on the same track with a 1.80 m/s setpoint.",
    ),
    "spill": (
        "车速峰值   1.76 m/s",
        "过坎又遇上纠偏，货箱翻落",
        "The tug corrects its heading on the bumps. The tote tips off.",
    ),
    "fallout": (
        "同一速度设定走平地，六件都送达",
        "车身回正了，货箱却倒扣在地",
        "The tug recovers. On a flat track at the same setting, all six arrive.",
    ),
    "normal": (
        "回到原任务   /   目标速度 0.35 m/s",
        "慢速过坎，货还在车上",
        "Back to the original slower run. The tote stays on board.",
    ),
    "escort": (
        "",
        "无人机返航，小车驶向终点",
        "The drone heads home as the tug approaches the dock.",
    ),
    "dock": ("", "对准工位，停车", "The tug pulls in and stops."),
    "check": (
        "到站验收",
        "六件轴承，全部在箱内",
        "Inspection passes. All six bearings are inside the tote.",
    ),
    "descent": (
        "",
        "出发工位旁，无人机开始降落",
        "The drone descends beside the starting bay.",
    ),
    "touch": (
        "",
        "触地后切断动力，旋翼减速",
        "On contact, motor commands cut out and the rotors wind down.",
    ),
    "out": (
        "",
        "RoboHatchery",
        "MuJoCo simulation. Ray-traced replay with synthesized effects.",
    ),
}


def disk(d, p, r, col, outline=None, width=1):
    x, y = p
    d.ellipse((x - r, y - r, x + r, y + r), fill=col, outline=outline, width=width)


def mark(d, x, y, text, ink, sz=36, tag="mm"):
    w = font(sz).getlength(text) + 48
    h = sz + 27
    d.rounded_rectangle(
        (x - w / 2, y - h / 2, x + w / 2, y + h / 2), radius=12, fill=BG
    )
    label(d, x, y - 2, text, sz, ink, anchor=tag)


def dashed(d, begin, end, col, width=5, dash=16, space=13):
    a = A(begin)
    b = A(end)
    length = np.linalg.norm(b - a)
    if length < 1:
        return
    u = (b - a) / length
    for offset in np.arange(0, length, dash + space):
        pts = [tuple(a + offset * u), tuple(a + min(offset + dash, length) * u)]
        d.line(pts, fill=BG, width=width + 3)
        d.line(pts, fill=col, width=width)


def survey(d, obs, f):
    fn = projector(f)
    key = "first_scan" if f["clip"] == "scan" else "recheck"
    for beam in obs[key]["beams"][::-1]:
        p = A(fn(beam["origin"]))
        end = A(fn(beam_end(beam)))
        north = beam["side"] == 1
        status = RED if beam["hit"] != "floor" else MINT if north else "#85DEFF"
        if north:
            d.line((tuple(p), tuple(end)), fill=BG, width=9)
            d.line((tuple(p), tuple(end)), fill=status, width=6)
        else:
            dashed(d, p, end, status, 6, 19, 13)
        disk(d, end, 21, BG, status, 5)
        disk(d, end, 7, status)
        pos = end + A([252, -60 if north else -86])
        d.line(
            (tuple(end + [18, 0]), tuple(end + [50, 0]), tuple(pos + [-148, 0])),
            fill=status,
            width=5,
        )
        side = "北道" if north else "南道"
        mark(d, *pos, f"{side}   {beam['range_m']:.2f} m", status, 40)


def clearance_overlay(d, f):
    fn = projector(f)
    x, y = fn(f["parts"][4])
    tx, ty = fn(f["low"])
    bx, by = fn(f["floor"])
    gap = max(0.0, f["gap_mm"])
    # Project a leader on the selected cylinder, independent of its neighbours.
    label_y = max(168.0, y - 269.0)
    d.line((x, label_y, x, y - 82), fill=BG, width=10)
    d.line((x, label_y, x, y - 82), fill=GOLD, width=5)
    disk(d, (x, y - 82), 11, GOLD, BG, 3)
    mark(d, x, label_y, f"4 号    {gap:04.2f} mm", GOLD, 40)
    if gap > 0.45:
        d.line((tx, ty, bx, by), fill=GOLD, width=6)
        for x, y in ((tx, ty), (bx, by)):
            d.line((x - 25, y, x + 25, y), fill=GOLD, width=5)


def wind_overlay(d, f):
    fn = projector(f)
    x, y = fn(f["drone"])
    n = axis_z(f["poses"][0, 3:])
    direction = normalize(np.cross(n, [1, 0, 0]))
    right_end = A(fn(A(f["drone"]) - 0.076 * direction))
    left_end = A(fn(A(f["drone"]) + 0.076 * direction))
    dashed(d, (x - 595, y), (x - 444, y), "#F6F9FF", 4, 19, 10)
    dashed(d, (x + 444, y), (x + 595, y), "#F6F9FF", 4, 19, 10)
    for end in (left_end, right_end):
        p = end - A([x, y])
        u = normalize(p)
        d.line([tuple(end), tuple(end + u * 100)], fill=BG, width=10)
        d.line([tuple(end), tuple(end + u * 100)], fill=MINT, width=6)


def inspect_overlay(d, f):
    fn = projector(f)
    for i, pose in enumerate(f["poses"][10:16]):
        pos = pose[:3] + axis_z(pose[3:]) * (0.0132 if i in (2, 3) else 0.0157)
        pt = fn(pos)
        if f["rel"] < 8 + 5 * i:
            continue
        disk(d, pt, 32, BG, MINT, 4)
        x, y = pt
        d.line(
            (x - 14, y, x - 4, y + 10, x + 17, y - 12),
            fill=MINT,
            width=7,
            joint="curve",
        )


def overlay(im, f, obs):
    im = im.convert("RGB")
    if im.size != (W, H):
        im = im.resize((W, H), Image.Resampling.LANCZOS)
    clip = f["clip"]
    case = f["case"]
    t = f["t"]
    sup, heading, _ = COPY[clip]
    accent = GOLD if case in ("fast", "blind", "stress") else MINT
    if clip == "out":
        im.paste(BG, (0, 0, W, H), fade(540, 125, 252))
        d = ImageDraw.Draw(im)
        label(d, 80, 844, "RoboHatchery", 91, MINT, "mono")
        label(d, 83, 929, "github.com/SatoriYoukai/RoboHatchery", 48, WHITE, "mono")
        label(
            d,
            85,
            1002,
            "MuJoCo 仿真     /     光追渲染     /     变速回放     /     合成拟音",
            32,
            "#C3D5E1",
        )
        return im
    title = clip == "pair"
    if title:
        im.paste(BG, (0, 0, W, H), fade(90, 494, 248))
        d = ImageDraw.Draw(im)
        label(d, 80, 90, "RoboHatchery", 42, MINT, "mono")
        label(d, 390, 90, "MuJoCo 物理仿真", 33)
        label(d, 76, 205, heading, 84)
        return im
    survey_shot = clip in ("scan", "survey")
    im.paste(BG, (0, 0, W, H), fade(408 if not survey_shot else 380, 237, 248))
    d = ImageDraw.Draw(im)
    label(d, 78, 85, "RoboHatchery", 37, accent, "mono")
    header = {
        "blind": "复跑  /  禁用制动",
        "fast": "复跑  /  箱内剖视",
        "stress": "复跑  /  提高目标速度",
    }.get(case, "MuJoCo 仿真")
    if clip in ("bite", "rattle"):
        header = "MuJoCo 仿真  /  慢放"
    if clip == "wind_on":
        header = "回到原任务  /  仿真"
    if clip == "brake":
        header = "侧面回放  /  仿真"
    label(d, 366, 85, header, 32)
    rate = (
        "定格"
        if f["rate"] == 0
        else f"{f['rate']:.3f}×"
        if clip == "clearance"
        else f"{f['rate']:.2f}×"
    )
    label(d, 1628, 84, rate, 34, WHITE, "bold", "rs")
    time = f"{t:06.3f} s" if clip == "clearance" else f"{t:05.2f} s"
    label(d, 1845, 85, time, 39, accent, "mono", "rs")
    if survey_shot:
        survey(d, obs, f)
    if clip == "clearance":
        clearance_overlay(d, f)
    if clip == "wind_max":
        wind_overlay(d, f)
        sup = "位置跟踪误差峰值 15.2 cm"
    if clip == "wind_on":
        sup = f"横风   {abs(f['wind'][1]):.1f} m/s"
    if clip == "wind_reset":
        sup = "阵风已撤   /   复查时位置误差小于 0.1 mm"
    if clip == "brake":
        sup = "0.14 秒后停稳"
    if clip == "firstperson":
        beam = obs["front"][math.floor(t * 100 + 1e-6)]
        sup = "前向测距"
        if beam["hit"] is not None:
            x, y = projector(f)(beam_end(beam))
            sup += f"    {100 * beam['range_m']:.1f} cm"
            disk(d, (x, y), 21, BG, MINT, 5)
            disk(d, (x, y), 7, MINT)
    if clip == "check":
        inspect_overlay(d, f)
    if clip == "touch":
        if t < 34.226:
            heading = "接近地面"
        rpm = max(f["rpm"])
        status = "四桨最高转速    " + (f"{rpm:,.0f} rpm" if rpm >= 1 else "< 1 rpm")
        sup = status
    if clip == "descent":
        sup = "四电机独立驱动"
    if sup:
        d.rectangle((82, 871, 138, 877), fill=accent)
        label(d, 161, 886, sup, 37, accent, stroke=2)
    label(d, 78, 984, heading, 59 if len(heading) < 19 else 54)
    return im


def write_vtt(cuts, frames, out):
    shutdown = next(f["i"] for f in frames if f["clip"] == "touch" and f["t"] >= 34.226)

    def stamp(i):
        s = round(1000 * i / FPS)
        return f"00:{s // 60000:02}:{s // 1000 % 60:02}.{s % 1000:03}"

    lines = ["WEBVTT", ""]
    for a, b, name, *_ in cuts:
        if name == "rattle":
            continue
        if name == "bite":
            b = cuts[1][1]
        if name == "descent":
            b = shutdown
        elif name == "touch":
            a = shutdown
        line = 82 if name == "pair" else 12
        if name == "clearance":
            placement = "line:14% position:29% size:55% align:center"
        else:
            placement = f"line:{line}% position:50% align:center"
        lines += [f"{stamp(a)} --> {stamp(b)} {placement}", COPY[name][2], ""]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def command(dst, sound, crf):
    return [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-s",
        "1920x1080",
        "-pix_fmt",
        "rgb24",
        "-r",
        "24",
        "-i",
        "-",
        "-i",
        str(sound),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_metadata",
        "-1",
        "-vf",
        "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
        "-c:v",
        "libx264",
        "-threads",
        "6",
        "-preset",
        "slow",
        "-crf",
        str(crf),
        "-g",
        "48",
        "-profile:v",
        "high",
        "-level",
        "4.1",
        "-x264-params",
        "colorprim=bt709:transfer=bt709:colormatrix=bt709",
        "-color_primaries:v",
        "bt709",
        "-colorspace:v",
        "bt709",
        "-color_trc:v",
        "bt709",
        "-color_range",
        "tv",
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-b:a",
        "144k",
        "-movflags",
        "+faststart",
        "-metadata",
        "title=RoboHatchery | 一趟送货，三次意外",
        str(dst),
    ]


def complete_png(path):
    if not path.is_file() or path.stat().st_size < 12:
        return False
    with path.open("rb") as stream:
        stream.seek(-12, 2)
        return stream.read() == b"\x00\x00\x00\x00IEND\xaeB\x60\x82"


def process(frames, obs, source, dst, sound, crf, wait):
    with wave.open(str(sound), "rb") as audio:
        if (audio.getframerate(), audio.getnchannels(), audio.getnframes()) != (
            48000,
            2,
            len(frames) * 2000,
        ):
            raise RuntimeError(
                "The stereo sound and the 24 fps cut have different lengths."
            )
    files = [source / f"{f['source_i']:04d}.png" for f in frames]
    if not wait:
        for path in files:
            if not complete_png(path):
                raise FileNotFoundError(path)
    with subprocess.Popen(command(dst, sound, crf), stdin=subprocess.PIPE) as proc:
        try:
            for f, path in zip(frames, files):
                if wait and not complete_png(path):
                    print("Waiting for", path, flush=True)
                    deadline = time.monotonic() + wait
                    while not complete_png(path):
                        if time.monotonic() >= deadline:
                            raise TimeoutError(path)
                        time.sleep(1)
                with Image.open(path) as im:
                    if im.size != (W, H):
                        raise ValueError(path)
                    final = overlay(im, f, obs)
                    proc.stdin.write(final.tobytes())
                if f["i"] % 96 == 0:
                    print(f["i"], len(frames), flush=True)
        finally:
            proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Encoding failed")


def main():
    p = argparse.ArgumentParser()
    for key, value in [
        ("frames", "frames"),
        ("work", "work"),
        ("pack", "package"),
        ("runs", "runs/mission2"),
        ("output", "delivery"),
        ("audio", Path(__file__).parent / "sound" / "mission.wav"),
    ]:
        p.add_argument("--" + key, type=Path, default=Path(value))
    p.add_argument("--crf", type=float, default=21.5)
    p.add_argument(
        "--wait", type=int, default=0, help="Maximum seconds to wait per pending PNG"
    )
    p.add_argument("--vtt-only", action="store_true")
    a = p.parse_args()
    frames, cuts, obs = acquire(a.work, a.pack, a.runs)
    a.output.mkdir(exist_ok=True, parents=True)
    write_vtt(cuts, frames, a.output / "mission2-en.vtt")
    if not a.vtt_only:
        process(
            frames, obs, a.frames, a.output / "mission2-zh.mp4", a.audio, a.crf, a.wait
        )


if __name__ == "__main__":
    main()

