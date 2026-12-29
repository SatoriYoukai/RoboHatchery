"""Cycles camera replay from sampled MuJoCo world transforms. No simulation runs here."""

import argparse, sys, json, time, bisect, os, math
from pathlib import Path
import bpy, bmesh
from mathutils import Vector as V, Quaternion as Q, Matrix

ROOT = Path(__file__).resolve().parent
P = argparse.ArgumentParser()
for name, typ, val in [
    ("device", str, "OPTIX"),
    ("start", int, 0),
    ("end", int, None),
    ("samples", int, 14),
    ("width", int, 1920),
    ("out", str, "frames"),
    ("pick", str, ""),
    ("denoise", str, "OPENIMAGEDENOISE"),
    ("exposure", float, 0),
    ("shutter", float, 0.34),
]:
    P.add_argument("--" + name, type=typ, default=val)
a = P.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
out = Path(a.out).resolve()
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
s.render.resolution_y = round(a.width * 9 / 16)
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
s.view_settings.exposure = a.exposure - 0.17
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
        pr["Coat Weight"].default_value = 0.38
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
    bodies.append(link(None, name or "Wheel", None, pos))
rotors = []
section = []
for name, b, kind, key, mesh, xyz, quat, size in raw["geoms"]:
    parent = bodies[b]
    if name.startswith("cf2_rotor"):
        x, y, rps = raw["rotors"][int(name[-1])]
        parent = link(None, name + "_shaft", parent, (x, y, 0))
        rotors.append((parent, rps))
        xyz = V(xyz) - parent.location
    instance = geom(name, kind, key, size, xyz, parent, quat, mesh)
    if raw["bodies"][b][0] == "bin" and xyz[1] < -0.05:
        section.append(instance)
    if name.startswith("cf2_rotor"):
        instance.cycles.motion_steps = 3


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
        bodies[7],
    )
    area(
        (-0.141, j * 0.054, 0.041),
        (-0.3, j * 0.057, -0.029),
        (0.026, 0.007),
        0.032,
        (1, 0.044, 0.016),
        bodies[7],
    )
area((0.94, 0.52, 1.21), (-0.74, -0.81, 0.005), (0.85, 0.22), 46, (1, 0.76, 0.48))
area((-2.21, -0.065, 1.49), (-1.32, 0.49, 0.84), (0.3, 0.39), 9, (0.23, 0.76, 1.0))
area((-0.21, -0.322, 0.508), (0.1, -0.94, 0), (1.49, 0.09), 2.8, (0.35, 0.81, 1.0))
area((1.68, 0.65, 1.17), (0.15, -0.04, 0.12), (0.64, 0.2), 25, (0.93, 0.57, 0.25))
area((-0.27, -1.93, 0.49), (-0.2, -0.4, 0.018), (1.48, 0.25), 6, (0.58, 0.79, 1.0))
area((-1.43, 1.35, 0.82), (-1.7, -0.25, 0.10), (0.87, 0.39), 4, (0.75, 0.87, 1.0))
from runpy import run_path

run_path(str(ROOT / "warehouse_art.py"))["decorate"](panel, area, geom, mats, mat, link)
# Fill near the north lane entrance and fabricating cell.
area((-1.02, 1.81, 1.5), (-0.81, 0.70, 0.04), (0.91, 0.25), 12, (1, 0.68, 0.38))
area((0.55, -1.92, 0.92), (-0.02, -0.5, 0.09), (0.81, 0.36), 11, (0.44, 0.83, 1))
area((0.21, 1.46, 2.17), (0.32, 0.51, 1.37), (0.89, 0.39), 27, (1, 0.66, 0.33))
cam = link(bpy.data.cameras.new("Prime"), "Prime")
cam.data.clip_start = 0.002
cam.data.dof.use_dof = True
cam.data.dof.aperture_blades = 8
s.camera = cam
import gzip

requested = [int(i) for i in a.pick.split(",")] if a.pick else None
s.frame_start = 0
s.frame_end = 10000
index = []
cutaway = set()
with gzip.open(ROOT / "animation.gz", "rt", encoding="utf-8") as stream:
    for i, line in enumerate(stream):
        if requested is not None:
            if i not in requested:
                continue
        elif i < a.start or (a.end is not None and i >= a.end):
            continue
        samples = json.loads(line)
        index.append(i)
        center = samples[1]
        if center["frame"]["clip"] == "clearance":
            cutaway.add(i)
        for off, sample in zip((-0.19, 0, 0.19), samples):
            f = i + off
            for obj, pose in zip(bodies[1:], sample["poses"]):
                obj.location = pose[:3]
                obj.rotation_quaternion = pose[3:]
                obj.keyframe_insert(data_path="location", frame=f)
                obj.keyframe_insert(data_path="rotation_quaternion", frame=f)
            # Stroboscopic rotor shutter of about 1 ms around the numerical phase.
            for j, (rotor, _) in enumerate(rotors):
                omega = math.tau * center["rpm"][j] / 60
                angle = (-1, 1, 1, -1)[j] * (center["rotor"][j] + omega * off * 0.0028)
                rotor.rotation_quaternion = (
                    math.cos(angle / 2),
                    0,
                    0,
                    math.sin(angle / 2),
                )
                rotor.keyframe_insert(data_path="rotation_quaternion", frame=f)
            rec = sample["frame"]
            cam.location = V(rec["eye"])
            cam.rotation_quaternion = (V(rec["aim"]) - cam.location).to_track_quat(
                "-Z", "Y"
            )
            if rec.get("roll"):
                cam.rotation_quaternion @= Q((0, 0, 1), rec["roll"])
            cam.data.lens = rec["mm"]
            cam.data.dof.aperture_fstop = rec["ap"]
            cam.data.dof.focus_distance = rec["focus"]
            cam.keyframe_insert(data_path="location", frame=f)
            cam.keyframe_insert(data_path="rotation_quaternion", frame=f)
            cam.data.keyframe_insert(data_path="lens", frame=f)
            cam.data.dof.keyframe_insert(data_path="focus_distance", frame=f)
            cam.data.dof.keyframe_insert(data_path="aperture_fstop", frame=f)
rake = []
if cutaway:
    # Section view grazing light for the exposed lining and steel.
    rake.append(
        area(
            (0.027, -0.068, 0.01),
            (0.027, -0.022, 0.003),
            (0.100, 0.006),
            0.045,
            (0.44, 0.83, 1.0),
            bodies[10],
        )
    )
if not index:
    raise ValueError("No matching frames in requested interval")
for obj in bodies[1:] + [r for r, _ in rotors] + [cam, cam.data]:
    for curve in obj.animation_data.action.fcurves:
        for pt in curve.keyframe_points:
            pt.interpolation = "LINEAR"
for i in index:
    file = out / f"{i:04d}.png"
    s.frame_set(i)
    for item in section:
        item.hide_render = i in cutaway
    for light in rake:
        light.hide_render = i not in cutaway
    s.render.filepath = str(file)
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    if not file.exists():
        raise OSError(file)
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
