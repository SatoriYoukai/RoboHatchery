"""Save 500 Hz cart close-ups through the last frame before bin-floor contact."""

import argparse
import json
from pathlib import Path
from unittest.mock import patch

import mujoco as mj

from examples.warehouse import run

END_MS = 1742


def scene(kind, cache):
    model = run.world.build(blocked=1, cache=cache)
    if kind == "normal":
        return model
    if kind == "slip":
        bodies = [model.body(name).id for name in ("cart", "bin")]
        shape, friction = mj.mjtGeom.mjGEOM_BOX, .005
    elif kind == "spin":
        bodies = [model.joint(name).bodyid[0] for name in ("left", "right")]
        shape, friction = mj.mjtGeom.mjGEOM_CYLINDER, .001
        model.geom("floor").friction[0] = friction
    else:
        raise ValueError(kind)
    for body in bodies:
        index, = (i for i in range(model.ngeom) if model.geom_bodyid[i] == body
                  and model.geom_contype[i] and model.geom_type[i] == shape)
        model.geom_friction[index, 0] = friction
    return model


def record(kind, cache, out):
    model = scene(kind, cache)
    if model.opt.timestep != .002:
        raise ValueError("These excerpts require 2 ms physics steps")
    original_step = mj.mj_step
    snapshot = mj.MjData(model)
    dense = []

    def capture(m, d):
        # Use a separate pose buffer. Sample the state before stepping, so
        # wheel angles and world positions are evaluated at the same time.
        if round(1000 * d.time) <= END_MS:
            snapshot.qpos[:] = d.qpos
            mj.mj_kinematics(m, snapshot)
            dense.append(run._frame(snapshot, round(d.time, 3)))
        original_step(m, d)

    with patch.object(run.mj, "mj_step", capture):
        result = run.trial(model, mode="local")
    result["blocked"] = 1
    if len(dense) != 872 or dense[-1]["t"] != END_MS / 1000:
        raise ValueError("Unexpected cart time samples")
    if result["frames"][:len(dense[::10])] != dense[::10]:
        raise ValueError("500 Hz excerpt disagrees with 50 Hz trial frames")
    # Summary and events still describe the whole trial. Only frames are clipped.
    result["frames"] = dense
    path = out / f"{kind}.json"
    path.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    print(path, len(dense), "frames")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, help="Verified aircraft cache")
    parser.add_argument("--out", type=Path, default=Path("runs/warehouse/cart"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for kind in ("normal", "slip", "spin"):
        record(kind, args.cache, args.out)
