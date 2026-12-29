# SPDX-License-Identifier: MIT
"""Render-only fittings for the transfer cell, in metres.

Keep this module with render.py. After the stock plant and area lights have
been built, just before cam = link(...), call

    from runpy import run_path
    run_path(str(ROOT / "warehouse_art.py"))["decorate"](panel, area, geom, mats, mat, link)

If kept in the sibling art/ directory use ROOT.parent / "art" / "warehouse_art.py".
No textures or external fonts. Preserve the project's LICENSE and the original
CF2_LICENSE and CF2_SOURCE.txt alongside the replay assets when packaging.
"""

from math import atan2, cos, hypot, sin, sqrt


def decorate(panel, area, geom, mats, mat, link):
    """Add static perimeter fittings once. No changes to existing objects or lights."""
    import bpy

    # Satin aluminium sheet, smoked observation glass and baked blue-grey enamel.
    for key, rgb, metallic, roughness in (
        ("plant_folded", (0.56, 0.63, 0.66), 0.53, 0.39),
        ("plant_smoked", (0.14, 0.25, 0.30), 0.27, 0.16),
        ("plant_slate", (0.23, 0.34, 0.39), 0.15, 0.41),
    ):
        material = mat(key, rgb)
        bsdf = material.node_tree.nodes.get("Principled BSDF").inputs
        bsdf["Metallic"].default_value = metallic
        bsdf["Roughness"].default_value = roughness
        mats[key] = material

    built = []
    q = sqrt(0.5)
    # Local text X follows wall reading direction and local Y is world up.
    face = {
        "N": (q, q, 0, 0),
        "W": (0.5, 0.5, 0.5, 0.5),
        "E": (0.5, 0.5, -0.5, -0.5),
        "S": (0, 0, q, q),
    }

    def box(key, x, y, z, w, d, h, tilt=0.0):
        ob = panel("plant_" + key, (x, y, z), (w, d, h))
        if tilt:
            ob.rotation_quaternion = (cos(tilt / 2), 0, sin(tilt / 2), 0)
        built.append(ob)

    def pipe(key, x, y, z, radius, length):
        built.append(
            geom(
                "Service line",
                "cylinder",
                "plant_" + key,
                (radius, length / 2, 0),
                (x, y, z),
                None,
                (q, q, 0, 0),
            )
        )

    def label(side, text, xyz, size, key="bright"):
        data = bpy.data.curves.new("Mark " + text, "FONT")
        data.body = text
        data.align_x = "CENTER"
        data.align_y = "CENTER"
        data.size = size
        data.space_character = 1.06
        data.resolution_u = 5
        data.materials.append(mats["plant_" + key])
        ob = link(data, "Mark " + text, None, xyz)
        ob.rotation_quaternion = face[side]
        built.append(ob)

    # North. Four air-return cassettes above the existing red mains, behind
    # the existing light hangers. Angled blades catch the overhead reflections.
    for x in (-2.27, -0.438, 1.393, 3.224):
        box("slate", x, 2.439, 2.936, 1.535, 0.086, 0.482)
        box("ink", x, 2.390, 2.936, 1.468, 0.017, 0.417)
        for i in range(6):
            box("folded", x, 2.362, 2.768 + 0.067 * i, 1.440, 0.063, 0.015)
            built[-1].rotation_quaternion = (cos(0.26), sin(0.26), 0, 0)
        for dx in (-0.475, 0.475):
            box("steel", x + dx, 2.328, 2.936, 0.019, 0.027, 0.431)

    # These tags align with the three surviving north storage bays and the
    # single east bay. The fourth position is the parts trolley staging recess.
    for x, code in (
        (-2.815, "N 01"),
        (-1.865, "N 02"),
        (-0.915, "N 03"),
        (2.735, "N 05"),
    ):
        box("hull", x, 2.436, 2.028, 0.870, 0.092, 0.268)
        box("ink", x, 2.385, 2.028, 0.807, 0.017, 0.209)
        box("stripe", x - 0.354, 2.374, 2.028, 0.018, 0.006, 0.146)
        label("N", code, (x, 2.374, 2.028), 0.176)
        for dx in (-0.416, 0.416):
            box("silver", x + dx, 2.388, 2.028, 0.014, 0.011, 0.034)

    # Identify the new shutter above its header, centred on the opening.
    # Leave the original roll door, guide rails and trolley path unchanged.
    x = -0.045
    box("hull", x, 2.430, 2.029, 0.834, 0.104, 0.268)
    box("ink", x, 2.361, 2.029, 0.789, 0.040, 0.212)
    label("N", "N 04", (x - 0.218, 2.338, 2.029), 0.121)
    label("N", "PARTS", (x + 0.156, 2.338, 2.029), 0.103, "stripe")
    box("steel", x - 0.020, 2.336, 2.029, 0.008, 0.012, 0.135)

    # West. Smoked observation glazing between the original steel posts.
    # Opaque glass backing keeps the original solid wall and all shadows.
    for y in (-0.365, 1.185):
        box("shale", -3.512, y, 1.223, 0.110, 1.365, 0.858)
        box("ink", -3.447, y, 1.223, 0.027, 1.300, 0.801)
        box("smoked", -3.430, y, 1.223, 0.014, 1.255, 0.766)
        for dy in (-0.632, -0.204, 0.204, 0.632):
            box("steel", -3.410, y + dy, 1.223, 0.039, 0.025, 0.792)
        for z in (0.832, 1.461, 1.612):
            box("folded", -3.401, y, z, 0.032, 1.306, 0.023)
        box("silver", -3.397, y, 0.790, 0.133, 1.400, 0.024)
        box("slate", -3.416, y, 1.088, 0.015, 1.240, 0.047)
    # Plate sits in the gap between the original two service lines.
    box("ink", -3.512, -0.365, 2.065, 0.110, 1.347, 0.333)
    box("slate", -3.443, -0.365, 2.065, 0.033, 1.309, 0.290)
    label("W", "A-07", (-3.423, -0.727, 2.065), 0.209)
    box("stripe", -3.422, -0.426, 2.065, 0.012, 0.015, 0.186)
    label("W", "TRANSFER", (-3.423, -0.077, 2.116), 0.096)
    label("W", "CELL", (-3.423, -0.077, 2.003), 0.096)

    # East. Leave the original luminous apertures, mullions and lights clear.
    for y in (-2.45, -0.52, 1.41):
        for dz in (-0.309, 0.309):
            box("folded", 4.151, y, 1.710 + dz, 0.068, 1.611, 0.039)
        for dy in (-0.776, 0.776):
            box("slate", 4.156, y + dy, 1.710, 0.058, 0.040, 0.587)
        box("steel", 4.194, y, 2.111, 0.051, 1.596, 0.047)
        for dy in (-0.770, 0.770):
            box("steel", 4.254, y + dy, 2.111, 0.152, 0.036, 0.079)

    # Cable trunk and vented electrical enclosure below the central window.
    for z in (0.893, 0.970):
        pipe("steel", 4.215, -0.520, z, 0.020, 5.937)
        for y in (-3.232, -2.337, -1.442, 0.402, 1.297, 2.192):
            pipe("ink", 4.215, y, z, 0.026, 0.048)
    for y in (-3.232, -2.337, -1.442, 0.402, 1.297, 2.192):
        box("shale", 4.275, y, 0.932, 0.110, 0.042, 0.190)
    box("shale", 4.1865, -0.520, 1.073, 0.165, 1.268, 0.520)
    for y in (-0.829, -0.211):
        box("folded", 4.091, y, 1.073, 0.037, 0.600, 0.481)
        for k in range(5):
            box("shale", 4.069, y, 0.889 + k * 0.027, 0.011, 0.342, 0.013)
        box(
            "ink",
            4.055,
            y + (0.252 if y < -0.52 else -0.252),
            1.111,
            0.043,
            0.026,
            0.143,
        )
    box("ink", 4.066, -0.211, 1.209, 0.018, 0.367, 0.102)
    label("E", "DB 02", (4.054, -0.211, 1.209), 0.080)

    # Folded rectangular HVAC runs, bolted flange rings and wall brackets.
    # Keep the service runs at the perimeter outside the camera travel volume.
    length = 5.460
    for x, wall, y, width in (
        (-3.295, -3.554, -0.350, 0.226),
        (4.031, 4.299, -0.470, 0.283),
    ):
        box("folded", x, y, 2.884, width, length, 0.330)
        for k in range(8):
            u = y + length * (k / 7 - 0.5)
            box("steel", x, u, 2.884, width + 0.024, 0.033, 0.352)
            if k % 2 == 0:
                box("shale", x + (wall - x) * 0.28, u, 2.677, 0.424, 0.064, 0.065)
                box("slate", wall, u, 2.882, 0.062, 0.084, 0.493)
        for dx in (-width * 0.4, width * 0.4):
            box("silver", x + dx, y, 2.717, 0.012, length - 0.020, 0.012)

    # South roof truss. Bottom chord is outside the lamp rows and backed by
    # the wall, keeping all overhead camera and aircraft sightlines clear.
    a, b, y = -3.320, 3.920, -3.377
    pitch = (b - a) / 16
    for z in (2.674, 3.182):
        box("hull", (a + b) / 2, y, z, b - a + 0.078, 0.094, 0.089)
    for i in range(16):
        box(
            "slate",
            a + (i + 0.5) * pitch,
            y,
            2.928,
            hypot(pitch, 0.502) - 0.054,
            0.061,
            0.046,
            (-1) ** (i + 1) * atan2(0.502, pitch),
        )
    for i in range(0, 17, 4):
        x = a + i * pitch
        box("hull", x, y, 2.928, 0.063, 0.122, 0.565)
        box("folded", x, y, 3.316, 0.041, 0.039, 0.310)
        box("shale", x, -3.532, 2.674, 0.091, 0.325, 0.054)
        box("steel", x, -3.7175, 2.674, 0.148, 0.065, 0.224)

    return tuple(built)
