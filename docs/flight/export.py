"""Run python docs/flight/export.py from the repo root."""
import base64
import io
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET
import mujoco as mj
from PIL import Image

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
from examples.warehouse import plant

DEST = Path(__file__).resolve().parent
ASSETS = Path(plant.__file__).resolve().parent / 'assets'


def dump(filename, variable, data):
    text = json.dumps(data, separators=(',', ':'), allow_nan=False)
    (DEST / filename).write_bytes(('window.' + variable + '=' + text + ';\n').encode())


def texture(path):
    if path.stem == 'plant_floor':
        encoded = io.BytesIO()
        Image.open(path).resize((2560, 1920), Image.Resampling.LANCZOS).save(encoded, 'WEBP', quality=82, method=5)
        data = encoded.getvalue()
        fmt = 'webp'
    else:
        data = path.read_bytes()
        fmt = 'png'
    return 'data:image/' + fmt + ';base64,' + base64.b64encode(data).decode()


def geometry():
    xml = ET.fromstring(plant.build(1))
    ET.SubElement(xml, 'compiler', angle='radian')
    files = {'assets/' + path.name: path.read_bytes() for path in ASSETS.glob('*.png')}
    m = mj.MjModel.from_xml_string(ET.tostring(xml, encoding='unicode'), assets=files)
    shapes = {int(getattr(mj.mjtGeom, 'mjGEOM_' + k.upper())): k
              for k in ['plane', 'box', 'sphere', 'cylinder']}
    geoms = []
    for j in range(m.ngeom):
        g = m.geom(j)
        material = m.material(int(m.geom_matid[j])).name.removeprefix('plant_')
        geoms.append([shapes[int(m.geom_type[j])], material, g.pos.round(8).tolist(),
                      g.size.round(8).tolist(), g.quat.round(9).tolist(), g.name])
    print(len(geoms), 'static geometries')
    images = {p.stem.removeprefix('plant_'): texture(p)
              for p in sorted(ASSETS.glob('plant_*.png'))}
    dump('plant.js', 'PLANT', {'colors': plant.COLORS, 'images': images, 'geoms': geoms})


def records():
    data = {}
    for mode in ('fresh', 'local'):
        trace = json.loads((ROOT / 'runs' / 'warehouse' / (mode + '.json')).read_text())
        assert trace['mode'] == mode and trace['blocked'] == 1
        data[mode] = trace
        print(mode, len(trace['frames']), trace['events'])
    dump('records.js', 'RECORDS', data)


if __name__ == '__main__':
    geometry()
    records()
