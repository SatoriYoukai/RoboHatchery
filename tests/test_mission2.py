"""Small offline checks without aircraft downloads, films or recorded trials."""
from xml.etree import ElementTree as ET

import mujoco as mj
import numpy as np
import pytest

from examples.mission2 import air, rough, run, shop


@pytest.mark.parametrize("packet,expected", [
    (None, "hold"), ([], "hold"), ([1, -1], "hold"),
    ([-1], "hold"), ([1], "reverse"),
])
def test_only_a_clear_south_lane_with_north_blocked_allows_reversal(packet, expected):
    assert run.decision(packet) == expected


def test_truck_reference_has_a_finite_motion_interval():
    assert shop.reference(4.2) == (1.6, 0.)
    assert shop.reference(6.5) == (.7, 0.)
    samples = np.array([shop.reference(t) for t in np.arange(4.3, 6.401, .002)])
    assert np.all(np.diff(samples[:, 0]) <= 0)
    assert samples[:, 1].min() == pytest.approx(-.55)
    assert samples[:, 1].sum() * .002 == pytest.approx(-.9, abs=1e-5)


def test_survey_uses_actual_first_hit_and_position():
    xml = """<mujoco><worldbody>
      <geom name="floor" type="plane" size="3 2 .1"/>
      <body name="cf2" pos="0 0 1.5"><camera name="survey"/></body>
      <body name="intruder" pos="0 1.6 .2"><freejoint/>
        <geom name="obstruction" type="box" size=".2 .2 .2"/>
      </body>
    </worldbody></mujoco>"""
    model = mj.MjModel.from_xml_string(xml)
    d = mj.MjData(model)
    for y, expected in ((1.6, []), (.7, [1]), (-.7, [-1])):
        d.qpos[1] = y
        mj.mj_forward(model, d)
        result = run.check_lanes(model, d)
        assert result["blocked"] == expected
        assert len(result["beams"]) == 2
        for beam in result["beams"]:
            assert beam["hit"] == ("obstruction" if beam["side"] in expected else "floor")


@pytest.mark.parametrize("flat", [False, True])
def test_six_free_loads_and_a_rejected_part(flat):
    root = ET.fromstring(rough.build(flat))
    ET.SubElement(root, "compiler", angle="radian")
    ET.SubElement(root.find("worldbody"), "geom", type="plane", name="floor", size="3 2 .1")
    model = mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))
    d = mj.MjData(model)
    plates = [model.geom(i) for i in range(model.ngeom)
              if model.geom(i).name.startswith("crossing_")]
    assert len(plates) == (0 if flat else 18)
    for name in rough.BEARINGS:
        body = model.body(name)
        assert model.jnt_type[body.jntadr[0]] == mj.mjtJoint.mjJNT_FREE
        assert body.mass[0] == pytest.approx(.02)
    mj.mj_forward(model, d)
    assert rough.inspection(model, d)["count"] == 6
    # Move one test cylinder beyond a wall. The other five remain in the tote.
    d.joint("bearing_0_free").qpos[0] -= .05
    mj.mj_forward(model, d)
    result = rough.inspection(model, d)
    assert result["count"] == 5 and not result["parts"]["bearing_0"]["passed"]


def test_aircraft_recheck_is_request_relative():
    now = 5.91 + air.RECHECK_S
    np.testing.assert_allclose(air._reference(now, None)[0], air.CENTER)
    np.testing.assert_allclose(air._reference(now, air.RECHECK_S)[0], air.NORTH)
    np.testing.assert_allclose(air._reference(now, 0.)[0], air.CENTER)

