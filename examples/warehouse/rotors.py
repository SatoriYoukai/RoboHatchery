"""Split the stock CF2 propeller visual into four independently rotating meshes."""

from copy import deepcopy
from math import cos, sin, tau
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np


# Shaft centres in the original OBJ (metres), measured at the hub bores.
# Signed apparent revolutions/s represent shutter aliasing, not motor RPM.
_ROTORS = (
    (-0.033299, -0.033362, 4.12),
    (-0.033299,  0.031954, -4.26),
    ( 0.032017, -0.033362, -4.05),
    ( 0.032017,  0.031954, 4.19),
)


def _split(source):
    """Preserve the original OBJ positions, face winding and per-vertex normals."""
    vertices, normals, faces = [], [], []
    for line in source.decode("ascii").splitlines():
        if line.startswith("v "):
            vertices.append(line)
        elif line.startswith("vn "):
            normals.append(line)
        elif line.startswith("f "):
            corners = [token.split("//") for token in line.split()[1:]]
            if any(v != n for v, n in corners):
                raise ValueError("Unexpected CF2 propeller normals")
            faces.append([int(v) - 1 for v, _ in corners])
    if (len(vertices), len(normals), len(faces)) != (3372, 3372, 3168):
        raise ValueError("Unexpected CF2 propeller mesh revision")
    for x, y, _ in _ROTORS:
        ids = {}
        for i, vertex in enumerate(vertices):
            _, vx, vy, _ = vertex.split()
            if x * float(vx) > 0 and y * float(vy) > 0:
                ids[i] = len(ids) + 1
        lines = [vertices[i] for i in ids] + [normals[i] for i in ids]
        triangles = [f for f in faces if f[0] in ids]
        if len(ids) != 843 or len(triangles) != 792:
            raise ValueError("Expected four separate CF2 propellers")
        for face in triangles:
            lines.append("f " + " ".join(f"{ids[i]}//{ids[i]}" for i in face))
        yield ("\n".join(lines) + "\n").encode("ascii")


def install(xml: ET.Element, assets: dict[str, bytes]) -> None:
    """Replace just the original non-colliding propeller geom before compilation."""
    asset = xml.find("asset")
    mesh = asset.find("mesh[@file='cf2_0.obj']")
    body = xml.find("worldbody/body[@name='cf2']")
    geom = body.find("geom[@mesh='cf2_0']")
    parts = list(_split(assets["assets/cf2_0.obj"]))
    asset.remove(mesh)
    body.remove(geom)
    for i, contents in enumerate(parts):
        name = f"cf2_rotor_{i}"
        assets[f"assets/{name}.obj"] = contents
        ET.SubElement(asset, "mesh", name=name, file=f"{name}.obj")
        part = deepcopy(geom)
        part.attrib.update(name=name, mesh=name, contype="0", conaffinity="0", mass="0")
        body.append(part)


def animate(model, sim_time):
    """Update visual transforms before mj_forward. No phase state or new joints."""
    for i, (x, y, rps) in enumerate(_ROTORS):
        geom = model.geom(f"cf2_rotor_{i}")
        mesh = model.geom_dataid[geom.id]
        # MuJoCo recentres and reorients each mesh at compile time. Rotate
        # that immutable rest transform around its shaft, even when seeking.
        px, py, pz = model.mesh_pos[mesh]
        theta = tau * rps * sim_time
        c, s = cos(theta), sin(theta)
        geom.pos[:] = (x + c*(px-x) - s*(py-y), y + s*(px-x) + c*(py-y), pz)
        spin = np.array([cos(theta/2), 0, 0, sin(theta/2)])
        mj.mju_mulQuat(geom.quat, spin, model.mesh_quat[mesh])
