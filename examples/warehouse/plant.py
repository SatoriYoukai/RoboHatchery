"""Build the compact RoboHatchery transfer cell, in metres and radians.

All assets are relative to the warehouse example directory. Decorative details
belong to group 2. The plane, rack and loaded pallet use contact group 0.
"""

from math import pi
from xml.etree import ElementTree as ET

COLORS = {
    "hull": "214864",
    "pipe": "326e80",
    "ink": "1b2d38",
    "stripe": "f5b82f",
    "rail": "eb662a",
    "bright": "d7e3e5",
    "steel": "879da7",
    "silver": "b4c4c8",
    "wall": "a8b7bd",
    "wood": "b5895c",
    "pine": "dbb580",
    "card": "bd834f",
    "kraft": "d49d61",
    "sand": "e5bb84",
    "tape": "ecc98f",
    "strap": "27434d",
    "rubber": "223039",
    "led": "7bedbd",
    "lamp": "e8ffff",
    "red": "d44029",
    "shale": "415664",
}


def vec(values):
    return " ".join(f"{v:.7g}" for v in values)


def materials(asset):
    for name, color in COLORS.items():
        rgb = [int(color[i : i + 2], 16) / 255 for i in (0, 2, 4)]
        shiny = name in ("steel", "silver", "pipe", "bright")
        emit = name in ("led", "lamp")
        ET.SubElement(
            asset,
            "material",
            name=f"plant_{name}",
            rgba=vec(rgb + [1]),
            specular=".53" if shiny else ".12",
            shininess=".46",
            emission=".58" if emit else "0",
        )
    for name in ("floor", "label", "shipment", "metal", "dock", "load", "drop"):
        tag = f"plant_{name}"
        ET.SubElement(asset, "texture", name=tag, type="2d", file=f"assets/{tag}.png")
        ET.SubElement(
            asset,
            "material",
            name=tag,
            texture=tag,
            specular=".14" if name == "floor" else ".04",
            shininess=".36",
        )


class Plant:
    def __init__(self):
        self.root = ET.Element("mujoco")
        materials(ET.SubElement(self.root, "asset"))
        self.world = ET.SubElement(self.root, "worldbody")
        self.prefix = None

    def geom(self, mat, xyz, size, kind="box", rotation=None, solid=None, **opts):
        if solid:
            opts.update(name=solid, group="0", contype="1", conaffinity="1")
        else:
            opts.update(group="2", contype="0", conaffinity="0")
            if self.prefix:
                opts["name"] = f"{self.prefix}_detail_{len(self.world)}"
        if rotation:
            opts["euler"] = vec(rotation)
        ET.SubElement(
            self.world, "geom", type=kind, material=f"plant_{mat}", pos=vec(xyz), size=vec(size), **opts
        )

    def box(self, mat, x, y, z, w, d, h, rotation=None, solid=None):
        self.geom(mat, (x, y, z), (w / 2, d / 2, h / 2), rotation=rotation, solid=solid)

    def pin(self, mat, x, y, z, r, length, rotation=None):
        self.geom(mat, (x, y, z), (r, length / 2), "cylinder", rotation=rotation)

    def panel(self, mat, x, y, z, w, h, rear=False):
        self.box(mat, x, y, z, w, h, 0.002, (pi / 2, pi if rear else 0, 0))

    def carton(self, x, y, base, w, d, h, mat="kraft", label=True):
        self.box(mat, x, y, base + h / 2, w, d, h)
        self.box("tape", x, y, base + h, w * 0.135, d + 0.001, 0.002)
        self.box("tape", x, y - d / 2, base + h * 0.92, w * 0.135, 0.002, h * 0.16)
        if label:
            size = min(h * 0.72, w * 0.42)
            self.panel("label", x - w * 0.2, y - d / 2 - 0.0015, base + h * 0.53, size, size * 0.625)

    def cell(self, blocked):
        self.geom("floor", (0, 0, 0), (4, 3, 0.1), "plane", solid="floor", friction=".9 .005 .0001")
        ET.SubElement(
            self.world,
            "light",
            name="plant_key",
            pos="1 -2 4",
            dir="-.32 .46 -1",
            type="directional",
            diffuse=".62 .59 .53",
            specular=".29 .29 .28",
            castshadow="true",
        )
        ET.SubElement(
            self.world,
            "light",
            name="plant_fill",
            pos="-2 1.8 2.5",
            dir=".65 -.45 -1",
            type="directional",
            diffuse=".24 .29 .32",
            specular=".14 .16 .18",
            castshadow="false",
        )
        self.prefix = "rack"
        for side in (-1, 1):
            suffix = "north" if side > 0 else "south"
            self.box("hull", 0, 0.225 * side, 0.295, 1.98, 0.021, 0.51, solid="rack_" + suffix)
            self.panel("metal", 0, 0.2365 * side, 0.287, 1.95, 0.477, side > 0)
            for z in (0.064, 0.53):
                self.box("rail", 0, side * 0.227, z, 1.99, 0.023, 0.038)
                self.box("stripe", 0, side * 0.239, z + 0.009, 1.95, 0.0015, 0.009)
            for x in (-0.976, -0.49, 0.49, 0.976):
                self.box("hull", x, side * 0.215, 0.275, 0.044, 0.047, 0.55)
                self.box("steel", x, side * 0.2385, 0.278, 0.014, 0.0015, 0.42)
                for z in (0.102, 0.475):
                    self.pin("silver", x, side * 0.2395, z, 0.006, 0.001, (pi / 2, 0, 0))
            for end in (-1, 1):
                self.box(
                    "rubber",
                    end * 0.956,
                    0.195 * side,
                    0.022,
                    0.084,
                    0.084,
                    0.044,
                    solid=f"rack_foot_{suffix}_{end}",
                )
        for s in (-1, 1):
            self.box("hull", s * 0.983, 0, 0.295, 0.032, 0.43, 0.51, solid=f"rack_end_{s}")
            for z in (0.066, 0.527):
                self.box("rail", s * 0.991, 0, z, 0.018, 0.426, 0.04)
        self.box("steel", 0, 0, 0.074, 1.94, 0.43, 0.035, solid="rack_deck")
        for k in range(6):
            x = (k - 2.5) * 0.318
            self.carton(x, 0, 0.092, 0.306, 0.394, 0.394, ["card", "sand", "kraft"][k % 3], False)
            self.box("label", x + 0.062, -0.075, 0.487, 0.104, 0.065, 0.001)
        if blocked:
            self.prefix = "pallet"
            self.obstacle(blocked * 0.7)
        self.prefix = None

    def obstacle(self, y):
        for i, offset in enumerate((-0.2, 0, 0.2)):
            self.box("wood", 0, y + offset, 0.033, 0.378, 0.08, 0.066, solid=f"pallet_runner_{i}")
            for s in (-1, 1):
                self.pin("ink", s * 0.189, y + offset, 0.037, 0.006, 0.001, (0, pi / 2, 0))
        for k in range(7):
            self.box("pine", (k - 3) * 0.055, y, 0.074, 0.05, 0.48, 0.016, solid=f"pallet_board_{k}")
        self.box("kraft", 0, y, 0.22, 0.368, 0.453, 0.276, solid="pallet_cargo")
        for s in (-1, 1):
            self.geom(
                "shipment", (s * 0.1845, y, 0.22), (0.2265, 0.138, 0.0005), xyaxes=f"0 {s} 0 0 0 1"
            )
            self.box("strap", 0, y + s * 0.18, 0.359, 0.369, 0.018, 0.0015)
        self.box("tape", 0, y, 0.3585, 0.066, 0.453, 0.001, solid="pallet_tape")
        self.box("ink", 0, y, 0.3595, 0.002, 0.447, 0.001, solid="pallet_seam")
        for s in (-1, 1):
            self.panel("label", 0, y + s * 0.228, 0.213, 0.175, 0.11, s > 0)
            self.box("strap", s * 0.132, y, 0.22, 0.016, 0.46, 0.28, solid=f"pallet_strap_{s}")
            self.box("stripe", 0, y + s * 0.229, 0.316, 0.184, 0.002, 0.031)
            for i in range(-3, 4):
                self.box("rubber", i * 0.025, y + s * 0.230, 0.316, 0.012, 0.001, 0.031, (0, 0.38, 0))

    def conveyor(self, s):
        # Loading gates with individually sleeved rollers and a stack light.
        x = s * 2.36
        for j in (-1, 1):
            y = j * 0.262
            self.box("hull", x, y, 0.285, 1.02, 0.048, 0.134)
            self.box("rail", x, y + j * 0.025, 0.309, 0.987, 0.009, 0.028)
            for dx in [-0.42, 0.42]:
                self.box("steel", x + dx, y, 0.122, 0.058, 0.054, 0.244)
                self.box("rubber", x + dx, y, 0.018, 0.078, 0.086, 0.036)
                self.pin("silver", x + dx, y + j * 0.028, 0.265, 0.013, 0.009, (pi / 2, 0, 0))
            self.box("shale", x, y, 0.096, 0.83, 0.031, 0.036)
        for i in range(16):
            u = x + (i - 7.5) * 0.063
            self.pin("silver", u, 0, 0.33, 0.029, 0.489, (pi / 2, 0, 0))
            self.pin("ink", u, -0.287, 0.328, 0.009, 0.007, (pi / 2, 0, 0))
        self.box("rubber", x, 0, 0.284, 0.994, 0.46, 0.034)
        self.box("bright", x, 0.345, 0.185, 0.52, 0.109, 0.37)
        self.box("pipe", x, 0.344, 0.512, 0.052, 0.052, 0.286)
        self.box("ink", x, 0.34, 0.693, 0.536, 0.048, 0.154)
        self.panel("load" if s < 0 else "drop", x, 0.315, 0.693, 0.509, 0.128)
        self.box("steel", x - 0.267, 0.333, 0.336, 0.089, 0.048, 0.038)
        self.pin("steel", x - 0.30, 0.33, 0.463, 0.017, 0.235)
        for i, part in enumerate(("ink", "led", "stripe", "red", "ink")):
            self.pin(part, x - 0.30, 0.33, 0.59 + 0.043 * i, 0.029, 0.041)
        # Operator panel and front guard.
        self.box("steel", x, -0.329, 0.21, 0.302, 0.089, 0.186)
        self.box("ink", x - 0.04, -0.377, 0.214, 0.171, 0.014, 0.121)
        self.box("pipe", x - 0.04, -0.385, 0.215, 0.145, 0.006, 0.092)
        for j in range(4):
            self.box(
                "led", x - 0.068 + j * 0.011, -0.389, 0.24 - j * 0.015, 0.061 + j * 0.006, 0.002, 0.006
            )
        for mat, r, y in (("stripe", 0.037, -0.38), ("red", 0.021, -0.403)):
            self.pin(mat, x + 0.091, y, 0.219, r, 0.031, (pi / 2, 0, 0))
        if s < 0:
            for dx in (-0.224, 0.176):
                self.carton(x + dx, 0, 0.36, 0.34, 0.399, 0.249, "sand" if dx > 0 else "card")
        self.guard(x, -0.58, 0.91)

    def guard(self, x, y, w):
        for u in (x - w / 2, x + w / 2):
            self.pin("shale", u, y, 0.013, 0.069, 0.026)
            self.pin("stripe", u, y, 0.154, 0.035, 0.293)
            self.pin("rubber", u, y, 0.212, 0.036, 0.065)
            self.geom("stripe", (u, y, 0.302), (0.035,), "sphere")
        for z in (0.119, 0.302):
            self.pin("stripe", x, y, z, 0.022, w, (0, pi / 2, 0))
            for i in range(-2, 3):
                self.pin("rubber", x + i * w * 0.18, y, z, 0.0225, 0.052, (0, pi / 2, 0))

    def storage(self, left, n):
        # Adjustable pallet beams, upright feet and diagonal cross braces.
        y, pitch = 1.885, 0.95
        width = n * pitch
        center = left + width / 2
        for i in range(n + 1):
            u = left + i * pitch
            for v in (y - 0.259, y + 0.259):
                self.box("hull", u, v, 0.892, 0.051, 0.059, 1.784)
                self.box("ink", u, v, 0.022, 0.133, 0.118, 0.044)
                self.box("stripe", u, v, 0.135, 0.072, 0.077, 0.18)
                self.box("rubber", u, v, 0.146, 0.075, 0.079, 0.043)
            for j in range(3):
                self.box(
                    "steel", u, y, 0.347 + j * 0.526, 0.023, 0.709, 0.029, (pi / 4 * (-1) ** j, 0, 0)
                )
        for level in range(3):
            z = 0.125 + level * 0.544
            for s in [-1, 1]:
                self.box("rail", center, y + s * 0.263, z, width + 0.036, 0.061, 0.073)
                self.box("stripe", center, y + s * 0.295, z + 0.023, width + 0.036, 0.005, 0.009)
            self.box("steel", center, y, z + 0.015, width, 0.465, 0.032)
            for i in range(n):
                x = left + (i + 0.5) * pitch
                self.panel("label", x, y - 0.297, z, 0.087, 0.054)
                self.box("hull", x - 0.46, y - 0.3, z, 0.067, 0.012, 0.097)
                kind = (level * 7 + i * 3 + (2 if left > 0 else 0)) % 5
                if kind == 0:
                    # Reusable picking totes with moulded rims.
                    for j in (-1, 1):
                        a = x + j * 0.217
                        self.box("pipe", a, y, z + 0.197, 0.401, 0.423, 0.315)
                        self.box("hull", a, y, z + 0.355, 0.417, 0.441, 0.037)
                        self.box("ink", a, y - 0.212, z + 0.287, 0.121, 0.008, 0.033)
                        self.panel("label", a, y - 0.214, z + 0.157, 0.14, 0.083)
                        for dx in (-0.15, 0.15):
                            self.box("hull", a + dx, y - 0.214, z + 0.185, 0.017, 0.021, 0.28)
                elif kind == 1:
                    for j in [-1, 1]:
                        for k in range(2):
                            self.carton(
                                x + j * 0.217,
                                y,
                                z + 0.034 + k * 0.189,
                                0.402,
                                0.433,
                                0.187,
                                "sand" if k else "kraft",
                            )
                elif kind == 2:
                    for j in [-1, 0, 1]:
                        self.carton(x + j * 0.289, y, z + 0.034, 0.279, 0.399, 0.349, "card")
                else:
                    self.carton(
                        x,
                        y,
                        z + 0.034,
                        0.818,
                        0.428,
                        0.425 if kind == 3 else 0.311,
                        "kraft" if kind == 3 else "sand",
                    )
                    for j in (-1, 1):
                        h = 0.425 if kind == 3 else 0.311
                        self.box("strap", x + j * 0.297, y, z + 0.036 + h / 2, 0.023, 0.432, h + 0.004)

    def building(self):
        # Set the far elevations back to leave room for the camera boom.
        self.box("wall", 4.37, -0.52, 1.94, 0.08, 6.4, 3.88)
        self.box("wall", 0, -3.79, 1.94, 8.92, 0.08, 3.88)
        self.box("shale", 4.32, -0.52, 0.322, 0.04, 6.4, 0.644)
        self.box("shale", 0, -3.74, 0.322, 8.92, 0.04, 0.644)
        for i in range(13):
            self.box("steel", 4.29, -3.6 + i * 0.52, 1.94, 0.042, 0.048, 3.88)
        for i in range(17):
            self.box("steel", -4 + i * 0.52, -3.71, 1.94, 0.048, 0.042, 3.88)
        for z in (0.72, 2.48):
            self.box("pipe", 4.25, -0.52, z, 0.067, 6.4, 0.113)
            self.box("pipe", 0, -3.68, z, 8.92, 0.067, 0.113)
        for i in (-1, 0, 1):
            self.box("hull", 4.23, -0.52 + i * 1.93, 1.71, 0.09, 1.548, 0.632)
            self.box("lamp", 4.17, -0.52 + i * 1.93, 1.71, 0.052, 1.49, 0.57)
            for j in (-1, 0, 1):
                self.box("steel", 4.138, -0.52 + i * 1.93 + j * 0.376, 1.71, 0.021, 0.029, 0.57)
        self.box("steel", 0, 0, -0.086, 9.9, 8, 0.16)
        self.box("wall", 0, 2.56, 1.7, 8.94, 0.11, 3.4)
        self.box("wall", -3.63, -0.66, 1.7, 0.09, 6.37, 3.4)
        self.box("shale", 0, 2.485, 0.31, 8, 0.041, 0.62)
        self.box("shale", -3.571, -0.66, 0.31, 0.041, 6.37, 0.62)
        for i in range(20):
            self.box("silver", -3.55 + i * 0.39, 2.495, 2.08, 0.019, 0.026, 2.64)
        for i in range(14):
            self.box("silver", -3.58, -2.88 + i * 0.39, 2.08, 0.026, 0.019, 2.64)
        for y in (-2.69, -1.14, 0.41, 1.96):
            self.box("hull", -3.51, y, 1.7, 0.165, 0.136, 3.4)
            self.box("shale", -3.5, y, 0.25, 0.191, 0.187, 0.5)
            self.box("stripe", -3.49, y, 0.41, 0.206, 0.194, 0.091)
        for z in (1.82, 2.31):
            self.pin("shale", -3.46, -0.201, z, 0.034, 5.42, (pi / 2, 0, 0))
            for y in range(-2, 3):
                self.pin("steel", -3.46, y, z, 0.048, 0.08, (pi / 2, 0, 0))
        for z in (2.45, 2.57):
            self.pin("red", 0, 2.395, z, 0.039, 7.94, (0, pi / 2, 0))
            for i in range(-3, 4):
                self.pin("steel", i, 2.395, z, 0.05, 0.062, (0, pi / 2, 0))
        # Dock door, rubber seals, guide rails, safety light and a bumper.
        x = 1.382
        self.box("ink", x, 2.415, 0.94, 1.586, 0.116, 1.88)
        for i in range(19):
            self.box("silver", x, 2.343, 0.056 + i * 0.093, 1.409, 0.074, 0.087)
        for i in (-1, 0, 1):
            self.box("shale", x + i * 0.424, 2.295, 1.07, 0.352, 0.046, 0.192)
            self.box("pipe", x + i * 0.424, 2.269, 1.07, 0.314, 0.008, 0.151)
            self.box("steel", x + i * 0.424, 2.26, 1.126, 0.301, 0.005, 0.016)
        for s in (-1, 1):
            u = x + s * 0.747
            self.box("hull", u, 2.297, 0.934, 0.121, 0.133, 1.868)
            self.box("stripe", u, 2.225, 0.736, 0.057, 0.019, 1.412)
            self.box("ink", u, 2.13, 0.183, 0.106, 0.141, 0.365)
            self.pin("ink", u, 1.718, 0.021, 0.096, 0.042)
            self.pin("stripe", u, 1.718, 0.21, 0.055, 0.42)
            for z in (0.173, 0.343):
                self.pin("rubber", u, 1.718, z, 0.056, 0.053)
            self.pin("shale", u, 1.718, 0.429, 0.053, 0.02)
        self.box("hull", x, 2.295, 1.858, 1.659, 0.235, 0.212)
        self.panel("dock", x, 2.171, 1.858, 0.763, 0.19)
        self.box("lamp", x, 2.198, 1.738, 1.325, 0.067, 0.026)
        self.box("ink", x, 2.213, 0.037, 1.377, 0.083, 0.069)
        self.box("stripe", x, 2.163, 0.041, 1.366, 0.021, 0.037)
        for i in range(-9, 10):
            self.box("ink", x + 0.07 * i, 2.149, 0.041, 0.029, 0.008, 0.043, (0, 0.44, 0))
        for u in (-2.27, -0.438, 1.393, 3.224):
            for dx in (-0.54, 0.54):
                self.pin("steel", u + dx, 2.103, 2.868, 0.015, 1.06)
                self.box("steel", u + dx, 2.274, 3.313, 0.054, 0.436, 0.062)
            self.box("shale", u, 2.103, 2.336, 1.506, 0.194, 0.087)
            for v in (2.063, 2.143):
                self.pin("lamp", u, v, 2.29, 0.026, 1.426, (0, pi / 2, 0))
        # Electrical cabinet and conduit opposite the loading conveyor.
        self.box("shale", -3.464, -1.913, 0.871, 0.189, 1.04, 1.118)
        for j in (-1, 1):
            y = -1.913 + j * 0.253
            self.box("bright", -3.352, y, 0.871, 0.042, 0.493, 1.08)
            self.box("ink", -3.321, y - j * 0.18, 0.916, 0.027, 0.026, 0.142)
            for i in range(8):
                self.box("steel", -3.326, y, 0.446 + i * 0.026, 0.012, 0.322, 0.012)
            self.pin("steel", -3.431, y, 1.615, 0.026, 0.383)
        self.box("stripe", -3.317, -2.166, 1.217, 0.019, 0.27, 0.14)
        self.box("ink", -3.291, -2.166, 1.217, 0.04, 0.127, 0.021)


def build(blocked: int = 1) -> str:
    """Generate the north (+1), south (-1) or clear (0) case."""
    if blocked not in (-1, 0, 1):
        raise ValueError("blocked must be -1, 0 or 1")
    plant = Plant()
    plant.cell(blocked)
    plant.building()
    plant.storage(-3.29, 4)
    plant.storage(2.26, 1)
    for side in [-1, 1]:
        plant.conveyor(side)
    return ET.tostring(plant.root, encoding="unicode")
