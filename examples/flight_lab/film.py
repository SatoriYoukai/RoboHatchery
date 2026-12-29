"""Export poses and motor speeds at every integration step."""
import argparse
import json
from pathlib import Path
from examples.warehouse import world, pilot
from . import motors, run


def export(cache, fetch, out):
    out.mkdir(exist_ok=True, parents=True)
    base = world.build(1, cache, fetch)
    model = motors.build(1, cache, fetch)
    for case in run.CASES:
        if case.name not in ("delay", "delay20"):
            continue
        frames = []

        def record(m, data, drive):
            frame = dict(t=round(data.time, 6), rpm=drive.rpm.tolist(),
                         wheels=[float(data.joint(n).qpos[0]) for n in ("left", "right")])
            for name in ("cart", "bin", "cf2"):
                addr = m.jnt_qposadr[m.body(name).jntadr[0]]
                frame[name] = data.qpos[addr:addr + 7].tolist()
            frames.append(frame)

        result, _ = run.simulate(case, base, model, record)
        events = [dict(t=pilot.SAMPLE_S, event="sample")]
        if result["first_contact_s"] is not None:
            events.append(dict(t=result["first_contact_s"], event="contact",
                               geoms=result["contact_geoms"]))
        row = dict(mode=case.name, blocked=1, sample_s=pilot.SAMPLE_S,
                   flight_s=frames[-1]["t"], total_s=frames[-1]["t"], events=events,
                   motor_to_visual=list(motors.VISUAL_INDEX), frames=frames, metrics=result)
        (out / f"{case.name}.json").write_text(json.dumps(row, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path)
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--out", type=Path, default=Path("runs/warehouse/flight"))
    args = p.parse_args()
    export(args.cache, args.fetch, args.out)
