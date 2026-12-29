"""Draw the sensitivity figure from a recorded matrix. Requires Pillow."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def chart(report, out):
    rows = {r["case"]: r for r in report["trials"]}
    cases = [
        ("Baseline", "d12700-u50-dt100"),
        ("Half timestep", "d12700-u50-dt50"),
        ("Twice the faces", "double-faces-u50"),
        ("Higher friction", "high-friction-u50"),
        ("Softer contact", "soft-contact-u50"),
    ]
    im = Image.new("RGB", (1440, 868), "#f4f8f8")
    d = ImageDraw.Draw(im)
    ink, light, blue = "#11273d", "#547083", "#34688c"
    teal, red = "#057b72", "#c34d35"

    def label(x, y, txt, size, color=ink, bold=False, anchor="lm"):
        names = (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold else
                 ("segoeui.ttf", "DejaVuSans.ttf"))
        for name in names:
            try:
                font = ImageFont.truetype(name, size)
                break
            except OSError:
                pass
        else:
            font = ImageFont.load_default(size=size)
        d.text((x, y), txt, fill=color, font=font, anchor=anchor)

    d.rectangle((0, 0, 1440, 204), ink)
    label(64, 46, "ROBOHATCHERY    /    INSERTION STUDY", 22, "#62d5c5", True)
    label(64, 105, "Can the same pin pass and fail?", 55, "white", True)
    label(66, 167, "50 µm offset    /    12.5 µm radial clearance    /    One parameter changed per row",
          27, "#c5dce5")
    label(64, 263, "Condition", 29, bold=True)
    label(374, 263, "Contact force (N)", 29, bold=True)
    label(894, 263, "Overlap (µm)", 29, bold=True)
    for i, (title, key) in enumerate(cases):
        row, y = rows[key], 365 + 81 * i
        if i % 2 == 0:
            d.rectangle((42, y - 39, 1398, y + 39), "white")
        label(64, y, title, 28, bold=i == 0)
        for x, value, color, scale in [
            (374, row["peak_N"], teal if row["outcome"] == "completed" else red, 17),
            (894, row["overlap_um"], red if row["overlap_fraction"] > 1 else blue, 22)
        ]:
            d.rectangle((x, y - 12, x + 373, y + 12), "#dfebec")
            d.rectangle((x, y - 12, x + round(scale*value), y + 12), color)
            label(x+470, y, f"{value:.2f}", 26, color, True, "rm")
    for x, text in [(374 + 17*17, "17 N cutoff"), (894 + 22*12.5, "12.5 µm gap")]:
        label(x, 305, text, 22, light, True, "mm")
        for y in range(327, 725, 11):
            d.line((x, y, x, y+6), ink, width=2)
    label(64, 776, "Runs stop on the first sample at or above 17 N. Soft contact can mask excessive overlap.",
          25, ink, True)
    label(64, 821, "MuJoCo 3.3.7    /    Uncalibrated simulation    /    The values do not certify a physical fit.",
          23, light)
    out.parent.mkdir(exist_ok=True, parents=True)
    im.save(out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", type=Path, default=Path("catalog/results/industrial-fit.json"))
    p.add_argument("--out", type=Path, default=Path("runs/industrial-fit.png"))
    args = p.parse_args()
    chart(json.loads(args.report.read_text(encoding="utf-8")), args.out)
