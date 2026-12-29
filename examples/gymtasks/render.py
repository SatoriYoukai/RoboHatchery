"""Render the kitchen's initial state with MuJoCo."""

import argparse
from pathlib import Path

from PIL import Image

from .run import make


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.suffix.lower() not in (".jpg", ".png"):
        parser.error("Choose a JPG or PNG output path")
    with make("franka-kitchen", render_mode="rgb_array", width=960, height=540) as env:
        env.reset(seed=120)
        frame = env.render()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(frame).save(args.output, quality=94)


if __name__ == "__main__":
    main()
