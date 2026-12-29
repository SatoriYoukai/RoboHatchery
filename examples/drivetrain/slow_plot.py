"""Render the 4.5 degree, 100 microsecond comparison as a static SVG."""

import argparse
import json
from pathlib import Path


def render(folder):
    rows = json.loads((folder / "slow.json").read_text(encoding="utf-8"))["rows"]
    traces = json.loads((folder / "traces.json").read_text(encoding="utf-8"))
    entries = [(rows[t["index"]], t["samples"]) for t in traces]
    assert all(r["dt_us"] == 100 and r["phase_deg"] == 4.5 for r, _ in entries)
    assert [(r["policy"], r["friction"], r["shift_mm"]) for r, _ in entries] == [
        ("wait", None, 0),
        ("tool", None, 0),
        ("tool", 0.1, 0),
        ("tool", None, -0.05),
        ("tool", None, 0.05),
    ]
    ink, muted, green, amber, line = (
        "#132f3b",
        "#496273",
        "#007666",
        "#b86711",
        "#d2dedf",
    )
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 565" width="1080" height="565">',
        "<title>Guided lowering and temporary idler torque. Height and measured load work.</title>",
        '<rect width="1080" height="565" fill="#f8faf9"/>',
    ]

    def text(x, y, label, size=17, color=ink, w=400, anchor="start"):
        svg.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-family="sans-serif" font-size="{size}" font-weight="{w}" text-anchor="{anchor}">{label}</text>'
        )

    def rule(x, y, x2, y2, c=line):
        svg.append(f'<line x1="{x}" y1="{y}" x2="{x2}" y2="{y2}" stroke="{c}"/>')

    text(36, 48, "Can a small twist seat the idler?", 31, ink, 700)
    text(
        36,
        80,
        "4.5° initial offset    /    100 µs physics step    /    20 µN·m tool torque when triggered",
        18,
        muted,
    )
    rule(36, 100, 1044, 100)
    text(36, 141, "Idler height above seat (mm)", 21, ink, 700)
    text(560, 141, "Work absorbed by load (mJ)", 21, ink, 700)
    x = lambda t: 75 + t * 197
    y = lambda h: 407 - h * 15
    for h in [0, 5, 10, 13]:
        rule(75, y(h), x(2.13), y(h))
        text(64, y(h) + 5, h, 15, muted, 400, "end")
    for t in [0, 0.78, 1.38, 2.13]:
        rule(x(t), 194, x(t), 410)
        text(x(t), 433, f"{t:g}", 15, muted, 400, "middle")
    text(275, 459, "Time (s)", 15, muted, 400, "middle")
    for idx, color in [(1, green), (0, amber)]:
        pts = " ".join(
            f"{x(t):.1f},{y(h):.1f}" for t, h, _ in entries[idx][1] if t <= 2.13
        )
        svg.append(
            f'<polyline points="{pts}" stroke="{color}" stroke-width="3.5" fill="none"/>'
        )
    text(478, 243, "Lower only", 16, amber, 700, "end")
    text(487, 358, "Lower + twist", 16, green, 700, "end")
    t0 = 0.78
    t1 = t0 + entries[1][0]["tool_s"]
    rule(x(t0), 181, x(t1), 181, green)
    for t in (t0, t1):
        rule(x(t), 176, x(t), 186, green)
    text(x(t1) + 9, 187, f"Tool on for {t1 - t0:.3f} s", 15, green, 700)
    rule(528, 124, 528, 465)
    labels = [
        "Lower only",
        "Lower + twist",
        "Twist, μ = 0.1",
        "Twist, −0.05 mm",
        "Twist, +0.05 mm",
    ]
    for idx, ((r, _), label) in enumerate(zip(entries, labels)):
        yy = 198 + idx * 56
        color = green if r["strict"] else amber
        text(560, yy + 6, label, 16)
        svg.append(
            f'<rect x="720" y="{yy - 10}" width="238" height="20" rx="2" fill="#e3e9e8"/>'
        )
        length = 238 * r["load_mJ"] / 6
        svg.append(
            f'<rect x="720" y="{yy - 10}" width="{length:.3f}" height="20" fill="{color}"/>'
        )
        text(1042, yy + 6, f"{r['load_mJ']:.3f}", 17, color, 700, "end")
    text(560, 457, "Passive load measured from 2.13 to 2.93 s", 15, muted)
    rule(36, 482, 1044, 482)
    text(
        36,
        515,
        "Only the centered, normal-contact model seats with the tool in this comparison.",
        18,
        ink,
        700,
    )
    text(
        36,
        543,
        "Each counterexample changes one setting. Horizontal shifts move only the idler. Values rounded.",
        16,
        muted,
    )
    svg.append("</svg>")
    return "\n".join(svg) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(render(args.results), encoding="utf-8")
