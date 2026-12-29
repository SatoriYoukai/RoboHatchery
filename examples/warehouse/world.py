"""Build one MuJoCo plant with a verified Menagerie aircraft and a loaded cart."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import quote

import mujoco as mj

from robotfoundry.bodies import _read_asset
from robotfoundry.menagerie import MODELS, REVISION

from . import cart, pilot, plant, rotors

CF = "mj-bitcraze-crazyflie-2"
ROOT = Path(__file__).parent


def _aircraft(cache, fetch):
    spec = MODELS[CF]
    folder = spec["folder"]
    root = Path(cache or Path.home() / ".cache" / "robotfoundry") / REVISION / folder
    url = f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/{REVISION}/{folder}"

    def read(item):
        name, sha = item
        return name, _read_asset(root / name, f"{url}/{quote(name)}", sha, fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        files = dict(pool.map(read, spec["files"].items()))
    xml = ET.fromstring(files.pop("cf2.xml"))
    assets = {name: data for name, data in files.items() if name.startswith("assets/")}
    rotors.install(xml, assets)
    xml.remove(xml.find("keyframe"))
    body = xml.find("worldbody/body")
    body.set("pos", " ".join(map(str, pilot.START)))
    ET.SubElement(body, "camera", name="survey", pos="0 0 -.02", fovy="78")
    return xml, assets


def build(blocked=1, cache=None, fetch=False):
    """The floor, rack, movable robots and cargo all share the same contact solver."""
    xml, assets = _aircraft(cache, fetch)
    xml.find("compiler").attrib.update(angle="radian", inertiafromgeom="auto")
    xml.find("option").attrib.update(integrator="implicitfast", cone="elliptic", timestep=".002")
    visual = ET.SubElement(xml, "visual")
    ET.SubElement(visual, "global", offwidth="1920", offheight="1080", fovy="42")
    ET.SubElement(visual, "quality", shadowsize="2048", offsamples="4")
    ET.SubElement(visual, "headlight", ambient=".2 .2 .2", diffuse=".3 .3 .3", specular=".1 .1 .1")
    ET.SubElement(visual, "map", znear=".0008", zfar="8", shadowscale="1.1")
    ET.SubElement(xml, "statistic", center="0 0 .45", extent="5")

    for fragment in (plant.build(blocked), cart.build()):
        for tag in ET.fromstring(fragment):
            section = xml.find(tag.tag)
            if section is None:
                xml.append(tag)
            else:
                section.extend(tag)
    chassis = xml.find(".//body[@name='cart']")
    ET.SubElement(chassis, "camera", name="onboard", pos=".163 0 .09",
                  xyaxes="0 -1 0 .122 0 .9925", fovy="72")
    for image in (ROOT / "assets").glob("*.png"):
        assets[f"assets/{image.name}"] = image.read_bytes()
    return mj.MjModel.from_xml_string(ET.tostring(xml, encoding="unicode"), assets=assets)
