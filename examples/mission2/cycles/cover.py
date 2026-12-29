"""Frame 499 from a dedicated camera, sharing the film's physical transform samples."""

import argparse
import gzip
import itertools
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pack", type=Path, default=Path("package"))
    p.add_argument("--blender", default="blender")
    p.add_argument("--device", default="OPTIX")
    p.add_argument("--output", type=Path, default=Path("delivery/mission2-cover.jpg"))
    args = p.parse_args()
    with gzip.open(args.pack / "animation.gz", "rt", encoding="utf-8") as stream:
        samples = json.loads(next(itertools.islice(stream, 499, None)))
    assert samples[1]["frame"]["t"] == 6.22 and samples[1]["frame"]["case"] == "main"
    eye = np.array([0.186502656, -0.314536699, 1.879484816])
    axis = np.array([-0.102344932, 0.194826526, 1.106171293]) - eye
    axis /= np.linalg.norm(axis)
    right = np.cross(axis, [0, 0, 1])
    right /= np.linalg.norm(right)
    up = np.cross(right, axis)
    roll = -0.542489707
    dx, dy = 0.022, 0.024
    aim = (
        eye
        + axis
        + (dx * np.cos(roll) - dy * np.sin(roll)) * right
        + (dx * np.sin(roll) + dy * np.cos(roll)) * up
    )
    for s in samples:
        s["frame"].update(
            eye=eye.tolist(), aim=aim.tolist(), roll=roll, mm=38.3, ap=42.0, focus=0.759
        )
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder)
        for item in args.pack.iterdir():
            if item.is_file() and item.name != "animation.gz":
                shutil.copyfile(item, target / item.name)
        with gzip.open(target / "animation.gz", "wt", encoding="utf-8") as stream:
            json.dump(samples, stream)
        subprocess.run(
            [
                args.blender,
                "-b",
                "-t",
                "3",
                "--factory-startup",
                "--python-exit-code",
                "3",
                "-P",
                str(target / "render.py"),
                "--",
                "--out",
                str(target),
                "--samples",
                "48",
                "--start",
                "0",
                "--end",
                "1",
                "--device",
                args.device,
            ],
            check=True,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(target / "0000.png") as im:
            im.save(args.output, quality=93, subsampling=0, optimize=True)


if __name__ == "__main__":
    main()
