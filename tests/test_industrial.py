"""Geometry audit and physical negative controls for the insertion probe."""
import mujoco
import numpy as np
import pytest

from examples.industrial import CHAMFER_MM, FORCE_N, PEG_MM, Setup, run, xml
from examples.industrial.matrix import cases


@pytest.mark.parametrize("bore,clearance", [(12.7, 12.5), (12.751, 38)])
def test_compiled_geometry(bore, clearance):
    s = Setup(bore_mm=bore)
    assert s.radial_um == pytest.approx(clearance)
    assert s.geometry_um < 1
    m = mujoco.MjModel.from_xml_string(xml(s))
    assert (m.nq, m.nv, m.neq, m.nmocap) == (3, 3, 0, 0)
    assert m.mesh_graph[0] == 3 * s.faces  # Convex hull retained all three circles.
    pin = m.geom("pin")
    rotation = np.empty(9)
    mujoco.mju_quat2Mat(rotation, pin.quat)
    v = m.mesh_vert @ rotation.reshape(3, 3).T + pin.pos
    top = v[:, 2] > .020
    shaft = np.linalg.norm(v[top, :2], axis=1) * 2000
    tip = np.linalg.norm(v[v[:, 2] < 1e-6, :2], axis=1) * 2000
    np.testing.assert_allclose(shaft, PEG_MM, atol=1e-5, rtol=0)
    np.testing.assert_allclose(tip, PEG_MM - 2 * CHAMFER_MM, atol=1e-5, rtol=0)
    hole = np.linalg.norm(m.geom_pos[:-1, :2], axis=1) - m.geom_size[:-1, 0]
    np.testing.assert_allclose(hole * 2000, bore, atol=1e-7, rtol=0)


def test_jammed_and_short_strokes_fail():
    hit, trace = run(Setup(), 2000)
    assert hit["outcome"] == "force_limit"
    assert hit["peak_N"] >= FORCE_N
    assert hit["depth_mm"] < 1
    assert hit["contact_steps"] > 0
    np.testing.assert_allclose(np.linalg.norm(trace[:, 5:8], axis=1), trace[:, 8])
    assert trace[-1, 11] > 0
    coarse = Setup(faces=32)
    good, _ = run(coarse, 0)
    assert good["outcome"] == "completed" and good["resolution_flag"]
    assert good["peak_N"] == 0
    short, _ = run(Setup(faces=32, stroke_mm=4), 0)
    stuck, _ = run(coarse, 0, retract=False)
    assert short["outcome"] == "short_stroke"
    assert stuck["outcome"] == "not_extracted"


def test_matrix_and_limits():
    matrix = list(cases("full"))
    assert len(matrix) == len(set(t[0] for t in matrix)) == 64
    with pytest.raises(ValueError):
        run(Setup(dt_us=200, contact_ms=.25), 1)
    with pytest.raises(ValueError):
        run(Setup(), -1)

