"""Warehouse inspection with an unexpected lane closure."""
from xml.etree import ElementTree as ET

import mujoco as mj

from examples.flight_lab import motors
from examples.warehouse import world

if __package__:
    from . import rough, shop
else:
    import rough, shop


def build(cache=None, fetch=False, flat=False):
    """The floor, rack, movable robots and cargo all share the same contact solver."""
    xml, assets = world._aircraft(cache, fetch)
    motors._replace_propulsion(xml)
    xml.find("compiler").attrib.update(angle="radian", inertiafromgeom="auto")
    xml.find("option").attrib.update(integrator="implicitfast", cone="elliptic", timestep=".002")
    visual = ET.SubElement(xml, "visual")
    ET.SubElement(visual, "global", offwidth="1920", offheight="1080", fovy="42")
    ET.SubElement(visual, "quality", shadowsize="2048", offsamples="4")
    ET.SubElement(visual, "headlight", ambient=".2 .2 .2", diffuse=".3 .3 .3", specular=".1 .1 .1")
    ET.SubElement(visual, "map", znear=".0008", zfar="8", shadowscale="1.1")
    ET.SubElement(xml, "statistic", center="0 0 .45", extent="5")

    for fragment in (shop.build(), rough.build(flat)):
        for tag in ET.fromstring(fragment):
            section = xml.find(tag.tag)
            if section is None:
                xml.append(tag)
            else:
                section.extend(tag)
    chassis = xml.find(".//body[@name='cart']")
    ET.SubElement(chassis, "camera", name="onboard", pos=".163 0 .09",
                  xyaxes="0 -1 0 .122 0 .9925", fovy="72")
    for image in (world.ROOT / "assets").glob("*.png"):
        assets[f"assets/{image.name}"] = image.read_bytes()
    for body in chassis.iter("body"):
        for name in ("left", "right"):
            if body.find(f"joint[@name='{name}']") is not None:
                body.set("name", f"cart_{name}")
    return mj.MjModel.from_xml_string(ET.tostring(xml, encoding="unicode"), assets=assets)

