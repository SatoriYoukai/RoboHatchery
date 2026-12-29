"""Check robosuite's two-arm insertion signal against the actual aperture."""

import numpy as np

# plate-with-hole.xml has a 100 mm square aperture, centred at local x = 110 mm.
CENTER = np.array([0.11, 0.0, 0.0])
HALF_WIDTH = 0.05
HALF_THICKNESS = 0.01


def fit(center, axis, radius, half_length):
    """Signed margins in metres relative to the aperture centre.

    Check the whole end disks and the ellipse cut by each plate face.
    Between the faces the axis is linear.
    """
    z = axis[2]
    if z <= 0:
        raise ValueError("expected a peg pointing towards plate +z")
    end_extent = radius * np.linalg.norm(axis[:2])
    tip = center[2] + half_length * z - end_extent - HALF_THICKNESS
    base = -center[2] + half_length * z - end_extent - HALF_THICKNESS
    slope = axis[:2] / z
    face_z = np.array([-HALF_THICKNESS, HALF_THICKNESS])
    crossings = center[:2] + (face_z[:, None] - center[2]) * slope
    projected_radii = radius * np.sqrt(1 + slope**2)
    clearance = HALF_WIDTH - np.max(np.abs(crossings) + projected_radii)
    return float(tip), float(base), float(clearance)
