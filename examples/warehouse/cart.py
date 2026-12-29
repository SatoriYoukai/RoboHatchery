"""Differential drive tug and free parts tote. Drawing dimensions in mm."""

from math import cos, pi, sin
from xml.etree.ElementTree import Element, SubElement, tostring


def _m(values):
    return " ".join(f"{value * .001:.8g}" for value in values)


def _skin(asset, name, sections):
    """Join equal-size CCW outlines ordered from bottom to top."""
    n = len(sections[0])
    last = (len(sections) - 1) * n
    faces = []
    for i in range(1, n - 1):
        faces.extend(((0, i + 1, i), (last, last + i, last + i + 1)))
    for k in range(0, last, n):
        for i in range(n):
            a, b = k + i, k + (i + 1) % n
            faces.extend(((a, b, b + n), (a, b + n, a + n)))
    SubElement(asset, "mesh", name="tug_" + name,
               vertex=" ".join(_m(p) for row in sections for p in row),
               face=" ".join(str(i) for face in faces for i in face))


def _casting(asset, name, layers):
    """An outline has height, two half-extents and a corner radius."""
    sections = []
    for z, x, y, r in layers:
        row = []
        for q, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
            for step in range(5):
                a = (q + step / 4) * pi / 2
                row.append((sx * (x - r) + r * cos(a), sy * (y - r) + r * sin(a), z))
        sections.append(row)
    _skin(asset, name, sections)


def _assets(asset):
    colors = {
        "enamel": ".025 .55 .53", "edge": ".075 .78 .72", "rubber": ".066 .083 .108",
        "graphite": ".123 .171 .22", "black": ".027 .054 .089", "steel": ".49 .60 .67",
        "alloy": ".81 .88 .90", "white": ".96 .97 .91", "amber": "1 .63 .048",
        "ochre": ".78 .344 .024", "yellow": "1 .784 .175", "red": ".92 .10 .045",
        "ice": ".62 .98 1", "cyan": ".02 .84 .98", "green": ".13 .96 .45",
    }
    for name, rgb in colors.items():
        metal = name in ("steel", "alloy")
        lit = name in ("ice", "cyan", "green", "red")
        SubElement(asset, "material", name="tug_" + name, rgba=rgb + " 1",
                   specular=".65" if metal else ".19", shininess=".49" if metal else ".30",
                   emission=".48" if lit else "0")
    _casting(asset, "bumper", [(15, 135, 89, 16), (18, 139.6, 94, 17),
                               (26, 139.6, 94, 17), (28, 137, 91, 16)])
    _casting(asset, "shell", [(27, 135, 89, 15), (31, 138.5, 93, 18),
                              (50, 138.5, 93, 18), (57, 133, 87, 14)])
    _casting(asset, "plate", [(56, 131, 85, 12), (60, 127, 81, 10)])
    _casting(asset, "base", [(-35, 67, 51, 8), (-32, 70, 54, 9), (-29, 70, 54, 9)])
    _casting(asset, "pad", [(59, 83, 67, 8), (61, 83, 67, 8)])
    # Recess the hub faces while retaining the full 38 mm tyre width.
    shoulder = [(5, 55), (6, 53), (7, 55), (15, 55), (18, 52),
                (19, 49), (19, 46), (16, 42)]
    profile = [(-z, r) for z, r in reversed(shoulder)] + shoulder
    angles = [2 * pi * i / 64 for i in range(64)]
    _skin(asset, "tyre", [[(r * cos(a), r * sin(a), z) for a in angles]
                          for z, r in profile])


def _visual(body, shape, color, pos, size=None, **attrs):
    if size is not None:
        attrs["size"] = _m(size)
    if shape == "mesh":
        attrs["mesh"] = "tug_" + attrs["mesh"]
    SubElement(body, "geom", type=shape, pos=_m(pos), material="tug_" + color,
               contype="0", conaffinity="0", mass="0", group="2", **attrs)


def _box(body, color, pos, size, angle=0):
    _visual(body, "box", color, pos, size, quat=f"{cos(angle / 2)} 0 0 {sin(angle / 2)}")


def _disc(body, color, pos, radius, half, axis="0 0 1"):
    _visual(body, "cylinder", color, pos, (radius, half), zaxis=axis)


def _collider(body, shape, pos, size, mass, **attrs):
    SubElement(body, "geom", type=shape, size=_m(size), pos=_m(pos), mass=str(mass),
               group="3", rgba="0 0 0 0", **attrs)


def _wheel(cart, side, name):
    wheel = SubElement(cart, "body", pos=_m((0, side * 115, 0)))
    SubElement(wheel, "joint", name=name, axis="0 1 0")
    axis = "0 1 0"
    _collider(wheel, "cylinder", (0, 0, 0), (55, 19), .15, zaxis=axis)
    _visual(wheel, "mesh", "rubber", (0, 0, 0), mesh="tyre", zaxis=axis)
    for color, r, y in (("graphite", 42, 16.15), ("alloy", 36, 16.5),
                        ("steel", 32, 16.8), ("black", 29, 17.1),
                        ("alloy", 17, 17.5), ("graphite", 11, 18), ("edge", 6, 18.5)):
        _disc(wheel, color, (0, side * y, 0), r, .45, axis)
    for i in range(6):
        a = i * pi / 3
        _visual(wheel, "box", "steel", (22 * cos(a), side * 17.65, 22 * sin(a)),
                (9, .5, 4.2), quat=f"{cos(a / 2)} 0 {-sin(a / 2)} 0")
        _disc(wheel, "white", (14 * cos(a), side * 18.2, 14 * sin(a)), 1.8, .6, axis)
    # A single index mark makes rotation and reversals legible.
    _box(wheel, "amber", (37, side * 17.6, 0), (7, .65, 3.5))


def _chassis(cart):
    for mesh, color in (("bumper", "graphite"), ("shell", "enamel"),
                        ("plate", "edge"), ("pad", "rubber")):
        _visual(cart, "mesh", color, (0, 0, 0), mesh=mesh)
    _box(cart, "graphite", (0, 0, 7), (99, 70, 12))
    _disc(cart, "steel", (0, 0, 0), 14, 97, "0 1 0")
    for side in (-1, 1):
        x = side * 115
        _disc(cart, "graphite", (x, 0, -1), 21, 17)
        _disc(cart, "steel", (x, 0, -20), 18, 6)
        _visual(cart, "sphere", "rubber", (x, 0, -37), (18,))
        _box(cart, "black", (side * 138.7, 0, 41), (.55, 72, 10))
        for sign in (-1, 1):
            _box(cart, "ice" if side > 0 else "red", (side * 139.6, sign * 54, 41),
                 (.4, 14, 4))
            _box(cart, "alloy", (side * 139.6, sign * 40, 41), (.4, 1, 5))
            _box(cart, "black", (side * 89, sign * 93, 40), (26, .5, 7))
            for k in range(5):
                _box(cart, "steel", (side * (72 + k * 8), sign * 93.65, 40), (1.6, .35, 5))
            _disc(cart, "alloy", (side * 110, sign * 71, 60), 3, .6)
        for k in range(3):
            _box(cart, "amber", (side * 139.8, side * (40 + k * 9), 22), (.2, 2.5, 3))
        _disc(cart, "steel", (139, side * 21, 42), 7.6, .5, "1 0 0")
        _disc(cart, "cyan", (139.5, side * 21, 42), 5.3, .25, "1 0 0")
        _disc(cart, "black", (139.75, side * 21, 42), 3.3, .25, "1 0 0")
        for k in range(2):
            _box(cart, "white", (96 + 16 * k, side * 13, 60.4), (2.6, 16, .5), side * .5)
        _box(cart, "white", (0, side * 74, 60.2), (79, 1.5, .45))
    _box(cart, "cyan", (139.6, 0, 44), (.4, 8, 2))
    _box(cart, "graphite", (-139.5, 0, 41), (.3, 30, 7))
    for i in range(-3, 4):
        _box(cart, "black", (-139.85, i * 8, 41), (.15, 2.5, 5))
    _box(cart, "graphite", (-105, 16, 60.2), (13, 32, .5))
    for k in range(5):
        _box(cart, "green" if k < 4 else "steel", (-105, -5 + 10 * k, 60.8), (7, 3.3, .2))
    _disc(cart, "yellow", (-105, -42, 60.2), 13, .45)
    _disc(cart, "red", (-105, -42, 60.8), 9, .2)


def _tote(tote):
    _visual(tote, "mesh", "ochre", (0, 0, 0), mesh="base")
    for side in (-1, 1):
        _box(tote, "amber", (0, side * 52, 0), (69, 2, 31))
        _box(tote, "amber", (side * 67, 0, -6), (2, 50, 25))
        for direction in (-1, 1):
            _box(tote, "amber", (side * 67, direction * 36, 24), (2, 14, 6))
        for z, h, color in ((-27, 3, "ochre"), (27.5, 1.5, "ochre"), (32, 3, "yellow")):
            _box(tote, color, (0, side * 54, z), (74, 4, h))
            _box(tote, color, (side * 70, 0, z), (4, 50, h))
        for x in (-66, -37, 37, 66):
            _box(tote, "yellow", (x, side * 55, 0), (2.2, 2.2, 28))
        for y in (-46, -26, 26, 46):
            _box(tote, "yellow", (side * 70, y, 0), (2, 2, 28))
        _box(tote, "white", (0, side * 54.5, 0), (24, .5, 14))
        for i, w in enumerate((1, 2, 1, 1, 2, 2, 1, 1, 1)):
            _box(tote, "graphite", ((i - 4) * 4.8, side * 55.1, 1), (w, .2, 8))
    _box(tote, "graphite", (0, 0, -14), (65, 50, 16))
    for x in (-41, 0, 41):
        for y in (-24, 24):
            h = 22 if x == 0 else 27
            _disc(tote, "steel", (x, y, h / 2), 17, h / 2)
            _disc(tote, "enamel" if x == 0 else "alloy", (x, y, h), 19, 2)
            _disc(tote, "graphite", (x, y, h + 2), 12, 1)
            _disc(tote, "steel", (x, y, h + 3), 9, 1)
            _disc(tote, "black", (x, y, h + 4), 6, .4)


def build() -> str:
    """Build a radian MJCF fragment preserving airground inertia and contacts."""
    root = Element("mujoco")
    _assets(SubElement(root, "asset"))
    world = SubElement(root, "worldbody")
    cart = SubElement(world, "body", name="cart", pos="-1.45 0 .056")
    SubElement(cart, "freejoint")
    _collider(cart, "box", (0, 0, 38), (140, 94, 23), 1.1)
    for x in (115, -115):
        _collider(cart, "sphere", (x, 0, -37), (18,), .02, friction=".005", priority="1")
    _chassis(cart)
    motors = SubElement(root, "actuator")
    for side, name in ((1, "left"), (-1, "right")):
        _wheel(cart, side, name)
        SubElement(motors, "velocity", name=name + "_speed", joint=name,
                   kv=".15", forcerange="-.16 .16")
    tote = SubElement(world, "body", name="bin", pos="-1.45 0 .154")
    SubElement(tote, "freejoint")
    _collider(tote, "box", (0, 0, 0), (74, 58, 35), .25)
    _tote(tote)
    return tostring(root, encoding="unicode")
