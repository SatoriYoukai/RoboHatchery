"""Build a portable, offline Chinese report from recorded runs."""

import argparse
import csv
import json
from pathlib import Path


def build(folder, destination):
    records = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    table = {}
    for item in records["rows"]:
        key = item["case"]["name"]
        if not key.replace("-", "").isalnum() or not key.isascii():
            raise ValueError("Invalid trial key")
        with (folder / (key + ".csv")).open(encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        if len(rows) != item["steps"]:
            raise ValueError("Incomplete trajectory")
        trace = []
        for row in rows[9::10] + ([rows[-1]] if len(rows) % 10 else []):
            point = [float(row["t_s"]), round(float(row["error_m"]) * 1000, 4)]
            if not item["case"]["direct"]:
                point.extend(round(float(row[f"rpm{j}"]), 1) for j in range(4))
            trace.append(point)
        table[key] = dict(item, trace=trace)
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    data = json.dumps(table, allow_nan=False, separators=(",", ":")).replace("<", "\\u003c")
    destination.write_text(template.replace("__RESULTS__", data), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=Path("runs/flight-lab"))
    parser.add_argument("--out", type=Path, default=Path("report.zh-CN.html"))
    args = parser.parse_args()
    build(args.run, args.out)
