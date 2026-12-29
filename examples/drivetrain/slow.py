"""Slow guided insertion. Run from the repository root as a Python module."""

import argparse
import json
import math
import platform
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from xml.etree import ElementTree as ET
from urllib.request import Request, urlopen
import hashlib

import mujoco as mj
import numpy as np
from . import gears


def trial(params):
    archive, phase, us, policy, powered, friction, shift = params
    dt = us * 1e-6
    profiles = list(gears.tooth_profiles(archive))
    root = ET.fromstring(gears.build(profiles, "drop", dt))
    if friction is not None:
        default = root.find("default/geom")
        default.set("condim", "3")
        default.set("friction", f"{friction} .005 .0001")
    if shift:
        body = root.find('.//body[@name="g1"]')
        x = float(body.attrib["pos"].split()[0])
        body.set("pos", f"{x + shift * 0.001} 0 0.013")
    actuator = root.find("actuator")
    ET.SubElement(
        actuator,
        "motor",
        joint="guide",
        name="limited_support",
        ctrllimited="true",
        ctrlrange="0 .60",
    )
    if policy == "tool":
        ET.SubElement(actuator, "motor", joint="j1", name="temporary_idler_tool")
    m = mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"))
    if m.neq or m.ntendon or m.joint("j2").id in m.actuator_trnid[:, 0]:
        raise RuntimeError("Output must be driven only by tooth contact")
    trace = []
    plot = phase == 4.5 and us == 100 and powered
    d = mj.MjData(m)

    i, j, k, h = [m.joint(n).id for n in ("j0", "j1", "j2", "guide")]
    d.qpos[j] = math.radians(phase)  # Initial geometry only.

    def height_mm():
        return 1000 * (d.qpos[h] + m.body("g1").pos[2])

    # Search window, then input-only operation. Release axial support at 1.98 s.
    start, stop, test, end = [round(t / dt) for t in (0.78, 1.38, 2.13, 2.93)]
    peak = peak_run = peak_search = 0.0
    support = peak_force = peak_speed = support_work = 0.0
    first_speed = None
    motor = work = search_abs = search_angle = 0.0
    entered = None
    out_pre = tail = search_duration = 0.0
    for n in range(end):
        if n == start:
            initial = height_mm()
            latched = gate = round(initial, 2) > 9.90
            search_at = d.qpos.copy()
        if n == test:
            pos = d.qpos.copy()
            drive_height = height_mm()
            kinetic_mJ = 0.5e3 * sum(
                m.body(f"g{ii}").inertia[2] * d.qvel[idx] ** 2
                for ii, idx in enumerate((i, j, k))
            )
        if start <= n < stop and n % round(0.001 / dt) == 0:
            if round(height_mm(), 2) < 9.90:
                latched = False
                if gate and entered is None:
                    entered = (n - start) * dt
        d.ctrl[:] = 0.0
        if n < round(1.98 / dt):
            if n % round(0.001 / dt) == 0:
                support = max(
                    0.0, min(0.60, 0.050 * 9.81 - 3 * 0.020 + 6 * (-0.020 - d.qvel[h]))
                )
            d.ctrl[1] = support
            peak_force = max(peak_force, support)
        if start <= n < stop and latched and policy == "tool":
            d.ctrl[2] = 2.0e-5
            search_duration += dt
        if n >= test and powered:
            target = 8 * min(1.0, (n - test) * dt / 0.1)
            d.ctrl[0] = max(-0.003, min(0.003, 0.001 * (target - d.qvel[i])))
        a, b, c = d.qpos[i], d.qpos[j], d.qpos[k]
        z_before = d.qpos[h]
        v_before = d.qvel[h]
        mj.mj_step(m, d)
        support_work += d.ctrl[1] * (d.qpos[h] - z_before)
        peak_speed = max(peak_speed, abs(d.qvel[h]))
        if d.ncon and first_speed is None:
            first_speed = v_before
        if d.time < (n + 0.5) * dt or d.warning.number.any():
            raise RuntimeError(f"Invalid step {n}, {phase} deg, {us} us")
        depth = -float(d.contact.dist.min()) * 1e6 if d.ncon else 0.0
        peak = max(peak, depth)
        if start <= n < test:
            peak_search = max(peak_search, depth)
            search_abs += abs(d.ctrl[0] * (d.qpos[i] - a))
            if policy == "tool":
                search_abs += abs(d.ctrl[2] * (d.qpos[j] - b))
            idx = j if policy == "tool" else i
            search_angle = max(search_angle, abs(d.qpos[idx] - search_at[idx]))
            out_pre += gears.LOAD * (d.qpos[k] - c) ** 2 / dt
        if n >= test:
            peak_run = max(peak_run, depth)
            motor += d.ctrl[0] * (d.qpos[i] - a)
            work += gears.LOAD * (d.qpos[k] - c) ** 2 / dt
            tail = max(tail, abs(height_mm()))
        if n >= test and (np.any(d.ctrl[1:]) or d.qfrc_actuator[k] != 0):
            raise RuntimeError("Drive must only power the input")
        if plot and (n + 1) % round(0.01 / dt) == 0:
            trace.append(
                [round(d.time, 2), round(height_mm(), 5), round(work * 1000, 7)]
            )
    q = d.qpos - pos
    ratio = q[k] / q[i] if abs(q[i]) > 1e-6 else None
    operational = bool(
        abs(drive_height) < 0.1
        and tail < 0.1
        and q[i] > 4
        and q[j] < -2.2
        and q[k] > 1.5
        and abs(ratio - 1 / 3) < 0.003
        and 4 < work * 1000 < motor * 1000
        and peak_run < 10
    )
    return trace, dict(
        friction=friction,
        shift_mm=shift,
        peak_speed_mm_s=1000 * peak_speed,
        first_speed_mm_s=1000 * first_speed if first_speed is not None else None,
        peak_force_N=peak_force,
        support_mJ=support_work * 1000,
        phase_deg=phase,
        dt_us=us,
        policy=policy,
        motor_on=powered,
        initial_height_mm=initial,
        entered_s=entered,
        tool_s=search_duration,
        search_peak_deg=math.degrees(search_angle),
        search_abs_mJ=1000 * search_abs,
        pre_load_mJ=1000 * out_pre,
        rot_energy_at_drive_mJ=kinetic_mJ,
        predrive_height_mm=drive_height,
        max_height_during_drive_mm=tail,
        input_rad=q[i],
        idler_rad=q[j],
        output_rad=q[k],
        ratio=ratio,
        load_mJ=work * 1000,
        motor_mJ=motor * 1000,
        peak_um=peak,
        search_peak_um=peak_search,
        drive_peak_um=peak_run,
        transmits=operational,
        strict=operational and peak < 10,
    )


def cases(archive):
    for us in (100, 50, 25):
        phases = (4.5, -0.09, 0.09)
        for angle in phases + ((0, -0.90, 0.90, -0.18, 0.18) if us != 25 else ()):
            for mode in ("wait", "tool"):
                yield archive, angle, us, mode, True, None, 0
        for angle in phases:
            yield archive, angle, us, "tool", False, None, 0
        for mu, x in ((0.1, 0), (None, -0.05), (None, 0.05)):
            yield archive, 4.5, us, "tool", True, mu, x


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=gears.ARCHIVE)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.download and not args.archive.exists():
        request = Request(
            gears.URL,
            headers={
                "User-Agent": "RoboHatchery/0.2 (+https://github.com/SatoriYoukai/RoboHatchery)"
            },
        )
        with urlopen(request, timeout=90) as f:
            data = f.read(12_748_885)
        if hashlib.sha256(data).hexdigest() != gears.DIGEST:
            raise ValueError("NIST archive changed")
        args.archive.parent.mkdir(exist_ok=True, parents=True)
        with args.archive.open("xb") as f:
            f.write(data)
    if not args.archive.exists():
        parser.error("Provide --download or --archive PATH")
    args.out.mkdir(exist_ok=False, parents=True)
    rows, traces = [], []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for trace, row in pool.map(trial, cases(args.archive)):
            if trace:
                traces.append(dict(index=len(rows), samples=trace))
            rows.append(row)
            print(
                len(rows),
                row["phase_deg"],
                row["dt_us"],
                row["policy"],
                row["strict"],
                flush=True,
            )
    report = dict(
        mujoco=mj.__version__,
        numpy=np.__version__,
        python=platform.python_version(),
        archive_sha256=gears.DIGEST,
        rows=rows,
    )
    (args.out / "slow.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (args.out / "traces.json").write_text(
        json.dumps(traces, allow_nan=False), encoding="utf-8"
    )
    for r in rows:
        expect = (
            r["motor_on"]
            and r["friction"] is None
            and r["shift_mm"] == 0
            and (r["policy"] == "tool" or r["phase_deg"] == 0)
        )
        if r["strict"] != expect or (
            not r["motor_on"] and (r["load_mJ"] > 0.001 or abs(r["output_rad"]) > 0.01)
        ):
            raise ValueError(f"Regression mismatch: {r}")
    print("All 56 outcomes matched this model's reference classifications.")


if __name__ == "__main__":
    main()
