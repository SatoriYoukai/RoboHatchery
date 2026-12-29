"""Rebuild the original paint, sheet metal and shipping graphics with Pillow 11."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DEST = Path(__file__).with_name("assets")
NAVY, INK, WHITE = "#173949", "#193440", "#f2f3e7"
YELLOW, ORANGE, BLUE = "#ffc32b", "#ed6932", "#327485"


def letter(draw, at, txt, size, color, stroke=0):
    draw.text(
        at,
        txt,
        font=ImageFont.load_default(size=size),
        anchor="mm",
        fill=color,
        stroke_width=stroke,
        stroke_fill=color,
    )


def barcode(draw, x, y, width, height):
    rng = np.random.default_rng(271)
    i = x
    while i < x + width - 4:
        t = int(rng.integers(1, 6))
        draw.rectangle((i, y, i + t - 1, y + height), fill=INK)
        i += t + int(rng.integers(2, 5))


def paint_floor():
    # One pixel corresponds to 2.60 mm of the epoxy floor.
    scale = 384
    w, h = 8 * scale, 6 * scale
    im = Image.new("RGB", (w, h), "#aebbc0")
    d = ImageDraw.Draw(im)

    def p(x, y):
        return round(w / 2 + x * scale), round(h / 2 - y * scale)

    def rect(x, y, a, b, color):
        d.rectangle([p(x - a / 2, y + b / 2), p(x + a / 2, y - b / 2)], fill=color)

    def word(x, y, s, height, color=WHITE):
        letter(d, p(x, y), s, round(height * scale), color, 1)

    for x in (-2.55, 2.55):
        rect(x, 0, 1.60, 2.20, BLUE)
        rect(x, 0, 1.51, 2.10, "#5a8491")
    rect(0, 1.98, 7, 1.64, "#87969b")
    rect(0, 0, 2.24, 0.65, "#61757d")
    for side in [-1, 1]:
        rect(0, side * 1.048, 5.9, 0.042, YELLOW)
        rect(0, side * 1.09, 5.9, 0.012, WHITE)
        rect(0, side * 0.325, 2.24, 0.032, YELLOW)
        rect(side * 1.12, 0, 0.034, 0.65, YELLOW)
        for j in range(-4, 5):
            rect(j * 0.31, side * 0.70, 0.155, 0.021, WHITE)
        for x in [-0.83, 0.83]:
            d.polygon(
                [
                    p(x + a, side * 0.7 + b)
                    for a, b in [
                        (-0.064, 0.093),
                        (0.053, 0),
                        (-0.064, -0.093),
                        (-0.009, -0.093),
                        (0.108, 0),
                        (-0.009, 0.093),
                    ]
                ],
                fill=WHITE,
            )
        for t in [-0.235, 0.235]:
            rect(side * 1.45, t, 0.42, 0.025, WHITE)
            rect(side * 1.24, t * 0.75, 0.025, 0.135, WHITE)
            rect(side * 1.66, t * 0.75, 0.025, 0.135, WHITE)
        word(side * 1.45, -0.43, "LOAD 01" if side < 0 else "DROP 02", 0.094, INK)
        rect(side * 1.735, 0, 0.04, 1.3, YELLOW)
        for k in range(-9, 10):
            y = k * 0.112
            d.polygon(
                [
                    p(side * (1.76 + a), y + b)
                    for a, b in [(0, -0.025), (0.1, 0.035), (0.1, 0.093), (0, 0.035)]
                ],
                fill=YELLOW,
            )
        word(0, side * 0.888, "AISLE  N" if side > 0 else "AISLE  S", 0.084, "#4b656e")
    # Pedestrian crossing, inspection cover and a trench drain.
    for j in range(-7, 8):
        rect(j * 0.215, -1.94, 0.106, 0.72, "#dcdfd8")
    rect(0, -1.465, 5.90, 0.03, WHITE)
    rect(0, -1.54, 5.90, 0.043, YELLOW)
    for x in [-2.41, 2.41]:
        rect(x, -1.92, 0.56, 0.56, "#73848a")
        rect(x, -1.92, 0.53, 0.53, "#97a4a8")
        for j in range(-7, 8):
            rect(x + j * 0.031, -1.92, 0.014, 0.46, "#455560")
    rect(0, 1.32, 6.3, 0.102, "#54636d")
    for i in range(-130, 131):
        rect(i * 0.024, 1.32, 0.011, 0.095, "#9da7ac")
    for i in range(-3, 4):
        rect(i * 1.16 + 0.58, 0, 0.006, 6, "#7d8a91")
        rect(0, i * 1.16, 8, 0.005, "#7d8a91")
    # Contact darkening is baked only under fixed equipment.
    mask = Image.new("L", (w, h))
    md = ImageDraw.Draw(mask)
    md.rectangle([p(-0.985, 0.233), p(0.985, -0.233)], fill=72)
    for side in (-1, 1):
        x = side * 2.36
        md.rectangle([p(x - 0.47, 0.27), p(x + 0.47, -0.27)], fill=51)
        for offset in (-0.455, 0.455):
            u = x + offset
            md.ellipse([p(u - 0.079, -0.50), p(u + 0.079, -0.66)], fill=62)
    for left, right in [(-3.29, 0.51), (2.26, 3.21)]:
        md.rectangle([p(left, 2.12), p(right, 1.63)], fill=60)
    im = Image.composite(
        Image.new("RGB", im.size, INK), im, mask.filter(ImageFilter.GaussianBlur(radius=19))
    )
    rng = np.random.default_rng(17)
    a = np.asarray(im, dtype=np.int16).copy()
    for divisor, amp in [(4, 4), (7, 2), (47, 2), (153, 3)]:
        noise = rng.normal(128, amp, (h // divisor, w // divisor)).astype("uint8")
        a += (
            np.asarray(
                Image.fromarray(noise).resize(im.size, Image.Resampling.BILINEAR), dtype=np.int16
            )
            - 128
        )[:, :, None]
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


def sheet_metal():
    im = Image.new("RGB", (1536, 384), "#274758")
    d = ImageDraw.Draw(im)
    for x in range(0, 1536, 384):
        for i in range(x + 12, x + 377, 16):
            for y in range(18, 372, 18):
                d.ellipse((i - 4, y - 3, i + 4, y + 5), fill="#5b7782")
                d.ellipse((i - 4, y - 4, i + 4, y + 4), fill="#0f2834")
        d.rectangle((x, 0, x + 6, 384), fill="#547080")
        d.rectangle((x + 371, 0, x + 380, 384), fill="#152f3f")
    for x in [192, 1344]:
        d.rectangle((x - 132, 105, x + 132, 279), fill="#dddeda")
        d.rectangle((x - 132, 105, x + 132, 145), fill=ORANGE)
        letter(d, (x, 126), "RESERVE", 26, WHITE)
        barcode(d, x - 108, 163, 218, 56)
        letter(d, (x, 247), "LH  00574", 27, INK)
    d.rounded_rectangle((496, 72, 1040, 312), radius=14, fill=WHITE)
    d.rectangle((510, 86, 1026, 298), fill=NAVY)
    letter(d, (768, 167), "A - 07", 130, WHITE, 4)
    letter(d, (768, 264), "INVENTORY", 43, YELLOW, 1)
    return im


def label():
    im = Image.new("RGB", (512, 320), WHITE)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 512, 74), fill=INK)
    letter(d, (256, 37), "LOGISTICS   /   24", 43, WHITE, 1)
    letter(d, (256, 130), "BX - 8127", 76, INK, 2)
    barcode(d, 24, 186, 460, 80)
    letter(d, (256, 294), "LOT   05    12     000741", 24, INK)
    return im


def sign(msg, bg):
    im = Image.new("RGB", (640, 160), bg)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((5, 5, 634, 154), radius=8, width=4, outline=WHITE)
    letter(d, (320, 80), msg, 96, WHITE, 2)
    return im


def shipment():
    # Side of a double-wall shipping carton, seen by the onboard camera.
    rng = np.random.default_rng(19)
    noise = rng.normal(0, 3.1, (620, 1024, 1))
    grain = rng.normal(0, 2, (1, 1024, 1))
    rgb = np.array([206, 152, 92])[None, None, :] + noise + grain
    im = Image.fromarray(np.uint8(rgb))
    d = ImageDraw.Draw(im)
    for y in (21, 593):
        d.line((0, y, 1024, y), fill="#91663d", width=3)
        d.line((0, y + 3, 1024, y + 3), fill="#dbab6a", width=2)
    for x in (86, 898):
        d.rectangle((x, 0, x + 40, 620), fill="#1a3537")
        d.rectangle((x + 4, 0, x + 7, 620), fill="#527273")
        d.rectangle((x - 4, 0, x, 620), fill="#805a37")
    d.rectangle((153, 81, 864, 188), fill=INK)
    for i in range(12):
        x = 161 + i * 55
        d.polygon([(x, 185), (x + 29, 185), (x + 72, 83), (x + 43, 83)], fill=YELLOW)
    d.rectangle((154, 218, 607, 512), fill=WHITE)
    d.rectangle((154, 218, 607, 280), fill=INK)
    letter(d, (380, 249), "PALLET   /   084", 42, WHITE, 1)
    letter(d, (380, 334), "P - 084", 80, INK, 2)
    barcode(d, 181, 388, 404, 72)
    letter(d, (380, 484), "001   084   00   127", 25, INK)
    d.rounded_rectangle((638, 223, 864, 452), radius=7, width=8, outline=INK)
    for x in [703, 798]:
        d.rectangle((x - 12, 298, x + 12, 396), fill=INK)
        d.polygon([(x, 254), (x - 36, 311), (x + 36, 311)], fill=INK)
    d.rectangle((673, 404, 828, 418), fill=INK)
    letter(d, (750, 490), "THIS SIDE UP", 29, INK, 1)
    return im


def main():
    DEST.mkdir(exist_ok=True)
    for name, im in [
        ("floor", paint_floor()),
        ("metal", sheet_metal()),
        ("label", label()),
        ("shipment", shipment()),
        ("dock", sign("DOCK  03", NAVY)),
        ("load", sign("LOAD  01", BLUE)),
        ("drop", sign("DROP  02", ORANGE)),
    ]:
        im.save(DEST / f"plant_{name}.png")


if __name__ == "__main__":
    main()
