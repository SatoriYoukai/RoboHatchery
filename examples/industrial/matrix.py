"""Run a fixed matrix of assembly trials. Per-step traces stay in the requested directory."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import platform

import mujoco
import numpy as np

from . import Setup, run, xml

FIELDS = ("time_s", "z_command_mm", "x_um", "y_um", "z_mm", "fx_N", "fy_N", "fz_N",
          "resultant_N", "overlap_um", "contacts", "normal_sum_N")


def cases(suite):
    """Use the exact same offsets for each bore and matched timestep comparisons."""
    offsets = (0, 10, 20, 30, 50, 80, 100, 150, 500, 2000)
    if suite == "smoke":
        yield "contact", Setup(), 50, {}
        yield "blocked", Setup(), 2000, {}
        return
    for bore in (12.700, 12.751):
        for offset in offsets:
            for dt in (100, 50):
                tag = f"d{round(bore*1000)}-u{offset}-dt{dt}"
                yield tag, Setup(bore_mm=bore, dt_us=dt), offset, {}
    for offset in (50, 80):
        for label, changes in (
            ("low-friction", dict(friction=.1)), ("high-friction", dict(friction=.4)),
            ("compliant", dict(lateral_n_mm=90)), ("stiff", dict(lateral_n_mm=360)),
            ("heavy", dict(mass_kg=.25)), ("soft-contact", dict(contact_ms=1.5)),
            ("firm-contact", dict(contact_ms=.25)), ("half-faces", dict(faces=128)),
            ("double-faces", dict(faces=512)), ("tilt", dict(tilt_deg=.3)),
        ):
            yield f"{label}-u{offset}", Setup(**changes), offset, {}
        yield f"rotate-u{offset}", Setup(), offset, {"angle_deg": .703125}
    yield "short", Setup(stroke_mm=4.), 0, {}
    yield "no-return", Setup(), 0, {"retract": False}


def _evaluate(args):
    out, tag, setup, offset, kwargs = args
    report, trace = run(setup, offset, **kwargs)
    np.savez_compressed(out / f"{tag}.npz", trace=trace, columns=FIELDS)
    return {"case": tag, **report}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=Path("runs/industrial"))
    p.add_argument("--suite", choices=("smoke", "full"), default="smoke")
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    if args.workers < 1:
        p.error("workers must be positive")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    work = [(out, *case) for case in cases(args.suite)]
    (out / "nominal.xml").write_text(xml(Setup()), encoding="utf-8")
    records = dict(runtime=dict(mujoco=mujoco.__version__, numpy=np.__version__,
                                python=platform.python_version()), suite=args.suite, trials=[])
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for trial in pool.map(_evaluate, work):
            records["trials"].append(trial)
            print(f"{trial['case']:24} {trial['outcome']:16} {trial['peak_N']:7.2f} N  "
                  f"{trial['overlap_um']:7.3f} um overlap", flush=True)
    (out / "results.json").write_text(json.dumps(records, indent=2, allow_nan=False) + "\n",
                                       encoding="utf-8")


if __name__ == "__main__":
    main()
