"""A motorized parts trolley enters the north aisle, rear bay to centerline."""

from math import cos, pi, sin
from xml.etree import ElementTree as ET

from examples.warehouse import plant

X = -0.12
START_Y = 1.60
STOP_Y = 0.70
START_TIME = 4.3
STOP_TIME = 6.4
SPEED = 0.55
RADIUS = 0.044
WHEELS = ("fl", "fr", "rl", "rr")
BODIES = ("intruder", *("intruder_" + name for name in WHEELS))


def _wheel(chassis, drives, name, side, end):
    tag = "intruder_" + name
    wheel = ET.SubElement(chassis, "body", name=tag, pos=plant.vec((side * 0.176, end * 0.156, RADIUS)))
    ET.SubElement(
        wheel,
        "joint",
        type="hinge",
        name=tag + "_axle",
        axis="1 0 0",
        damping=".0004",
        armature=".00008",
    )
    ET.SubElement(
        wheel,
        "geom",
        name=tag + "_tire",
        type="cylinder",
        size=f"{RADIUS} .021",
        zaxis="1 0 0",
        material="plant_rubber",
        mass=".14",
        friction="1 .003 .0001",
        condim="3",
        group="0",
        contype="1",
        conaffinity="1",
        solref=".006 1",
    )
    ET.SubElement(
        drives,
        "velocity",
        name=tag + "_drive",
        joint=tag + "_axle",
        kv=".11",
        ctrlrange="-15 15",
        ctrllimited="true",
        forcerange="-.29 .29",
        forcelimited="true",
    )
    g = plant.Plant()
    g.world = wheel
    g.prefix = tag
    for mat, dx, r in (("steel", 0.021, 0.034), ("ink", 0.022, 0.027), ("silver", 0.023, 0.012)):
        g.pin(mat, side * dx, 0, 0, r, 0.002, (0, pi / 2, 0))
    for k in range(6):
        a = k * pi / 3
        g.box(
            "stripe" if k == 0 else "steel",
            side * 0.023,
            0.019 * cos(a),
            0.019 * sin(a),
            0.002,
            0.014,
            0.006,
            (a, 0, 0),
        )
        g.pin("bright", side * 0.024, 0.009 * cos(a), 0.009 * sin(a), 0.0015, 0.002, (0, pi / 2, 0))


def _trolley(world, drives):
    chassis = ET.SubElement(world, "body", name="intruder", pos=plant.vec((X, START_Y, 0)))
    ET.SubElement(chassis, "freejoint", name="intruder_root")
    ET.SubElement(chassis, "inertial", pos="0 0 .217", mass="5.6", diaginertia=".15 .13 .18")
    g = plant.Plant()
    g.world = chassis
    g.prefix = "intruder"
    g.box("ink", 0, 0, 0.11, 0.42, 0.46, 0.042, solid="intruder_bumper")
    g.box("red", 0, 0, 0.145, 0.414, 0.455, 0.032, solid="intruder_deck")
    g.box("shale", 0, 0, 0.071, 0.265, 0.379, 0.044, solid="intruder_motor")
    g.box("red", 0, 0, 0.27, 0.389, 0.43, 0.218, solid="intruder_bin")
    g.box("rail", 0, 0, 0.381, 0.404, 0.441, 0.023, solid="intruder_rim")
    g.box("ink", 0, 0, 0.394, 0.372, 0.407, 0.008)
    for i in (-1, 1):
        carton_index = len(g.world)
        g.carton(i * 0.089, 0, 0.398, 0.165, 0.373, 0.058, "kraft" if i > 0 else "sand", False)
        g.box("label", i * 0.089, -0.069, 0.458, 0.091, 0.055, 0.001)
        # The packed cartons are secured to the trolley.
        g.world[carton_index].attrib.update(
            name=f"intruder_box_{i}", group="0", contype="1", conaffinity="1"
        )
        g.pin("steel", 0, i * 0.156, RADIUS, 0.012, 0.348, (0, pi / 2, 0))
        for j in (-1, 1):
            g.box("rail", i * 0.195, j * 0.216, 0.304, 0.022, 0.023, 0.284)
        g.box("rail", i * 0.195, 0, 0.439, 0.024, 0.45, 0.02, solid=f"intruder_handle_{i}")
        g.box("red", 0, i * 0.216, 0.439, 0.37, 0.018, 0.02)
        for k in range(-3, 4):
            g.box("rail", i * 0.197, k * 0.055, 0.275, 0.009, 0.015, 0.177)
        g.box("ink", i * 0.203, 0, 0.269, 0.007, 0.225, 0.148)
        g.geom("label", (i * 0.207, 0, 0.269), (0.085, 0.053, 0.001), xyaxes=f"0 {i} 0 0 0 1")
        for j in (-1, 1):
            for k in (-1, 1):
                g.pin("silver", i * 0.207, j * 0.099, 0.269 + k * 0.059, 0.004, 0.002, (0, pi / 2, 0))
            g.box("steel", i * 0.208, j * 0.171, 0.152, 0.005, 0.059, 0.03)
            g.pin("silver", i * 0.211, j * 0.171, 0.152, 0.008, 0.003, (0, pi / 2, 0))
            g.pin("ink", i * 0.213, j * 0.171, 0.152, 0.004, 0.002, (0, pi / 2, 0))
        g.box("stripe", i * 0.2105, 0, 0.109, 0.001, 0.432, 0.026)
        for k in range(-6, 7):
            g.box("ink", i * 0.2115, k * 0.032, 0.109, 0.001, 0.015, 0.024, (-0.42, 0, 0))
        g.panel("label", 0, i * 0.217, 0.274, 0.19, 0.12, i > 0)
        g.box("stripe", 0, i * 0.229, 0.145, 0.389, 0.003, 0.019)
    for k, name in enumerate(WHEELS):
        _wheel(chassis, drives, name, 1 if k % 2 == 0 else -1, -1 if k < 2 else 1)


def _stations(g):
    """Dock targets and a clear staging apron in the vacated storage bay."""
    # A low backstop, charging cabinet and a roller shutter at the north wall.
    x = -0.045
    g.box("shale", x, 2.306, 0.754, 0.751, 0.133, 1.508)
    g.box("ink", x, 2.234, 0.727, 0.671, 0.021, 1.403)
    for i in range(17):
        g.box("steel", x, 2.209, 0.052 + i * 0.079, 0.639, 0.028, 0.074)
    g.box("rail", x, 2.19, 1.433, 0.723, 0.064, 0.122)
    g.box("lamp", x, 2.128, 1.353, 0.517, 0.056, 0.033)
    g.panel("label", x, 2.155, 1.438, 0.144, 0.089)
    for side in [-1, 1]:
        u = x + side * 0.347
        g.box("hull", u, 2.17, 0.697, 0.057, 0.063, 1.372)
        g.box("stripe", u, 2.131, 0.53, 0.038, 0.019, 0.917)
        for j in range(9):
            g.box("rubber", u, 2.118, 0.12 + j * 0.101, 0.044, 0.009, 0.041, (0, 0.37, 0))
        g.box("ink", u, 2.1, 0.092, 0.081, 0.068, 0.184)
        g.box("stripe", u, 1.762, 0.001, 0.023, 0.61, 0.001)
        g.box("stripe", u - side * 0.016, 1.457, 0.001, 0.05, 0.023, 0.001)
    g.box("bright", 0.406, 2.055, 0.49, 0.155, 0.32, 0.98)
    g.box("ink", 0.406, 1.887, 0.82, 0.14, 0.026, 0.215)
    for i, mat in enumerate(("led", "stripe", "red")):
        g.pin(mat, 0.406, 1.866, 0.88 - i * 0.058, 0.02, 0.02, (pi / 2, 0, 0))
    for j in range(9):
        g.box("steel", 0.406, 1.89, 0.14 + j * 0.028, 0.119, 0.012, 0.016)
    # The alignment head is outside the swept area of the delivery tug.
    g.box("hull", 1.802, 0, 0.132, 0.051, 0.419, 0.264)
    g.box("rail", 1.797, 0, 0.269, 0.074, 0.448, 0.027)
    g.geom("drop", (1.775, 0, 0.197), (0.155, 0.039, 0.001), xyaxes="0 -1 0 0 0 1")
    for side in [-1, 1]:
        v = side * 0.175
        g.box("steel", 1.77, v, 0.097, 0.027, 0.052, 0.074)
        g.pin("ink", 1.752, v, 0.1, 0.022, 0.015, (0, pi / 2, 0))
        g.pin("led", 1.743, v, 0.1, 0.009, 0.007, (0, pi / 2, 0))
        for u in (1.295, 1.605):
            g.box("pipe", u, side * 0.19, 0.001, 0.072, 0.018, 0.001)
    for i in range(-3, 4):
        g.box("steel", 1.773, i * 0.034, 0.072, 0.013, 0.017, 0.048)


def build():
    """Reuse the clear cell, replacing the last north bay with a staging area."""
    root = ET.fromstring(plant.build(0))
    world = root.find("worldbody")
    old = plant.Plant()
    old.storage(-3.29, 4)
    old_geoms = {ET.tostring(item) for item in old.world}
    if not old_geoms.issubset({ET.tostring(item) for item in world}):
        raise ValueError("North storage geometry has changed. Review the trolley staging bay.")
    for item in list(world):
        if ET.tostring(item) in old_geoms:
            world.remove(item)
    decor = plant.Plant()
    decor.world = world
    decor.storage(-3.29, 3)
    _stations(decor)
    _trolley(world, ET.SubElement(root, "actuator"))
    return ET.tostring(root, encoding="unicode")


def reference(t):
    """Position and velocity of a trapezoidal motion profile."""
    span = STOP_TIME - START_TIME
    ramp = span - (START_Y - STOP_Y) / SPEED
    u = t - START_TIME
    if u <= 0:
        return START_Y, 0.0
    if u >= span:
        return STOP_Y, 0.0
    if u < ramp:
        return START_Y - 0.5 * SPEED * u * u / ramp, -SPEED * u / ramp
    if u < span - ramp:
        return START_Y - SPEED * (u - 0.5 * ramp), -SPEED
    return STOP_Y + 0.5 * SPEED * (span - u) ** 2 / ramp, -SPEED * (span - u) / ramp


def control(model, data):
    """Only the four axle velocity references are actuated."""
    y, vy = reference(data.time)
    actual = data.joint("intruder_root").qpos[1]
    # Feed forward the translational load per motor and wheel inertia.
    # Positive spin around +X drives the contact patch toward +Y.
    ramp = STOP_TIME - START_TIME - (START_Y - STOP_Y) / SPEED
    acc = 0.0
    if START_TIME <= data.time < START_TIME + ramp:
        acc = -SPEED / ramp
    if STOP_TIME - ramp <= data.time < STOP_TIME:
        acc = SPEED / ramp
    wheel_inertia = 0.5 * 0.14 * RADIUS**2 + 0.00008
    load_inertia = (5.6 / 4 + 0.14) * RADIUS**2 + wheel_inertia
    feed = (load_inertia * acc + 0.0004 * vy) / 0.11
    speed = -(vy + feed + 8 * (y - actual)) / RADIUS
    for name in WHEELS:
        data.actuator(f"intruder_{name}_drive").ctrl[0] = max(-15.0, min(15.0, speed))
