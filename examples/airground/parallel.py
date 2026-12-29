"""Start the cart and aircraft together. Delay one immutable range report."""

import argparse
import json
from pathlib import Path

import mujoco as mj

from robotfoundry.menagerie import REVISION, load_scene
from .ground import DT, drive, occupancy, plant
from .run import CF, survey_flight

DELAYS_MS = (0, 1000, 2000, 3000, 4000)
TICK_MS = round(DT * 1000)


def trial(block, pose, sample_tick, delay_ms):
    """Measure at the scheduled time. Only the received list reaches the cart."""
    if delay_ms < 0 or delay_ms % TICK_MS:
        raise ValueError(f"Delay must be a nonnegative multiple of {TICK_MS} ms")
    model, data = plant(block)
    packet = {"delay_ms": delay_ms, "arrival_s": None}

    def receive(tick):
        if tick == sample_tick:
            lanes, ranges = occupancy(model, data, pose)
            packet.update(message=lanes, ranges_north_south_m=ranges)
        if tick == sample_tick + delay_ms // TICK_MS:
            packet["arrival_s"] = round(tick * DT, 3)
            return packet["message"]
        return None

    result = drive(model, data, [], receive=receive)
    return {**packet, **result}


def compare(cache=None, fetch=False, delays=DELAYS_MS):
    if not delays or len(set(delays)) != len(delays):
        raise ValueError("Specify one or more distinct delays")
    pose, flight = survey_flight(load_scene(CF, cache=cache, fetch=fetch))
    # The flight has two equal phases. Sense at the end of the first.
    duration = flight["duration_s"]
    tick = round(duration / (2 * DT))
    sample_s = round(tick * DT, 3)
    report = dict(mujoco=mj.__version__, aircraft=CF, revision=REVISION,
                  survey_pose_m=pose.round(6).tolist(), sample_s=sample_s,
                  flight_s=duration, delays_ms=list(delays), layouts=[])
    traces = {}
    for block in (1, -1, 0):
        local = drive(*plant(block), [], receive=lambda _: None)
        traces[f"{block}_local"] = local.pop("trace")
        trials = []
        for delay in delays:
            row = trial(block, pose, tick, delay)
            traces[f"{block}_{delay}ms"] = row.pop("trace")
            row["total_s"] = max(duration, row["ground_s"])
            row["saving_vs_local_s"] = round(local["ground_s"] - row["total_s"], 3)
            trials.append(row)

        # A separate cart waits at the fork. In this static layout the same rays
        # should give the same result there as in the moving-cart world.
        model, data = plant(block)
        lanes, ranges = occupancy(model, data, pose)
        if any(t["message"] != lanes or t["ranges_north_south_m"] != ranges for t in trials):
            raise RuntimeError("Waiting and moving carts yielded different observations")
        waiting = drive(model, data, lanes)
        traces[f"{block}_wait"] = waiting.pop("trace")
        for row in trials:
            departure = sample_s + row["delay_ms"] / 1000
            row["wait_for_packet_total_s"] = round(max(duration, departure + waiting["ground_s"]), 3)
        report["layouts"].append(dict(
            actual_block=block, local=local, waiting_cart=waiting,
            serial_zero_delay_s=round(duration + waiting["ground_s"], 3), simultaneous=trials,
        ))
    return report, traces


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path)
    parser.add_argument("--fetch", action="store_true", help="Fetch missing verified aircraft files")
    parser.add_argument("--delays-ms", nargs="+", type=int, default=DELAYS_MS)
    parser.add_argument("--out", type=Path, default=Path("runs/airground"))
    args = parser.parse_args()
    try:
        report, traces = compare(args.cache, args.fetch, args.delays_ms)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.out.mkdir(parents=True, exist_ok=True)
    for name, obj in [("parallel", report), ("parallel-traces", traces)]:
        (args.out / f"{name}.json").write_text(
            json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("block  delay_ms   local_s   together_s   wait_s   packet_action")
    passed = True
    for layout in report["layouts"]:
        passed &= layout["local"]["passed"] and layout["waiting_cart"]["passed"]
        for row in layout["simultaneous"]:
            passed &= row["passed"]
            print(f"{layout['actual_block']:5d} {row['delay_ms']:9d} "
                  f"{layout['local']['ground_s']:9.2f} {row['total_s']:12.2f} "
                  f"{row['wait_for_packet_total_s']:8.2f}   {row['packet_action']}")
    if not passed:
        raise SystemExit("Cart check failed. Inspect parallel.json.")


if __name__ == "__main__":
    main()
