"""Export the 19 Millimetres camera cut from existing Mission 2 motion logs."""

import argparse
import json
import math
from pathlib import Path
import shutil
from unittest.mock import patch

import numpy as np

from .cycles import pack
from .cycles.shots import choose_camera


def cuts():
    """Source clips as (frame count, name, log, time in, time out).

    The exporter renders clearance last and places it before accelerate in
    the playback timeline. Only that shot comes from the fast trial.
    """
    r = json.loads(Path(__file__).with_name("results.json").read_bytes())
    main, stress = (r["trials"][key] for key in ("main", "stress"))
    e = main["event_s"]
    z = main["zone"]
    contact = z["first_plate_contact_s"]
    windpeak = main["rescan"]["pos_error_m"]["t"]
    strike = stress["zone"]["first_plate_contact_s"]
    crash = stress["first_contacts"]["bin"]["t"]
    # Bearing 4 reaches its peak clearance at this instant.
    apex = 19.756
    return [
        (44, "bite", "main", contact - 0.572, z["total_plate_normal_N"]["t"]),
        (72, "reveal", "main", 0.12, 1.20),
        (57, "rise", "main", 1.2, 2.34),
        (45, "launch", "main", 2.34, e["first_scan"]),
        (106, "entry", "main", e["first_scan"], e["stopped"] + 0.25),
        (43, "brake", "main", e["brake"] - 0.36, e["stopped"] + 0.025),
        (83, "wind_on", "main", e["request"] + 0.14, windpeak + 0.16),
        (54, "wind_reset", "main", windpeak + 0.16, 8.57),
        (50, "survey", "main", 8.57, e["recheck"]),
        (49, "scan", "main", e["recheck"], e["recheck"]),
        (49, "reverse", "main", e["recheck"], e["transfer"]),
        (84, "reroute", "main", e["transfer"], e["cross"] + 0.88),
        (48, "step", "main", e["cross"] + 0.88, contact - 0.572),
        (65, "follow", "main", contact - 0.572, 21.31),
        (68, "lateral", "main", 21.31, 22.35),
        (45, "bearings", "main", 22.35, 23.38),
        (39, "accelerate", "stress", strike - 0.45, strike + 0.11),
        (68, "spill", "stress", strike + 0.11, crash + 0.145),
        (42, "fallout", "stress", crash + 0.145, 21.22),
        (54, "escort", "main", 23.38, 25.62),
        (58, "dock", "main", 25.62, e["settle"]),
        (48, "check", "main", e["settle"], main["end_s"]),
        (47, "descent", "landing", 30.43, 33.91),
        (61, "touch", "landing", 33.91, 35.56),
        (61, "out", "landing", 35.56, 36.63),
        (69, "clearance", "fast", apex - 0.085, apex + 0.085),
    ]


def smooth(x):
    v = max(0, min(x, 1))
    return v * v * (3 - 2 * v)


A = np.asarray


def camera(clip, u, t, poses, track):
    """Return the camera at a shot fraction u and simulation time t in seconds."""
    frame = _camera(clip, u, t, poses, track)
    if clip == "reveal":
        frame["mm"] = 42 - 24.9 * ((42 - frame["mm"]) / 22)
    elif clip == "dock":
        frame["mm"] = 34.0
    elif clip == "launch":
        frame["mm"] *= 0.933
    return frame


def _camera(clip, u, t, poses, track):
    c, d, b, r = (poses[k][:3] for k in ("cart", "cf2", "bin", "intruder"))
    v = smooth(u)

    def lerp(a, b, q=v):
        return A(a) * (1.0 - q) + A(b) * q

    def shot(eye, aim, mm, ap=8, focus=None, roll=0.0):
        eye = A(eye)
        return dict(
            eye=eye,
            aim=A(aim),
            mm=float(mm),
            ap=float(ap),
            focus=float(np.linalg.norm(A(aim if focus is None else focus) - eye)),
            roll=roll,
        )

    if clip == "bite":
        eye = lerp((0.31, -0.963, 0.026), (0.163, -0.997, 0.054), u)
        aim = lerp((0.022, -0.815, 0.029), (-0.365, -0.778, 0.074))
        return shot(
            eye,
            aim,
            38,
            6.3,
            lerp(
                (0.04, -0.815, 0.019),
                c + [0.06, -0.133, -0.013],
                smooth((u - 0.12) / 0.58),
            ),
        )
    if clip == "reveal":
        eye = lerp((-0.797, -0.344, 0.169), (-1.29, -1.06, 0.479), 0.7 * u + 0.3 * v)
        aim = lerp((-1.473, 0.025, 0.106), (-1.244, 0.029, 0.474), v * v)
        return shot(eye, aim, 42 - 22 * v, 6.3, c + [0, 0, 0.1])
    if clip == "rise":
        eye = d + lerp((-0.31, -0.132, -0.04), (-0.343, -0.281, 0.206), u)
        return shot(eye, d + [0.016, 0.0, 0.001], 51 - 7 * v, 8, d)
    if clip == "launch":
        eye = lerp((-0.667, -0.147, 1.59), (-1.56, -1.03, 2.22), u)
        return shot(eye, lerp(d, (-0.45, 0.33, 0.666)), 31 - 8 * v, 12, d)
    if clip == "entry":
        if t < 4.36:
            k = 0
        elif t < 4.56:
            k = 0.5 * (t - 4.36) ** 2 / 0.20
        elif t < 5.12:
            k = t - 4.46
        elif t < 5.60:
            k = 0.90 - 0.5 * (5.60 - t) ** 2 / 0.48
        else:
            k = 0.90
        x = -0.875 + 0.44 * k
        return shot(
            (x, 0.018, 1.19), (x, 0.636 + 0.2 * k, 0.098), 26, 14, (x, 0.735, 0.133)
        )
    if clip == "brake":
        eye = c + [0.066, -0.178, 0.072]
        return shot(eye, c + [0.393, 0.013, 0.056], 23, 11, r + [0, -0.16, 0.19])
    if clip == "wind_on":
        return shot(
            (0.735, 0.39, 1.503), (0.087, 0.14, 1.464), 53, 12, (0.075, 0.131, 1.493)
        )
    # Follow the aircraft with a 100 ms camera lag.
    if clip == "wind_reset":
        past = track.q[round((t - 0.100) * 500), :3]
        assert np.linalg.norm(past - d) < 0.15
        eye = past + lerp((0.442, -0.005, -0.086), (0.281, -0.149, -0.016), u)
        return shot(
            eye, 0.55 * d + 0.45 * past + [0.0, 0.006, -0.001], 55 - 16 * v, 8, d
        )
    if clip == "survey":
        eye = lerp((0.56, 0.194, 1.416), (1.295, -0.707, 2.61), 0.60 * u + 0.40 * v)
        return shot(eye, lerp(d, (-0.08, 0.051, 0.61), v), 39 - 15 * v, 12, d)
    if clip == "scan":
        eye = lerp((1.295, -0.707, 2.61), (1.222, -0.836, 2.48))
        return shot(eye, (-0.08, 0.051, 0.61), 24, 12, d)
    if clip == "reverse":
        eye = lerp((-0.279, 0.285, 0.204), (-0.892, 0.32, 0.237), u)
        return shot(eye, c + [0.042, -0.016, 0.076], 38, 7, c + [0, -0.07, 0.05])
    if clip == "reroute":
        eye = lerp((-1.861, -0.022, 1.36), (-1.004, -1.49, 0.276), v)
        eye[0] -= 0.41 * math.sin(math.pi * u)
        return shot(eye, c + [0.045, 0.012, 0.074], 28 + 12 * v, 8, c + [0.03, 0, 0.06])
    if clip == "step":
        eye = lerp((-0.046, -0.901, 0.039), (-0.444, -0.953, 0.061), u)
        return shot(
            eye, c + [0.038, -0.056, 0.05], 36 - 10 * v, 8, c + [0.102, -0.10, 0.023]
        )
    # Keep the horizon level even as the chassis rolls.
    if clip in ("follow", "lateral"):
        wide = clip == "lateral"
        x = c[0] + (0.023 if wide else 0.042)
        z = 0.068 if wide else 0.077
        return shot(
            (x, -1.207 if wide else -1.39, z),
            (x, -0.817, z),
            46 if wide else 41,
            8,
            (x, -0.839, z),
        )
    if clip == "bearings":
        return shot(
            b + lerp((-0.16, -0.30, 0.29), (0.016, -0.195, 0.122), u),
            b + [0.013, -0.015, 0.026],
            49,
            8,
        )
    if clip == "clearance":
        q = choose_camera(clip, u, t, poses, track)
        q["mm"] = 49 + 7 * v
        q["eye"] = q["eye"] + np.array([0.014, 0, 0.003])
        q["aim"] = q["aim"] + np.array([0.015, 0, -0.0028])
        return q
    if clip == "accelerate":
        eye = c + [0.023, -0.507, 0.013]
        return shot(eye, c + [0.023, -0.11, 0.013], 46, 8, c + [0.023, -0.135, 0.013])
    if clip == "spill":
        aim = 0.51 * c + 0.49 * b
        return shot(
            lerp((0.014, -1.457, 0.139), (-0.154, -1.562, 0.238), u),
            aim + [0, 0, 0.025],
            43,
            10,
            aim,
        )
    if clip == "fallout":
        return shot(
            lerp((0.547, -1.665, 0.297), (0.227, -1.454, 0.201), u),
            0.43 * c + 0.57 * b + [0, 0, 0.011],
            42,
            9,
            b,
        )
    if clip == "escort":
        eye = lerp((0.992, -1.323, 0.214), (1.926, -1.75, 0.804), u)
        return shot(
            eye, lerp(c + [0, 0, 0.039], 0.69 * c + 0.31 * d), 41 - 16 * v, 14, c
        )
    if clip == "dock":
        return shot(
            lerp((1.666, 0.321, 0.309), (1.715, 0.375, 0.389), u),
            c + [0, 0, 0.051],
            38,
            8,
            b,
        )
    if clip == "check":
        return shot(
            b + lerp((0.354, 0.172, 0.227), (0.113, 0.041, 0.288), u),
            b + [0.001, 0, 0.026],
            51,
            11,
            b + [0, 0, 0.03],
        )
    if clip == "descent":
        return shot(
            d + lerp((-0.192, -0.225, 0.083), (-0.163, -0.222, 0.006)),
            d + [0, 0, -0.016],
            40,
            8,
            d,
        )
    if clip == "touch":
        return shot(
            lerp((-1.248, -0.230, 0.031), (-1.128, -0.225, 0.025), u),
            d + [0, 0, -0.001],
            47,
            9,
            d,
        )
    if clip == "out":
        return shot(
            lerp((-1.128, -0.225, 0.025), (-1.423, -0.482, 0.096)),
            d + lerp((0, 0, -0.001), (-0.077, 0, 0.034)),
            47,
            8,
            d,
        )
    raise KeyError(clip)


# Blender evaluates this block inside the generated copy of the scene renderer.
LIGHTS = """# Directional, baffled fixtures. Keep the actual plant geometry.
for light in bpy.data.lights: light.energy*=.72
def slash(loc,aim,dim,power,color,spread):
    t=area(loc,aim,dim,power,color)
    t.data.spread=math.radians(spread)
    return t
slash((.68,-.341,.899),(-.02,-.74,.024),(.85,.11),10,(1,.57,.246),63)
slash((.15,-1.728,.301),(.09,-.71,.114),(1.34,.055),2.1,(.21,.73,1.),59)
slash((-.65,.87,.63),(-1.26,.356,.021),(.53,.132),4.2,(.98,.644,.33),75)
slash((-1.96,.014,.782),(-1.32,.19,.04),(.46,.15),3.1,(.22,.64,1.),86)
slash((-1.328,.352,.21),(-1.09,.08,.01),(.27,.017),.37,(1,.53,.22),61)
slash((-1.01,-.243,.25),(-1.10,-.009,.009),(.167,.016),.22,(.22,.73,1.),63)
slash((.62,-.713,1.51),(-.101,.115,1.388),(.187,.97),5,(.239,.72,1.),72)
slash((.28,.746,1.851),(.178,.22,1.453),(.372,.055),1.3,(1,.56,.291),74)
slash((1.119,-.076,.61),(1.471,-.148,.129),(.28,.072),1.95,(.2,.67,1.),86)
"""


def export(cache, runs, output):
    package = output / "pack"
    work = output / "work"
    for folder in (package, work):
        folder.mkdir(exist_ok=True, parents=True)
    src = Path(__file__).with_name("cycles")
    text = (src / "render.py").read_text(encoding="utf-8")
    anchor = 'cam = link(bpy.data.cameras.new("Prime"), "Prime")'
    if text.count(anchor) != 1:
        raise RuntimeError("Renderer changed. Check placement of the lights.")
    (package / "render.py").write_text(
        text.replace(anchor, LIGHTS + "\n" + anchor), encoding="utf-8"
    )
    shutil.copyfile(src / "warehouse_art.py", package / "warehouse_art.py")
    model = pack.stage(cache, package)
    with patch.object(pack, "choose_camera", camera):
        pack.bake(model, runs, package, work, cuts())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cache", type=Path, default=Path.home() / ".cache" / "robotfoundry"
    )
    parser.add_argument("--runs", type=Path, default=Path("runs/mission2"))
    parser.add_argument("--out", type=Path, default=Path("runs/director"))
    args = parser.parse_args()
    export(args.cache, args.runs, args.out)


if __name__ == "__main__":
    main()
