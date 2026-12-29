"""Original Cartesian workcell and free rolling rover in MJCF."""
import numpy as np

HOME = (0.0, -0.15, 0.23, 0.048)
RADIUS, HALF_HEIGHT, DROP = 0.041, 0.032, 0.003
DARK = "0.075 0.135 0.215 1"
STEEL = "0.35 0.44 0.54 1"
LIGHT = "0.86 0.91 0.96 1"
MINT = "0.06 0.87 0.65 1"
GOLD = "1 0.57 0.055 1"
CYAN = "0.035 0.64 0.86 1"
RUBBER = "0.09 0.115 0.14 1"


def layout_for(seed: int, level: int) -> dict:
    """Return poses in metres and a signed goal relative to the initial chassis."""
    if level not in (1, 2):
        raise ValueError("level must be 1 or 2")
    g = np.random.default_rng(seed)
    cx, cy = g.uniform(-0.033, 0.033, 2)
    deck = g.uniform(0.073, 0.083)
    parts = {}
    for name in (["controller", "battery"] if level == 2 else ["battery"]):
        sign = 0 if level == 1 else (-1 if name == "controller" else 1)
        sx = sign * 0.091 + g.uniform(-0.036, 0.036)
        sy = g.uniform(-0.36, -0.255)
        parts[name] = (float(sx), float(sy), float(cx + sign * .053), float(cy),
                       g.uniform(.040, .052), deck + HALF_HEIGHT + DROP)
    return dict(seed=seed, level=level, parts=parts,
                target=float(g.choice([-1, 1]) * g.uniform(0.25, 0.37)))


def _vec(values):
    return " ".join(f"{v:.9g}" for v in values)


def _detail(xyz, size, color, kind="box", extra=""):
    return (f'<geom type="{kind}" pos="{_vec(xyz)}" size="{_vec(size)}" rgba="{color}" '
            f'contype="0" conaffinity="0" group="2" mass="0" {extra}/>')


def _part(name, pose):
    x, y, _, _, z, _ = pose
    h = z - HALF_HEIGHT
    color = GOLD if name == "battery" else CYAN
    lines = [
        f'<geom name="pad_{name}" type="box" size=".052 .046 {h/2}" pos="{x} {y} {h/2}" rgba="{STEEL}"/>',
        _detail((x, y, h / 2), (.054, .048, h * .18), color),
        f'<body name="{name}" pos="{x} {y} {z}"><freejoint/>',
        f'<geom name="pack_{name}" type="box" size=".032 .025 .032" mass=".087" rgba="{color}"/>',
        _detail((0, 0, -.023), (.0323, .0253, .003), DARK),
        _detail((0, 0, .032), (.026, .019, .001), DARK),
    ]
    if name == "battery":
        for xx in (-.013, 0, .013):
            lines.append(_detail((xx, 0, .033), (.004, .011, .001), GOLD))
        lines.append(_detail((0, -.0252, .006), (.014, .0004, .0025), DARK))
        lines.append(_detail((0, -.0252, .006), (.0025, .0004, .014), DARK))
    else:
        for xx in (-.012, .012):
            lines.append(_detail((xx, -.025, .006), (.007, .001), DARK, "cylinder", 'euler="90 0 0"'))
            lines.append(_detail((xx, -.026, .006), (.003, .001), MINT, "cylinder", 'euler="90 0 0"'))
        lines.append(_detail((0, 0, .034), (.010, .010, .001), MINT))
    return "".join(lines) + "</body>"


def _rover(parts):
    cx, cy = np.mean([p[2:4] for p in parts.values()], axis=0)
    dz = next(iter(parts.values()))[5] - HALF_HEIGHT - DROP - RADIUS
    lines = [
        f'<body name="rover" pos="{cx} {cy} {RADIUS}"><freejoint/>',
        f'<geom name="deck" type="box" pos="0 0 {dz-.015}" size=".133 .074 .015" mass=".62" rgba="{DARK}"/>',
        _detail((0, 0, dz - .018), (.134, .075, .0024), MINT),
        _detail((0, 0, 0), (.118, .065, .011), STEEL),
    ]
    for sign in (-1, 1):
        for y in (-.046, .046):
            lines.append(_detail((sign * .133, y, dz - .008), (.001, .015, .004), LIGHT))
    for name, (_, _, dx, dy, _, _) in parts.items():
        x, y = dx - cx, dy - cy
        color = GOLD if name == "battery" else CYAN
        for sign in (-1, 1):
            for shift, yy, sx, sy in ((.043, 0, .004, .040), (0, .036, .039, .004)):
                pos = (x + sign * shift, y + sign * yy, dz + .005)
                lines.append(f'<geom type="box" pos="{_vec(pos)}" size="{sx} {sy} .005" mass=".009" rgba="{color}"/>')
        lines.append(_detail((x, y, dz), (.037, .030, .0004), STEEL))
        for shift in (-.012, .012):
            lines.append(_detail((x + shift, y, dz + .0005), (.004, .018, .0005), LIGHT))
    for i, (x, y) in enumerate(((-.089, -.089), (.089, -.089), (-.089, .089), (.089, .089))):
        side = np.sign(y)
        lines.extend([
            f'<body name="wheel{i}" pos="{x} {y} 0">',
            f'<joint name="axle{i}" type="hinge" axis="0 1 0" damping=".0004" armature=".00006"/>',
            f'<geom name="tire{i}" type="cylinder" size="{RADIUS} .014" mass=".063" euler="90 0 0" rgba="{RUBBER}"/>',
            _detail((0, side * .014, 0), (.029, .001), STEEL, "cylinder", 'euler="90 0 0"'),
            _detail((0, side * .016, 0), (.021, .002), DARK, "cylinder", 'euler="90 0 0"'),
            _detail((0, side * .018, 0), (.009, .002), MINT, "cylinder", 'euler="90 0 0"'),
            _detail((0, side * .018, .014), (.003, .001, .004), MINT),
            "</body>",
        ])
    return "".join(lines) + "</body>"


def _gantry():
    lines = []
    for x in (-.28, .28):
        for y in (-.461, .174):
            lines.append(_detail((x, y, .206), (.012, .012, .206), STEEL))
            lines.append(_detail((x, y, .012), (.026, .026, .012), DARK))
            lines.append(_detail((x, y, .39), (.015, .015, .017), DARK))
        lines.append(_detail((x, -.144, .414), (.01, .335, .010), STEEL))
    lines.extend([
        '<body name="bridge" gravcomp="1"><joint name="y" type="slide" axis="0 1 0"/>',
        '<inertial pos="0 0 .414" mass=".25" diaginertia=".01 .01 .01"/>',
        _detail((0, 0, .415), (.301, .015, .013), LIGHT),
        _detail((0, -.015, .415), (.3, .001, .005), STEEL),
        '<body name="carriage" gravcomp="1"><joint name="x" type="slide" axis="1 0 0"/>',
        '<inertial pos="0 0 .415" mass=".18" diaginertia=".001 .001 .001"/>',
        _detail((0, 0, .415), (.046, .033, .022), DARK),
        _detail((0, 0, .438), (.026, .020, .003), MINT),
        _detail((0, 0, .352), (.012, .012, .048), STEEL),
        '<body name="wrist" gravcomp="1"><joint name="z" type="slide" axis="0 0 1"/>',
        f'<geom name="palm" type="box" pos="0 0 .079" size=".032 .066 .016" mass=".21" rgba="{DARK}"/>',
        _detail((0, -.066, .08), (.021, .001, .003), MINT),
        _detail((0, 0, .183), (.009, .009, .09), LIGHT),
    ])
    for side, sign in (("left", -1), ("right", 1)):
        lines.extend([
            f'<body name="{side}" gravcomp="1"><joint name="{side}" type="slide" axis="0 {sign} 0"/>',
            f'<geom name="finger_{side}" type="box" pos="0 {sign*.005} .022" size=".022 .005 .040" '
            f'mass=".045" friction="1.75 .006 .0004" rgba="{RUBBER}"/>',
            _detail((0, sign * .009, .033), (.020, .003, .032), LIGHT),
            _detail((0, sign * .011, .009), (.019, .002, .003), STEEL),
            "</body>",
        ])
    return "".join(lines) + "</body></body></body>"


def make_xml(layout: dict) -> str:
    """No equality constraints, scripted body positions, mocap bodies or hidden attachments."""
    parts = layout["parts"]
    cx = np.mean([p[2] for p in parts.values()])
    goal = cx + layout["target"]
    marker = _detail((goal, 0, .0003), (.008, .165, .0003), MINT)
    marker += _detail((goal, -.171, .0004), (.025, .0004), DARK, "cylinder")
    marker += _detail((goal, -.171, .0009), (.016, .0004), MINT, "cylinder")
    marker += _detail((goal, -.171, .0014), (.009, .0004), DARK, "cylinder")
    motors = "".join(f'<motor name="drive{i}" joint="axle{i}" ctrlrange="-.022 .022"/>' for i in range(4))
    return f"""<mujoco model="RoboHatchery">
      <compiler angle="degree" autolimits="true"/>
      <option timestep=".002" integrator="implicitfast" cone="elliptic" impratio="5" iterations="30"/>
      <visual>
        <global offwidth="1440" offheight="1080"/>
        <quality shadowsize="2048" offsamples="4"/>
        <map znear=".005" zfar="12"/>
        <headlight ambient=".44 .45 .47" diffuse=".52 .53 .55" specular=".18 .18 .18"/>
        <rgba haze=".82 .89 .95 1"/>
      </visual>
      <asset>
        <texture name="floor" type="2d" builtin="checker" width="512" height="512"
                 rgb1=".74 .80 .85" rgb2=".77 .83 .88"/>
        <material name="floor" texture="floor" texrepeat="5 5" texuniform="true" specular=".07"/>
      </asset>
      <default>
        <geom friction="1.1 .005 .0002" solref=".006 1" solimp=".95 .99 .001"/>
      </default>
      <worldbody>
        <light directional="true" pos=".2 -.5 1.8" dir="-.3 .3 -1" diffuse=".49 .47 .45" specular=".1 .1 .1"/>
        <geom name="floor" type="plane" size="0 0 .02" material="floor"/>
        {marker}
        {_gantry()}
        {_rover(parts)}
        {''.join(_part(k, v) for k, v in parts.items())}
      </worldbody>
      <actuator>
        <position joint="x" kp="1750" kv="59" ctrlrange="-.25 .25"/>
        <position joint="y" kp="2250" kv="79" ctrlrange="-.43 .135"/>
        <position joint="z" kp="2300" kv="52" ctrlrange=".032 .255"/>
        <position joint="left" kp="850" kv="9" ctrlrange=".015 .06"/>
        <position joint="right" kp="850" kv="9" ctrlrange=".015 .06"/>
        {motors}
      </actuator>
    </mujoco>"""

