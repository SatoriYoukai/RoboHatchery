"""A guided three-gear bench driven through tooth contacts, in SI units."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import struct
import zipfile
from pathlib import Path
from urllib.request import Request, urlopen

import mujoco as mj
import numpy as np

ARCHIVE = Path("runs/nist/ATB1-STL.zip")
URL = "https://www.nist.gov/system/files/documents/2018/02/20/taskboard_1_stl.zip"
DIGEST = "09f24f40e8f8f30b06e1d96df101a0a6c0852e03697a3ca5a28ed2a00af26e15"
SIZES = ("Small", "Medium", "Large")
TEETH = (20, 40, 60)
LOAD = 0.0015  # N m s / rad
MASS = (0.015, 0.050, 0.110)  # assumed kg, including hub
COLORS = ("0.17 0.44 0.69", "0.93 0.58 0.12", "0.18 0.63 0.47")


def tooth_profiles(archive):
    """Use one tooth from the NIST STL of each gear. Dimensions in millimetres."""
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("Please supply the original ATB1-STL.zip (see README).")
    with zipfile.ZipFile(archive) as z:
        for name, count in zip(SIZES, TEETH):
            raw = z.read(f"Gear_{name}.STL")
            points = np.array([t[3:12] for t in struct.iter_unpack("<12fH", raw[84:])])
            xyz = np.unique(points.reshape(-1, 3), axis=0)
            centre = (xyz[:, :2].max(0) + xyz[:, :2].min(0)) / 2
            x, y = (xyz[:, :2] - centre).T
            r = np.hypot(x, y)
            alpha = np.arctan2(y, x)
            tip = r > r.max() - 0.0001
            # Estimate a tip centre and check tooth periodicity on all tip vertices.
            zmean = np.exp(1j * count * alpha[tip]).mean()
            assert abs(zmean) > 0.6
            theta = np.angle(zmean) / count
            a = alpha - theta
            pitch = count * 0.5
            # Discard concave fillets to avoid filling a whole interdental gap.
            # MuJoCo contacts the convex hull of the retained vertices of ONE tooth.
            keep = (np.abs(a) < 0.42 * math.tau / count) & (r > pitch - 0.91)
            selected = np.c_[
                r * np.cos(a), r * np.sin(a), xyz[:, 2] - xyz[:, 2].max() + 5
            ][keep]
            assert selected[:, 2].min() < -4.9 and selected[:, 2].max() > 4.9
            assert selected[:, 1].min() < -0.6 and selected[:, 1].max() > 0.6
            yield centre, selected


def build(profiles, case, dt, load=LOAD):
    if case not in ("drop", "present", "missing", "blocked", "isolated"):
        raise ValueError(f"Unknown gear test {case}")
    assets, bodies = [], []
    for i, ((centre, tooth), n) in enumerate(zip(profiles, TEETH)):
        if i == 1 and case == "missing":
            continue
        verts = " ".join(f"{v:.7f}" for v in tooth.ravel())
        assets.append(
            f'<mesh name="tooth{i}" scale=".001 .001 .001" vertex="{verts}"/>'
        )
        x = (centre[1] - profiles[0][0][1]) / 1000
        slide = i == 1 and case in ("present", "drop", "blocked", "isolated")
        z = 0.013 if slide and case != "present" else 0
        mass = MASS[i]
        radius = 0.0005 * n
        iz = mass * radius**2 / 2
        ix = iz / 2 + mass * 0.010**2 / 12
        drag = [0.00002, 0.00003, load][i]
        body = [
            f'<body name="g{i}" pos="{x} 0 {z}">',
            f'<inertial pos="0 0 0" mass="{mass}" diaginertia="{ix} {ix} {iz}"/>',
        ]
        if slide:
            body.append(
                f'<joint name="guide" type="slide" axis="0 0 1" range="{-z} {0.017 - z}" damping="3" solreflimit=".0005 1" solimplimit=".99 .99 .0001"/>'
            )
        body.append(f'<joint name="j{i}" type="hinge" axis="0 0 1" damping="{drag}"/>')
        # The schematic disc and spoke are for viewing only.
        body.append(
            f'<geom type="cylinder" size="{radius - 0.0008} .0049" rgba="{COLORS[i]} 1" conaffinity="0" contype="0"/>'
        )
        body.append(
            f'<geom type="box" pos="{radius * 0.4} 0 .005" size="{radius * 0.32} .00065 .00015" rgba=".99 .99 .94 1" conaffinity="0" contype="0"/>'
        )
        for k in range(n):
            ang = (k + (0.5 if i == 1 and case != "blocked" else 0)) * math.tau / n
            mask = (
                'contype="0" conaffinity="0"' if case == "isolated" and i == 1 else ""
            )
            body.append(
                f'<geom type="mesh" mesh="tooth{i}" euler="0 0 {ang}" rgba="{COLORS[i]} 1" {mask}/>'
            )
        bodies.append("".join(body) + "</body>")
    return f"""<mujoco model="Tooth contact test">
    <compiler angle="radian" autolimits="true"/>
    <option timestep="{dt}" solver="Newton" iterations="40" tolerance="1e-12" integrator="implicitfast" ccd_tolerance="1e-10"/>
    <default><geom condim="1" solref=".00035 1" solimp=".98 .99 .0001" /></default>
    <asset>{"".join(assets)}</asset>
    <worldbody>{"".join(bodies)}</worldbody>
    <actuator><motor joint="j0" name="input_torque"/></actuator>
    </mujoco>"""


def run(profiles, case="present", dt=0.0001, sign=1, load=LOAD, dst=None):
    xml = build(profiles, case, dt, load)
    m = mj.MjModel.from_xml_string(xml)
    d = mj.MjData(m)
    assert m.nu == 1 and m.neq == 0 and m.ntendon == 0
    assert m.actuator_trnid[0, 0] == m.joint("j0").id
    j_in = m.joint("j0").id
    j_out = m.joint("j2").id
    j_mid = None if case == "missing" else m.joint("j1").id
    slider = case in ("present", "drop", "blocked", "isolated")
    reference = float(m.body("g1").pos[2]) if slider else 0.0
    drive_start = int(round(0.18 / dt))
    stop = drive_start + int(round(0.8 / dt))
    work_in = work_out = peak = peak_running = max_lift = 0.0
    engaged = [0, 0]
    start = None
    log = []
    for step in range(stop):
        if step == drive_start:
            start = d.qpos.copy()
            height = (
                1000 * (d.qpos[m.joint("guide").id] + reference) if slider else None
            )
        seconds = (step - drive_start) * dt
        # Input shaft only. No reference to any other angle, speed or contact.
        target = 8 * sign * np.clip(seconds / 0.1, 0.0, 1.0)
        d.ctrl[0] = (
            np.clip(0.001 * (target - d.qvel[j_in]), -0.003, 0.003)
            if seconds >= 0 and sign
            else 0.0
        )
        q0, q2 = d.qpos[j_in], d.qpos[j_out]
        mj.mj_step(m, d)
        if d.time < (step + 0.5) * dt or d.warning.number.any():
            raise RuntimeError(f"Invalid result in {case} at step {step}")
        if d.ncon:
            peak = max(peak, -float(d.contact.dist.min()))
            if seconds >= 0:
                peak_running = max(peak_running, -float(d.contact.dist.min()))
                ids = m.geom_bodyid[d.contact.geom]
                engaged[0] += int(np.any(ids == m.body("g0").id))
                engaged[1] += int(np.any(ids == m.body("g2").id))
        if seconds >= 0:
            work_in += d.ctrl[0] * (d.qpos[j_in] - q0)
            work_out += load * (d.qpos[j_out] - q2) ** 2 / dt
            if slider:
                max_lift = max(
                    max_lift, 1000 * abs(d.qpos[m.joint("guide").id] + reference)
                )
        if (step + 1) % round(0.005 / dt) == 0:
            log.append(
                dict(
                    time_s=d.time,
                    input_rad=d.qpos[j_in],
                    mid_rad=d.qpos[j_mid] if j_mid is not None else None,
                    output_rad=d.qpos[j_out],
                    torque_Nm=d.ctrl[0],
                    omega_out_rad_s=d.qvel[j_out],
                    load_J=work_out,
                    depth_mm=1000 * max(0.0, -float(d.contact.dist.min()))
                    if d.ncon
                    else 0.0,
                    height_mm=1000 * (d.qpos[m.joint("guide").id] + reference)
                    if slider
                    else None,
                )
            )
    q = d.qpos - start
    recipe = f"{case}_{sign:+d}_{dt * 1e6:.0f}us"
    if dst is not None:
        (dst / f"{recipe}.xml").write_text(xml, encoding="utf-8")
        with (dst / f"{recipe}.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=log[0].keys())
            writer.writeheader()
            writer.writerows(log)
    return dict(
        case=case,
        direction=sign,
        dt_us=dt * 1e6,
        height_before_drive_mm=height,
        input_rad=q[j_in],
        mid_rad=q[j_mid] if j_mid is not None else None,
        output_rad=q[j_out],
        out_in_ratio=q[j_out] / q[j_in] if abs(q[j_in]) > 1e-6 else None,
        load_mJ=1000 * work_out,
        motor_mJ=1000 * work_in,
        penetration_um=peak * 1e6,
        input_contact_steps=engaged[0],
        output_contact_steps=engaged[1],
        max_height_mm=max_lift if slider else None,
        running_penetration_um=peak_running * 1e6,
        warnings=int(sum(d.warning.number)),
    )


def functional(row):
    s = row["direction"]
    return bool(
        row["mid_rad"] is not None
        and abs(row["height_before_drive_mm"]) < 0.1
        and row["max_height_mm"] < 0.1
        and s * row["input_rad"] > 4.0
        and s * row["output_rad"] > 1.5
        and s * row["mid_rad"] < -2.2
        and abs(row["out_in_ratio"] - 1 / 3) < 0.003
        and 4 < row["load_mJ"] < row["motor_mJ"]
        and row["penetration_um"] < 10
        and row["warnings"] == 0
    )


def verify(rows):
    """Engineering regression checks chosen after pilot runs, not a reliability trial."""
    for row in rows:
        if row["warnings"] or not all(
            math.isfinite(v) for v in row.values() if isinstance(v, float)
        ):
            raise ValueError(f"invalid numerical result {row}")
        expect = row["case"] in ("drop", "present") and row["direction"] != 0
        if functional(row) != expect:
            raise ValueError(f"unexpected pass/fail {row}")
        if expect and min(row["input_contact_steps"], row["output_contact_steps"]) == 0:
            raise ValueError("no tooth contact")
        if not expect and (row["load_mJ"] > 0.001 or abs(row["output_rad"]) > 0.01):
            raise ValueError(f"negative control did work {row}")
        if row["case"] == "isolated" and row["max_height_mm"] >= 0.1:
            raise ValueError("isolated control did not seat")
        if row["case"] == "blocked" and row["height_before_drive_mm"] < 9:
            raise ValueError("misaligned gear unexpectedly seated")
        if row["direction"] and abs(row["input_rad"]) < 4:
            raise ValueError("input did not spin")
    pairs = []
    for sign in (1, -1):
        for case in ("present", "drop"):
            a, b = [r for r in rows if r["case"] == case and r["direction"] == sign]
            delta = abs(a["load_mJ"] - b["load_mJ"]) / b["load_mJ"]
            if delta > 0.01:
                raise ValueError("load work changes by over 1% on halving step")
            pairs.append(delta)
    return max(pairs)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", default=ARCHIVE, type=Path)
    parser.add_argument(
        "--download", action="store_true", help="fetch missing ATB1 archive from NIST"
    )
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if not args.archive.exists() and args.download:
        request = Request(
            URL,
            headers={
                "User-Agent": "RoboHatchery/0.2 (+https://github.com/SatoriYoukai/RoboHatchery)"
            },
        )
        with urlopen(request, timeout=90) as r:
            data = r.read(12_748_884 + 1)
        if hashlib.sha256(data).hexdigest() != DIGEST:
            raise ValueError(
                "NIST file changed. Please inspect the archive before use."
            )
        args.archive.parent.mkdir(exist_ok=True, parents=True)
        with args.archive.open("xb") as f:
            f.write(data)
    if not args.archive.is_file():
        parser.error(f"missing {args.archive}, supply --download or --archive PATH")
    profiles = list(tooth_profiles(args.archive))
    args.out.mkdir(parents=True, exist_ok=False)
    rows = []
    for dt in (0.0001, 0.00005):
        for case in ("present", "drop", "missing", "blocked", "isolated"):
            for direction in (1, -1, 0) if case == "drop" else (1, -1):
                row = run(profiles, case, dt, direction, dst=args.out)
                row["functional"] = functional(row)
                print(
                    case,
                    direction,
                    dt,
                    round(row["output_rad"], 6),
                    round(row["load_mJ"], 6),
                    row["functional"],
                    flush=True,
                )
                rows.append(row)
    summary = dict(
        mujoco=mj.__version__,
        numpy=np.__version__,
        python=platform.python_version(),
        archive_sha256=DIGEST,
        gear_centres_mm=[c.tolist() for c, _ in profiles],
        tooth_vertices=[len(v) for _, v in profiles],
        rows=rows,
    )
    summary["max_relative_work_delta"] = verify(rows)
    (args.out / "report.json").write_text(
        json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8"
    )
    print("All checks passed. Results in", args.out)


if __name__ == "__main__":
    main()
