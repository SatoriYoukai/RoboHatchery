"""Open tote, six free bearings and asymmetric raised cable protectors."""

from math import atan2, cos, hypot, sin
from xml.etree import ElementTree as ET

from examples.warehouse import cart

BEARINGS = tuple(f"bearing_{i}" for i in range(6))
# Station, left/right crest heights, left/right longitudinal stagger (mm).
RUN = 35
PLATES = ((-350, 19, 7, 22), (20, 7, 19, -26), (350, 19, 7, 28))


def _cargo(world):
    tote = world.find("body[@name='bin']")
    tote.remove(tote.find("geom[@group='3']"))
    # Keep the visual side walls just clear of the coincident inside lip.
    for g in tote.findall("geom[@type='box']"):
        if g.get("size") == cart._m((69, 2, 31)):
            g.set("size", cart._m((69, 1.90, 31)))
    # The moulded base and foam insert terminate at z=2 mm. The lip gaps
    # are smaller than the outer race, so the inner wall can be continuous.
    contact = dict(solref=".006 1", priority="2")
    cart._collider(tote, "box", (0, 0, -16.5), (70, 54, 18.5), .094,
                   name="tote_base", **contact)
    for side in (-1, 1):
        cart._collider(tote, "box", (0, side * 54, 18.5), (74, 4, 16.5), .009,
                       **contact)
        cart._collider(tote, "box", (side * 69.5, 0, 18.5), (4.5, 50, 16.5), .009,
                       **contact)
    # Move each set of turned surfaces from the old rigid prop to a free body.
    pieces = {}
    for g in tote.findall("geom[@type='cylinder']"):
        x, y, z = map(float, g.get("pos").split())
        pieces.setdefault((x, y), []).append((g, z))
    if len(pieces) != len(BEARINGS):
        raise ValueError("Expected six bearing assemblies in the warehouse tote")
    bx, by, bz = map(float, tote.get("pos").split())
    for name, ((x, y), stack) in zip(BEARINGS, sorted(pieces.items())):
        top = max(z + float(g.get("size").split()[1]) for g, z in stack)
        center = top / 2
        body = ET.SubElement(world, "body", name=name,
                             pos=f"{bx + x} {by + y} {bz + .0023 + center}")
        ET.SubElement(body, "freejoint", name=name + "_free")
        cart._collider(body, "cylinder", (0, 0, 0), (19, center * 1000), .020,
                       name=name + "_case", priority="3", friction=".42 .0004 .0001",
                       solref=".005 1")
        for g, z in stack:
            tote.remove(g)
            g.set("pos", f"0 0 {z - center}")
            body.append(g)


def _protector(world, name, x, y, h):
    """Three contacting plates. Each ramp's top runs exactly from z=0 to h."""
    land, half, run = 14, 63, RUN
    contact = dict(group="0", solref=".006 1", priority="1", friction="1 .003 .0001")
    ET.SubElement(world, "geom", name=name, type="box", material="tug_amber",
                  pos=cart._m((x, y, h / 2)), size=cart._m((land, half, h / 2)), **contact)
    for side in (-1, 1):
        angle = side * atan2(h, run)
        t = h / 2
        cx = x + side * (land + run / 2)
        ET.SubElement(world, "geom", name=f"{name}_ramp_{side}", type="box",
                      material="tug_graphite", quat=f"{cos(angle / 2)} 0 {sin(angle / 2)} 0",
                      pos=cart._m((cx - t * sin(angle), y, h / 2 - t * cos(angle))),
                      size=cart._m((hypot(h, run) / 2, half, t)), **contact)
        for f, color in ((.18, "steel"), (.38, "black"), (.58, "black"), (.78, "steel")):
            cart._visual(world, "box", color, (x + side * (land + run * f), y,
                                               h * (1 - f) + .06), (1.1, 60, .13),
                         quat=f"{cos(angle / 2)} 0 {sin(angle / 2)} 0")
        for dy in (-57, 57):
            cart._disc(world, "alloy", (x + side * 7, y + dy, h + .08), 2.8, .1)
    for k in range(-2, 3):
        cart._box(world, "black", (x, y + 21 * k, h + .1), (13, 5, .12), .28)


def build(flat=False) -> str:
    """A warehouse cart and six cable protectors, without floor or other obstacles."""
    root = ET.fromstring(cart.build())
    world = root.find("worldbody")
    _cargo(world)
    for station, (x, left, right, stagger) in enumerate(() if flat else PLATES):
        _protector(world, f"crossing_{station}_l", x + stagger, -585, left)
        _protector(world, f"crossing_{station}_r", x - stagger, -815, right)
    return ET.tostring(root, encoding="unicode")


def inspection(model, data):
    """Inspect a settled tote. Use current forward kinematics, in millimetres.

    A transient containment failure need not mean a spill. The floor contact
    flag describes only this sample. Integrate contacts over the run separately.
    """
    import numpy as np

    tote = data.body("bin")
    axes = tote.xmat.reshape(3, 3).T
    detail = {}
    for name in BEARINGS:
        body = data.body(name)
        shape = model.geom(name + "_case")
        r, h = shape.size[:2] * 1000
        center = axes @ (body.xpos - tote.xpos) * 1000
        axis = axes @ body.xmat.reshape(3, 3)[:, 2]
        extent = r * np.sqrt(np.maximum(0., 1. - axis**2)) + h * np.abs(axis)
        clearance = np.array([65., 50.]) - np.abs(center[:2]) - extent[:2]
        bottom = center[2] - extent[2]
        top = center[2] + extent[2]
        # Two millimetres of tolerance for the compliant contacts.
        inside = bool(min(clearance) >= -2. and 0. <= bottom <= 4. and top <= 37.)
        floor = any(model.geom(int(b if a == shape.id else a)).name == "floor"
                    for a, b in data.contact.geom if shape.id in (a, b))
        detail[name] = dict(passed=inside and not floor, center_mm=center.round(4).tolist(),
                            half_extents_mm=extent.round(4).tolist(),
                            wall_clearance_mm=clearance.round(4).tolist(),
                            bottom_mm=round(float(bottom), 4), top_mm=round(float(top), 4),
                            floor_contact=floor)
    return dict(count=sum(item["passed"] for item in detail.values()), parts=detail)

