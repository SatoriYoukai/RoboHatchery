"""Cycles replay. The route logs use 50 Hz and the stress logs use 500 Hz."""

import argparse
import bisect
import json
import math
import sys
import time
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix
from mathutils import Quaternion as Q
from mathutils import Vector as V

WORK = Path.cwd()
ROOT = WORK / "package"
P = argparse.ArgumentParser()
for name, typ, val in [
    ("device", str, "OPTIX"),
    ("start", int, 0),
    ("end", int, None),
    ("samples", int, None),
    ("width", int, None),
    ("out", str, None),
    ("pick", str, ""),
    ("denoise", str, "OPENIMAGEDENOISE"),
    ("exposure", float, 0),
    ("shutter", float, 0.33),
]:
    P.add_argument("--" + name, type=typ, default=val)
P.add_argument(
    "--case",
    choices=("main", "cover", "normal", "slip", "delay", "delay20"),
    default="main",
)
a = P.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
stress = a.case not in ("main", "cover")
a.width = a.width or (960 if stress else 1920)
a.end = a.end if a.end is not None else (132 if stress else 480)
a.samples = a.samples or (64 if a.case == "cover" else 20)
out = Path(a.out or ("final" if a.case == "main" else a.case)).resolve()
out.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.render.engine = "CYCLES"
if a.device != "CPU":
    p = bpy.context.preferences.addons["cycles"].preferences
    p.compute_device_type = a.device
    p.refresh_devices()
    for d in p.devices:
        d.use = d.type == a.device
    devices = [d.name for d in p.devices if d.use]
    if not devices:
        raise RuntimeError("No " + a.device + " device!")
    print("RENDER_DEVICE", a.device, devices, flush=True)
    s.cycles.device = "GPU"
s.render.resolution_x = a.width
s.render.resolution_y = round(a.width * (17 / 20 if stress else 9 / 16))
s.render.resolution_percentage = 100
s.render.fps = 24
s.render.use_persistent_data = True
s.render.image_settings.file_format = "PNG"
s.render.image_settings.compression = 16
s.render.image_settings.color_mode = "RGB"
s.render.use_motion_blur = bool(a.shutter)
s.render.motion_blur_shutter = a.shutter
s.render.use_compositing = False
s.cycles.samples = a.samples
s.cycles.use_adaptive_sampling = False
s.cycles.use_denoising = True
s.cycles.denoiser = a.denoise
s.cycles.denoising_use_gpu = True
s.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
s.cycles.denoising_prefilter = "FAST"
s.cycles.max_bounces = 4
s.cycles.diffuse_bounces = 2
s.cycles.glossy_bounces = 3
s.cycles.caustics_reflective = False
s.cycles.caustics_refractive = False
s.cycles.sample_clamp_indirect = 3
s.cycles.use_animated_seed = False
s.view_settings.view_transform = "AgX"
s.view_settings.look = "AgX - Medium High Contrast"
s.view_settings.exposure = a.exposure
s.world = bpy.data.worlds.new("Night skylight")
s.world.color = (0.045, 0.062, 0.09)
raw = json.loads((ROOT / "scene.json").read_text())


def link(data, name, parent=None, xyz=(0, 0, 0)):
    ob = bpy.data.objects.new(name, data)
    s.collection.objects.link(ob)
    ob.parent = parent
    ob.location = xyz
    ob.rotation_mode = "QUATERNION"
    return ob


def linear(rgb):
    return tuple(
        c / 12.92 if c < 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb
    ) + (1,)


def mat(key, rgb):
    m = bpy.data.materials.new(key)
    m.use_nodes = True
    m.cycles.emission_sampling = "NONE"
    n = m.node_tree.nodes
    connect = m.node_tree.links.new
    pr = n.get("Principled BSDF").inputs
    name = key.split("_")[-1]
    rgb = linear(rgb)
    pr["Base Color"].default_value = rgb
    pr["Roughness"].default_value = 0.46
    if key in ("polished_gold", "burnished_chrome", "polished_plastic") or name in (
        "steel",
        "silver",
        "alloy",
    ):
        pr["Metallic"].default_value = 0.84
        pr["Roughness"].default_value = (
            0.22 if name in ("alloy", "chrome", "gold") else 0.30
        )
    if name in ("rubber", "ink", "black"):
        pr["Roughness"].default_value = 0.60
    if name in (
        "hull",
        "pipe",
        "rail",
        "edge",
        "enamel",
        "amber",
        "yellow",
        "stripe",
        "shale",
    ) or key.startswith("tug_"):
        pr["Coat Weight"].default_value = 0.28
        pr["Coat Roughness"].default_value = 0.16
        if name not in ("rubber", "ink", "black"):
            pr["Roughness"].default_value = 0.31
    if name in ("lamp", "led", "cyan", "green", "ice") or key == "tug_red":
        pr["Emission Color"].default_value = rgb
        pr["Emission Strength"].default_value = {
            "lamp": 3.0,
            "led": 4.0,
            "ice": 16.0,
            "green": 4.0,
            "cyan": 6.0,
        }.get(name, 7.0)
    f = ROOT / (key + ".png")
    if f.exists():
        im = n.new("ShaderNodeTexImage")
        im.image = bpy.data.images.load(str(f))
        im.extension = "EXTEND"
        connect(im.outputs[0], pr["Base Color"])
    if name in ("floor", "sand", "card", "kraft", "pine", "wood", "rubber", "wall"):
        tex = n.new("ShaderNodeTexCoord")
        noise = n.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 68 if name == "floor" else 270
        noise.inputs["Detail"].default_value = 3
        connect(tex.outputs["Object"], noise.inputs["Vector"])
        bump = n.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.32
        bump.inputs["Distance"].default_value = 0.00015 if name == "floor" else 0.00013
        connect(noise.outputs["Fac"], bump.inputs["Height"])
        connect(bump.outputs[0], pr["Normal"])
        if name == "floor":
            rough = n.new("ShaderNodeMapRange")
            rough.inputs[3].default_value = 0.075
            rough.inputs[4].default_value = 0.38
            connect(noise.outputs["Fac"], rough.inputs[0])
            connect(rough.outputs[0], pr["Roughness"])
            multiply = n.new("ShaderNodeMixRGB")
            multiply.blend_type = "MULTIPLY"
            multiply.inputs[0].default_value = 1.0
            multiply.inputs[2].default_value = (0.28, 0.35, 0.41, 1)
            connect(im.outputs[0], multiply.inputs[1])
            connect(multiply.outputs[0], pr["Base Color"])
            pr["Coat Weight"].default_value = 0.35
            pr["Coat Roughness"].default_value = 0.175
        if name in ("sand", "kraft", "card"):
            pr["Roughness"].default_value = 0.75
    return m


mats = {k: mat(k, v) for k, v in raw["mats"].items()}
cache = {}


def geom(name, kind, key, size, xyz, parent=None, quat=(1, 0, 0, 0), model=None):
    dimensions = (kind, key, tuple(size), model)
    if dimensions not in cache:
        data = bpy.data.meshes.new(model or key)
        bm = bmesh.new()
        if kind == "mesh":
            verts, faces = raw["mesh"][model]
            data.from_pydata(verts, [], faces)
            bm.from_mesh(data)
            for face in bm.faces:
                face.smooth = True
            for e in bm.edges:
                e.smooth = e.is_manifold and e.calc_face_angle(3.14) < 0.45
        elif kind == "box" or kind == "plane":
            x, y, z = size
            if kind == "plane":
                pts = [
                    bm.verts.new((i * 5.0, j * 4.0, 0))
                    for i, j in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
                ]
                bm.faces.new(pts)
            else:
                bmesh.ops.create_cube(
                    bm, size=2, matrix=Matrix.Diagonal(V((x, y, z, 1.0)))
                )
            if (ROOT / (key + ".png")).exists():
                uv = bm.loops.layers.uv.new()
                for face in bm.faces:
                    for l in face.loops:
                        v = l.vert.co
                        l[uv].uv = (v.x / x * 0.5 + 0.5, v.y / y * 0.5 + 0.5)
            elif min(size) > 0.00075:
                width = min(
                    min(size) * 0.115, 0.0021 if key.startswith("plant_") else 0.00052
                )
                bmesh.ops.bevel(
                    bm,
                    geom=list(bm.edges),
                    offset=width,
                    segments=3,
                    affect="EDGES",
                    profile=0.50,
                )
        elif kind == "cylinder":
            r, h, _ = size
            bmesh.ops.create_cone(
                bm,
                cap_ends=True,
                cap_tris=False,
                segments=48,
                radius1=r,
                radius2=r,
                depth=h * 2,
            )
            for face in bm.faces:
                face.smooth = len(face.verts) == 4
        elif kind == "sphere":
            bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=size[0])
            for face in bm.faces:
                face.smooth = True
        else:
            raise ValueError(kind)
        bm.to_mesh(data)
        bm.free()
        data.materials.append(mats[key])
        cache[dimensions] = data
    ob = link(cache[dimensions], name or model or key, parent, xyz)
    ob.rotation_quaternion = quat
    return ob


bodies = [None]
for name, pos, parent in raw["bodies"][1:]:
    bodies.append(link(None, name or "Wheel", bodies[parent], pos))
rotors = []
for name, b, kind, key, mesh, xyz, quat, size in raw["geoms"]:
    if (
        a.case in ("delay", "delay20")
        and name.startswith("rack")
        and (
            xyz[1] < 0
            or key
            in {"plant_tape", "plant_label", "plant_sand", "plant_card", "plant_kraft"}
        )
    ):
        continue
    parent = bodies[b]
    if name.startswith("cf2_rotor"):
        x, y, rps = raw["rotors"][int(name[-1])]
        parent = link(None, name + "_shaft", parent, (x, y, 0))
        rotors.append((parent, rps))
        xyz = V(xyz) - parent.location
    geom(name, kind, key, size, xyz, parent, quat, mesh)


def panel(key, loc, dims):
    return geom("", "box", key, [x * 0.5 for x in dims], loc)


def area(loc, aim, dim, power, rgb, parent=None):
    light = bpy.data.lights.new("Strip", "AREA")
    light.energy = power
    light.color = rgb
    light.shape = "RECTANGLE"
    light.size, light.size_y = dim
    t = link(light, "Strip", parent, loc)
    t.rotation_quaternion = (V(aim) - V(loc)).to_track_quat("-Z", "Y")
    return t


cold = (0.38, 0.70, 1.0)
neutral = (0.88, 0.93, 1.0)
warm = (1.0, 0.56, 0.24)
panel("plant_shale", (0, 0, 3.50), (9, 8, 0.06))
for x in range(-3, 5):
    panel("plant_hull", (x, 0, 3.39), (0.12, 8, 0.16))
for y in (-2.8, -1.51, -0.25, 1.06):
    panel("plant_steel", (0, y, 3.3), (8, 0.044, 0.065))
for x in (-2.3, 0, 2.3):
    for y in (-2.2, 0.78):
        panel("plant_hull", (x, y, 2.94), (1.72, 0.28, 0.08))
        for dx in (-0.71, 0.71):
            panel("plant_steel", (x + dx, y, 3.16), (0.021, 0.021, 0.419))
        for dy in (-0.063, 0.063):
            panel("plant_lamp", (x, y + dy, 2.895), (1.59, 0.08, 0.013))
        area((x, y, 2.879), (x, y, 0), (1.59, 0.186), 9 if y < 0 else 19, cold)
for x in (-2.27, -0.438, 1.393, 3.224):
    area((x, 2.09, 2.25), (x, 1.73, 0), (1.42, 0.15), 8, cold)
for y in (-2.45, -0.52, 1.41):
    area((4.11, y, 1.71), (1, y, 0.3), (1.47, 0.57), 73, warm)
area((1.382, 2.18, 1.71), (1.382, 1.58, 0), (1.31, 0.07), 17, cold)
area((-2.78, 0.82, 1.78), (0, -0.7, 0.32), (0.96, 0.42), 34, cold)
area((1.23, -2.72, 1.91), (-0.28, -0.1, 0), (1.2, 0.38), 12, (1, 0.82, 0.59))
for j in [-1, 1]:
    area(
        (0.141, j * 0.054, 0.041),
        (0.4, j * 0.066, -0.049),
        (0.026, 0.007),
        0.13,
        (0.56, 0.9, 1),
        bodies[2],
    )
    area(
        (-0.141, j * 0.054, 0.041),
        (-0.3, j * 0.057, -0.029),
        (0.026, 0.007),
        0.032,
        (1, 0.044, 0.016),
        bodies[2],
    )
area((0.94, 0.52, 1.21), (-0.74, -0.81, 0.005), (0.85, 0.22), 46, (1, 0.76, 0.48))
area((-2.21, -0.065, 1.49), (-1.32, 0.49, 0.84), (0.3, 0.39), 9, (0.23, 0.76, 1.0))
area((-0.21, -0.322, 0.508), (0.1, -0.94, 0), (1.49, 0.09), 2.8, (0.35, 0.81, 1.0))
area((1.68, 0.65, 1.17), (0.15, -0.04, 0.12), (0.64, 0.2), 25, (0.93, 0.57, 0.25))
area((-0.27, -1.93, 0.49), (-0.2, -0.4, 0.018), (1.48, 0.25), 6, (0.58, 0.79, 1.0))
area((-1.43, 1.35, 0.82), (-1.7, -0.25, 0.10), (0.87, 0.39), 4, (0.75, 0.87, 1.0))
cam = link(bpy.data.cameras.new("Prime"), "Prime")
cam.data.clip_start = 0.004
cam.data.dof.use_dof = True
cam.data.dof.aperture_blades = 8
s.camera = cam
tracks = {
    k: json.loads((ROOT / (k + ".json")).read_text())["frames"]
    for k in ((a.case,) if stress else ("fresh", "local"))
}
clocks = {k: [f["t"] for f in fs] for k, fs in tracks.items()}
cuts = [
    (0, 60, "fresh", 0.32, 2.47),
    (60, 108, "local", 0.12, 4.88),
    (108, 156, "local", 4.88, 6.18),
    (156, 204, "local", 6.18, 12.93),
    (204, 252, "fresh", 2.47, 4.5),
    (252, 300, "fresh", 4.5, 8.6),
    (300, 360, "fresh", 8.6, 13.68),
    (360, 420, "fresh", 13.68, 19.88),
    (420, 480, "fresh", 19.88, 32.62),
]
if stress:
    cuts = (
        [(0, 60, a.case, 2.25, 3.62), (60, 132, a.case, 5.85, 6.192)]
        if a.case in ("delay", "delay20")
        else [(0, 132, a.case, 0.92, 1.742)]
    )


def seek(index, cut):
    f, e, k, start, end = cuts[cut]
    u = min(1.0, max(0.0, (index - f) / (e - f - 1)))
    t = start + (end - start) * u
    v = u * u * (3 - 2 * u)
    frames = tracks[k]
    j = min(len(frames) - 1, max(1, bisect.bisect_right(clocks[k], t)))
    a0, a1 = frames[j - 1], frames[j]
    p = (t - a0["t"]) / (a1["t"] - a0["t"])
    for ii, body in ((1, "cf2"), (2, "cart"), (5, "bin")):
        aa, bb = a0[body], a1[body]
        bodies[ii].location = V(aa[:3]).lerp(V(bb[:3]), p)
        bodies[ii].rotation_quaternion = Q(aa[3:]).slerp(Q(bb[3:]), p)
    for i in range(2):
        angle = a0["wheels"][i] * (1 - p) + a1["wheels"][i] * p
        bodies[3 + i].rotation_quaternion = Q((0, 1, 0), angle)
    for rotor, rps in rotors:
        rotor.rotation_quaternion = Q((0, 0, 1), math.tau * rps * t)
    d = bodies[1].location.copy()
    c = bodies[2].location.copy()

    def shot(eye, aim, mm, ap, focus):
        cam.location = eye
        cam.rotation_quaternion = (V(aim) - V(eye)).to_track_quat("-Z", "Y")
        cam.data.lens = mm
        cam.data.dof.aperture_fstop = ap
        cam.data.dof.focus_distance = (V(eye) - V(focus)).length

    if k in ("delay", "delay20"):
        if cut == 0:
            shot(
                d + V((0.134 - 0.22 * v, -0.306, 0.093)),
                d + V((0, 0, -0.008)),
                52,
                9,
                d,
            )
        else:
            shot(
                d + V((0.012, -0.397 + 0.11 * v, 0.095 - 0.045 * v)),
                d + V((0.012, 0, -0.023)),
                48,
                8,
                d,
            )
    elif stress:
        shot(
            (-1.013, -0.067 + 0.141 * v, 0.354 - 0.156 * v),
            (-1.438, 0.088 + 0.025 * v, 0.094),
            25.7,
            9,
            c,
        )
    elif cut == 0:
        shot(
            d + V((0.126 - 0.174 * v, -0.153 - 0.08 * v, 0.11 - 0.048 * v)),
            d + V((0.004, 0, -0.009)),
            37,
            12,
            d,
        )
    if not stress and cut == 1:
        shot(
            c + V((-0.56 + 0.22 * v, 0.72, 0.46 - 0.075 * v)),
            c + V((0.012, 0.028, 0.008)),
            50,
            5.6,
            c,
        )
    if cut == 2:
        shot(
            c + V((-0.44, 0.23, 0.21)),
            c + V((0.61, 0.0, 0.086)),
            32,
            8,
            V((-0.185, 0.70, 0.215)),
        )
    if cut == 3:
        shot(
            (-0.93 - v * 0.27, 0.03 - v * 0.54, 2.61),
            (-0.93 - v * 0.27, 0.43 - v * 0.54, 0),
            29,
            8,
            c,
        )
    if cut == 4:
        shot(
            d + V((-0.17 + 0.17 * v, -0.25 + 0.175 * v, 0.15 + 1.09 * v)),
            d + V((0, 0, -0.02)),
            33 - 13 * v,
            9,
            d,
        )
    if cut == 5:
        shot(
            c + V((0.33 + 0.12 * v, -0.83, 0.45 - 0.19 * v)),
            c + V((0.017, -0.017, 0.014)),
            51,
            5.6,
            c,
        )
    if cut == 6:
        shot(
            c + V((0.40 - 0.51 * v, -0.60 - 0.13 * v, 0.119 - 0.081 * v)),
            c + V((0.018, 0, 0.014)),
            42,
            6.3,
            c,
        )
    if cut == 7:
        shot(
            c + V((0.655 - 0.45 * v, -0.735, 0.81 - 0.16 * v)),
            c + V((0, 0.01, -0.016)),
            50,
            7.1,
            c,
        )
    if cut == 8:
        shot(
            (0.19 - 0.25 * v, -1.47 + 0.24 * v, 2.92),
            (-0.04, -0.066, 0.063),
            21.8,
            8,
            V((0, 0, 0.21)),
        )
    return t


objs = bodies[1:] + [r for r, _ in rotors] + [cam]
s.frame_start = 0
s.frame_end = 480
for cut, (first, last, _, _, _) in enumerate(cuts):
    for frame in range(first, last):
        for off in (-0.20, 0, 0.20):
            t = seek(frame + off, cut)
            for ob in objs:
                ob.keyframe_insert(data_path="rotation_quaternion", frame=frame + off)
                if ob in (cam, bodies[1], bodies[2], bodies[5]):
                    ob.keyframe_insert(data_path="location", frame=frame + off)
            cam.data.keyframe_insert(data_path="lens", frame=frame + off)
            cam.data.dof.keyframe_insert(data_path="focus_distance", frame=frame + off)
            cam.data.dof.keyframe_insert(data_path="aperture_fstop", frame=frame + off)
for ob in objs + [cam.data]:
    for fc in ob.animation_data.action.fcurves:
        for p in fc.keyframe_points:
            p.interpolation = "LINEAR"
s.render.use_file_extension = True
frames = [int(i) for i in a.pick.split(",")] if a.pick else list(range(a.start, a.end))
if a.case == "cover":
    frames = [13]
    cam.animation_data_clear()
    cam.data.animation_data_clear()
    s.frame_set(2)
    loc, aim = (-1.01, -0.14, 1.10), (-1.27, 0.050, 0.48)
    cam.location = loc
    cam.rotation_quaternion = (V(aim) - V(loc)).to_track_quat("-Z", "Y")
    cam.data.lens = 36
    cam.data.dof.aperture_fstop = 28
    cam.data.dof.focus_distance = (V(aim) - V(loc)).length
for i in frames:
    file = out / f"{i:04d}.png"
    if a.case != "cover":
        s.frame_set(i)
    s.render.filepath = str(file)
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    assert file.exists(), file
    print(
        "RAY_FRAME",
        i,
        "seconds",
        round(time.perf_counter() - start, 3),
        "samples",
        a.samples,
        "px",
        a.width,
        flush=True,
    )
