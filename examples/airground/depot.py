"""Plan on the public Nav2 depot map and reconstruct a partial scan map along the route."""

import argparse
from collections import deque
import json
from pathlib import Path

import numpy as np
from robotfoundry.bodies import _read_asset

REVISION = "7d8a187fe539ee978d87b5462b31fd50cca1b879"
URL = f"https://raw.githubusercontent.com/ros-navigation/navigation2/{REVISION}/nav2_bringup/maps"
HASHES = {
    "depot.pgm": "71bbac79cfc2f5db89095182bfa86b29d96b07d4ed3b7726e513ed57afffc851",
    "depot.yaml": "9749da3322f0166cd9ae97484de6fc671e3ff4705ea02e98934582afdfb89ef9",
}


def load_map(cache, fetch):
    files = {f: _read_asset(cache / REVISION / f, f"{URL}/{f}", digest, fetch)
             for f, digest in HASHES.items()}
    # Exact pinned PGM and trinary YAML only. Image coordinates start at top left.
    return np.frombuffer(files["depot.pgm"].split(b"\n", 3)[3], np.uint8).reshape(307, 604)


def plan(grid, start, goal, radius=4):
    """Shortest four-connected route, excluding unknowns and a square safety margin."""
    free = grid == 254
    spans = np.lib.stride_tricks.sliding_window_view(np.pad(free, radius), (2 * radius + 1,) * 2)
    valid = spans.all(axis=(-1, -2))
    height, width = grid.shape

    def safe(x, y):
        return 0 <= x < width and 0 <= y < height and valid[y, x]

    if not safe(*start) or not safe(*goal):
        raise ValueError("Endpoint outside the traversable map")
    queue = deque([start])
    previous = {start: None}
    while queue:
        x, y = queue.popleft()
        if (x, y) == goal:
            path = [goal]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return path[::-1]
        for pos in ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1)):
            if pos not in previous and safe(*pos):
                previous[pos] = (x, y)
                queue.append(pos)
    raise ValueError("No route")


def scan(grid, path):
    """Simulate 180 ideal 2 m beams at known map poses, stopping at the first non-free cell."""
    theta = np.arange(180) * (np.pi / 90)
    rays = np.rint(np.arange(41)[:, None, None] *
                   np.stack((np.cos(theta), np.sin(theta)), axis=1)).astype(int)
    observed = np.full_like(grid, 205)
    for pos in path[::5]:
        x, y = (rays + pos).transpose(2, 0, 1)
        valid = (x >= 0) & (x < grid.shape[1]) & (y >= 0) & (y < grid.shape[0])
        hits = np.full(x.shape, 205, dtype=np.uint8)
        hits[valid] = grid[y[valid], x[valid]]
        visible = np.ones_like(valid)
        visible[1:] = np.logical_and.accumulate(hits[:-1] == 254, axis=0)
        seen = visible & valid
        observed[y[seen], x[seen]] = hits[seen]
    return observed


def evaluate(grid):
    path = plan(grid, (245, 194), (570, 194))
    observed = scan(grid, path)
    result = dict(revision=REVISION, hashes=HASHES, width=604, height=307,
                  resolution_m=.05, origin_m=[-7.14, -7.83], start_xy_px=path[0],
                  end_xy_px=path[-1], straight_line_m=(path[-1][0] - path[0][0]) * .05,
                  planned_one_way_m=round((len(path) - 1) * .05, 3),
                  scan_poses=len(path[::5]), free_cells=int((observed == 254).sum()),
                  occupied_cells=int((observed == 0).sum()),
                  known_map_cells=int((grid != 205).sum()))
    return result, path, observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "robotfoundry")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("runs/depot"))
    args = parser.parse_args()
    report, path, observed = evaluate(load_map(args.cache, args.fetch))
    args.out.mkdir(exist_ok=True, parents=True)
    np.savetxt(args.out / "path.csv", path, delimiter=",", header="x_px,y_px", fmt="%d")
    (args.out / "observed.pgm").write_bytes(b"P5\n604 307\n255\n" + observed.tobytes())
    summary = json.dumps(report, indent=2)
    (args.out / "depot.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)


if __name__ == "__main__":
    main()

