"""The camera follows the state; only the edit changes the playback rate."""

import json, math
import numpy as np
from pathlib import Path

A = np.asarray


def make_cuts(runs):
    return [
        (48, "bite", "main", 21.74, 22.24),
        (36, "rattle", "main", 22.85, 23.22),
        (72, "pair", "main", 0.05, 0.7),
        (54, "establish", "main", 0.7, 2.34),
        (56, "launch", "main", 2.34, 4.2),
        (54, "scan", "main", 4.2, 4.2),
        (60, "entry", "main", 4.3, 5.5),
        (48, "firstperson", "main", 5.5, 5.91),
        (72, "brake", "main", 5.6, 6.22),
        (60, "blind", "blind", 5.6, 7.02),
        (60, "wind_on", "main", 6.07, 6.91),
        (62, "wind_max", "main", 6.91, 7.59),
        (64, "wind_reset", "main", 7.59, 10.11),
        (72, "survey", "main", 10.11, 10.11),
        (60, "reverse", "main", 10.11, 12.09),
        (62, "reroute", "main", 12.09, 16.75),
        (58, "step", "main", 17.2, 19.6),
        (68, "follow", "main", 19.6, 21.25),
        (64, "lateral", "main", 21.25, 22.28),
        (56, "bearings", "main", 22.55, 23.29),
        (58, "accelerate", "stress", 19.13, 19.58),
        (84, "spill", "stress", 19.58, 20.18),
        (64, "fallout", "stress", 20.18, 21.21),
        (60, "normal", "main", 22.67, 23.31),
        (60, "escort", "main", 23.31, 24.4),
        (62, "dock", "main", 24.4, 29.4),
        (72, "check", "main", 29.43, 30.4),
        (60, "descent", "landing", 30.43, 33.704),
        (64, "touch", "landing", 33.704, 35.594),
        (84, "out", "landing", 35.594, 36.63),
        # Last in source order to keep the first pass independently renderable.
        (91, "clearance", "fast", 19.666, 19.846),
    ]


def choose_camera(clip, u, t, poses, track):
    v = u * u * (3 - 2 * u)

    def mix(a, b):
        return A(a) + (A(b) - A(a)) * v

    def shot(eye, aim, mm, ap=8, focus=None, roll=0):
        eye = A(eye)
        aim = A(aim)
        focal = aim if focus is None else A(focus)
        return dict(
            eye=eye,
            aim=aim,
            mm=float(mm),
            ap=float(ap),
            focus=float(np.linalg.norm(focal - eye)),
            roll=float(roll),
        )

    def xyz(k):
        return poses[k][:3]

    c = xyz("cart")
    d = xyz("cf2")
    b = xyz("bin")
    r = xyz("intruder")
    if clip == "bite":
        eye = mix((0.145, -1.106, 0.102), (-0.05, -1.11, 0.084))
        return shot(eye, (0.035, -0.787, 0.067), 47, 6.3, c + [0, -0.12, 0])
    if clip == "rattle":
        return shot(
            c + mix((0.116, -0.143, 0.257), (0.14, -0.07, 0.29)),
            c + [0, 0, 0.116],
            50,
            10,
            b + [0, 0, 0.029],
        )
    if clip == "pair":
        return shot(
            d + mix((0.103, -0.149, 0.285), (0.137, -0.19, 0.347)),
            d + mix((-0.17, 0.05, -0.326), (-0.163, 0.029, -0.423)),
            34 - 5 * v,
            24,
            d + [-0.04, 0.0, -0.12],
        )
    if clip == "establish":
        return shot(
            mix((-0.4, -1.94, 1.7), (0.11, -2.27, 1.92)),
            (-1, 0.13, 0.62),
            26,
            9,
            (-1, 0.5, 0.8),
        )
    if clip == "launch":
        return shot(
            d + mix((-0.325, -0.097, 0.089), (-0.148, -0.208, 0.119)),
            d + [0.02, 0, -0.005],
            45,
            9,
            d,
        )
    if clip in ("scan", "survey"):
        eye = (
            mix((-0.24, -1.42, 2.78), (0.15, -1.31, 2.83))
            if clip == "scan"
            else mix((1.28, -1.50, 2.81), (1.04, -1.43, 2.71))
        )
        return shot(eye, (0, 0.04, 0.53), 22, 11, (0, 0.14, 0.65))
    if clip == "entry":
        eye = mix((-0.927, 0.658, 0.907), (-0.947, 0.524, 0.651))
        return shot(eye, r + [-0.005, 0, 0.212], 34, 6, r + [0, 0, 0.285])
    if clip == "firstperson":
        w, x, y, z = poses["cart"][3:]
        f = A((1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)))
        up = A((2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)))
        eye = c + 0.163 * f + 0.09 * up
        return shot(eye, eye + f - 0.122 * up, 15, 15, r + [0, 0, 0.2])
    if clip in ("brake", "blind"):
        return shot(
            (-0.735, 1.555, 0.474), (-0.58, 0.74, 0.122), 26, 9, (-0.535, 0.74, 0.115)
        )
    if clip == "wind_on":
        return shot(
            d + mix((0.298, -0.102, 0.031), (0.267, -0.012, -0.015)),
            d + [0, 0, -0.006],
            52,
            9,
            d,
        )
    if clip == "wind_max":
        return shot(
            (-0.251, 0.213, 1.554),
            mix((0.088, 0.187, 1.487), (0.088, 0.239, 1.473)),
            45,
            12,
            d,
        )
    if clip == "wind_reset":
        return shot(
            d + mix((-0.235, 0.13, 0.017), (-0.40, 0.233, 0.097)),
            d + [0.0, 0.005, -0.008],
            46,
            9,
            d,
        )
    if clip == "reverse":
        return shot(
            c + mix((0.472, 0.618, 0.337), (0.356, 0.607, 0.169)),
            c + [-0.025, 0, 0.031],
            47,
            6,
            c,
        )
    if clip == "reroute":
        return shot(
            mix((-0.53, -0.35, 2.31), (-0.42, -0.98, 2.56)),
            (-1.03, -0.08, 0.16),
            24,
            9,
            (-1, 0.03, 0.12),
        )
    if clip == "step":
        return shot(
            mix((0.85, -0.89, 0.129), (0.614, -0.808, 0.065)),
            (-0.5, -0.702, 0.029),
            54,
            11,
            mix((0.35, -0.8, 0.02), (-0.85, -0.7, 0.09)),
        )
    if clip == "follow":
        return shot(
            c + mix((0.40, -0.447, 0.079), (0.228, -0.57, 0.041)),
            c + [0.08, 0, 0.027],
            37,
            7,
            c + [0, -0.08, 0.022],
        )
    if clip == "lateral":
        return shot(
            c + mix((0.261, -0.443, 0.21), (-0.124, -0.549, 0.101)),
            c + [0.015, 0, 0.023],
            39,
            8,
            c,
        )
    if clip == "bearings":
        return shot(
            c + mix((-0.098, -0.067, 0.334), (0.042, -0.044, 0.316)),
            c + [0, 0, 0.098],
            47,
            9,
            b + [0, 0, 0.028],
        )
    if clip in ("fast", "normal"):
        return shot(
            c + [0.282, -0.319, 0.272],
            c + [0, 0, 0.023],
            38,
            7.1,
            c + [0, -0.08, 0.026],
        )
    if clip == "accelerate":
        return shot(
            c + mix((0.368, -0.6, 0.13), (0.282, -0.42, 0.105)),
            c + [0.06, 0, 0.016],
            43,
            8,
            c + [0, -0.08, 0.026],
        )
    if clip == "spill":
        return shot(
            mix((-0.261, -1.44, 0.319), (0.228, -1.664, 0.365)),
            0.62 * b + 0.38 * c + [0, 0, 0.005],
            42,
            8,
            b,
        )
    if clip == "fallout":
        return shot(
            mix((0.571, -1.491, 0.722), (0.731, -1.30, 0.278)),
            0.56 * b + 0.44 * c,
            38,
            8,
            b,
        )
    if clip == "escort":
        return shot(
            d + 0.43 * (d - c) + mix((-0.138, -0.195, -0.049), (-0.193, -0.24, -0.154)),
            d + 0.216 * (c - d),
            29,
            18,
            d + 0.102 * (c - d),
        )
    if clip == "dock":
        return shot(
            mix((0.408, -1.102, 0.721), (0.827, -0.563, 0.38)),
            c + [0.025, 0, 0.034],
            41,
            6,
            c,
        )
    if clip == "check":
        return shot(
            mix((1.39, -0.187, 0.66), (1.492, -0.142, 0.56)),
            b + [0, 0.001, -0.009],
            43,
            12,
            b + [0, 0, 0.028],
        )
    if clip == "descent":
        return shot(
            d + mix((0.204, -0.319, 0.156), (0.033, -0.297, 0.015)),
            d + [0, 0, -0.02],
            44,
            9,
            d,
        )
    if clip == "touch":
        return shot(
            d
            + mix((0.019, -0.211, -0.017), (-0.157, -0.129, 0.095))
            + [0, 0, max(0, 0.033 - d[2])],
            d + [0, 0, 0.001],
            39,
            10,
            d,
        )
    if clip == "clearance":
        # Camera rigidly mounted on the tote. The section is visual only.
        w, x, y, z = poses["bin"][3:]

        def rot(vv):
            vec = A([x, y, z])
            return A(vv) + 2 * np.cross(vec, np.cross(vec, vv) + w * A(vv))

        eye = b + rot([0.016, -0.175, 0.018])
        aim = b + rot([0.016, -0.024, 0.015])
        forward = (aim - eye) / np.linalg.norm(aim - eye)
        right = np.cross(forward, [0.0, 0.0, 1.0])
        right /= np.linalg.norm(right)
        up = np.cross(right, forward)
        axis = rot([0, 0, 1])
        roll = math.atan2(-axis @ right, axis @ up)
        return shot(eye, aim, 45, 10, xyz("bearing_4"), roll)
    if clip == "out":
        return shot(
            mix((1.096, -0.762, 0.33), (0.851, -1.344, 0.719)),
            mix((1.43, -0.02, 0.115), (1.25, -0.023, 0.192)),
            43 - 11 * v,
            5.6,
            b,
        )
    raise KeyError(clip)
