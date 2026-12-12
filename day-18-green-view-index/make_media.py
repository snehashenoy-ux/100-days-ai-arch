"""The ranked strip and the reel, from out/results.json (run segment.py first).

    ../day-05-depth-point-cloud/.venv/bin/python make_media.py        # → media/strip.jpg
    ../day-05-depth-point-cloud/.venv/bin/python make_media.py reel   # + media/reel.mp4

Strip: the five greenest streets, greenest first. Each photo is split: left half as shot, right half
with the segmentation painted on. Under it the Green View Index and a bar of what the view is made of.
Reel (1080 × 1920, 30 fps): least green first; for each street the segmentation wipes down the photo
while the numbers count up, then all five fall into the ranking.
"""
import json
import subprocess

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from segment import COLORS, NAMES

FF = imageio_ffmpeg.get_ffmpeg_exe()
BG, LIGHT, DIM = (14, 13, 12), (240, 236, 228), (150, 146, 140)
GREEN = COLORS["greenery"]
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
CITY = {"los_angeles": "Los Angeles", "trieste": "Trieste", "barcelona": "Barcelona",
        "sao_paulo": "São Paulo", "pondicherry": "Pondicherry", "new_york": "New York", "tokyo": "Tokyo",
        "oslo": "Oslo", "suburb_canada": "Canadian suburb", "uk_campus": "UK student quarter"}
SHOW = ["greenery", "sky", "cars", "people", "road", "buildings", "other"]


def font(size, bold=False):
    return ImageFont.truetype(BOLD if bold else FONT, size)


def ranked():
    res = json.load(open("out/results.json"))
    res.sort(key=lambda r: (-r["greenery"], -r["sky"]))          # ties (0 % green) go to the one with more sky
    return res


def crop_to(im, w, h):
    """Centre-crop to the aspect w:h, then resize."""
    a = w / h
    if im.width / im.height > a:
        cw = round(im.height * a)
        im = im.crop(((im.width - cw) // 2, 0, (im.width - cw) // 2 + cw, im.height))
    else:
        ch = round(im.width / a)
        im = im.crop((0, (im.height - ch) // 2, im.width, (im.height - ch) // 2 + ch))
    return im.resize((w, h), Image.LANCZOS)


def split_photo(name, w, h, wipe=1.0, split=0.5):
    """Photo with the segmentation over it. wipe 0..1 paints it in top to bottom;
    split = where the plain photo ends (0 = all painted, 1 = no paint)."""
    ph = crop_to(Image.open(f"streets/{name}.jpg").convert("RGB"), w, h)
    ov = crop_to(Image.open(f"out/{name}_overlay.jpg").convert("RGB"), w, h)
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.rectangle((round(w * split), 0, w, round(h * wipe)), fill=255)
    out = Image.composite(ov, ph, mask)
    d = ImageDraw.Draw(out)
    if 0 < split < 1:
        d.line((round(w * split), 0, round(w * split), round(h * wipe)), fill=LIGHT, width=3)
    if 0 < wipe < 1:
        d.line((round(w * split), round(h * wipe), w, round(h * wipe)), fill=LIGHT, width=4)
    return out


def bar(d, x, y, w, h, r, k=1.0):
    """Stacked bar of the view's make-up. k scales it in from the left."""
    cx = x
    for n in SHOW:
        seg = w * r[n] / 100 * k
        if seg > 0.5:
            d.rectangle((cx, y, cx + seg, y + h), fill=COLORS[n])
        cx += seg


def legend(d, x, y, size=22, cols=4, colw=150):
    f = font(size)
    for i, n in enumerate(SHOW):
        cx, cy = x + (i % cols) * colw, y + (i // cols) * (size + 14)
        d.rectangle((cx, cy + 4, cx + size - 6, cy + size - 2), fill=COLORS[n])
        d.text((cx + size + 2, cy - 2), n, font=f, fill=DIM)


# ---------------------------------------------------------------- strip
def strip():
    res = ranked()[:5]                                            # the five greenest
    CW, PH, GAP, M = 520, 780, 40, 80
    W = M * 2 + CW * 5 + GAP * 4
    H = 1560
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    d.text((M, 60), "Green View Index", font=font(76, True), fill=LIGHT)
    d.text((M, 160), "How much of the view from the middle of the street is leaves. "
                     "SegFormer (ADE20K) labels every pixel.", font=font(32), fill=DIM)
    legend(d, W - M - 4 * 170, 90, 26, 4, 170)
    for i, r in enumerate(res):
        x, y = M + i * (CW + GAP), 260
        c.paste(split_photo(r["name"], CW, PH), (x, y))
        y += PH + 30
        d.text((x, y), f"{i + 1}", font=font(64, True), fill=GREEN if i == 0 else LIGHT)
        d.text((x + 70, y + 8), CITY[r["name"]], font=font(44, True), fill=LIGHT)
        y += 100
        d.text((x, y), f"{r['greenery']:.1f}%", font=font(96, True), fill=GREEN)
        d.text((x, y + 110), "green view", font=font(28), fill=DIM)
        y += 170
        bar(d, x, y, CW, 34, r)
        y += 56
        d.text((x, y), f"sky {r['sky']:.0f}%   cars {r['cars']:.1f}%   road {r['road']:.0f}%",
               font=font(28), fill=DIM)
    c.save("media/strip.jpg", quality=92)
    print("media/strip.jpg", c.size)


# ---------------------------------------------------------------- reel
W, H, FPS = 1080, 1920, 30


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def header(d, sub):
    d.text((60, 90), "DAY 18 / 100  ·  GREEN VIEW INDEX", font=font(28), fill=DIM)
    d.text((60, 136), sub, font=font(52, True), fill=LIGHT)


def street_frame(r, t, rank, total):
    """One street, t in seconds from its start (3.2 s)."""
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    header(d, "How green is your street?")
    wipe = ss(0.35, 1.6, t)
    pw, ph = 960, 1200
    c.paste(split_photo(r["name"], pw, ph, wipe, 0.0), (60, 250))
    k = ss(0.6, 2.0, t)
    y = 1490
    d.text((60, y), CITY[r["name"]], font=font(64, True), fill=LIGHT)
    g = f"{r['greenery'] * k:.1f}%"
    gw = d.textlength(g, font=font(120, True))
    d.text((W - 60 - gw, y - 40), g, font=font(120, True), fill=GREEN)
    d.text((W - 60 - d.textlength("green", font=font(30)), y + 96), "green", font=font(30), fill=DIM)
    bar(d, 60, y + 160, W - 120, 40, r, k)
    d.text((60, y + 222), f"sky {r['sky'] * k:.0f}%    cars {r['cars'] * k:.1f}%    "
                          f"road {r['road'] * k:.0f}%    buildings {r['buildings'] * k:.0f}%",
           font=font(30), fill=DIM)
    d.text((W - 60 - d.textlength(f"{rank}/{total}", font=font(28)), 96), f"{rank}/{total}",
           font=font(28), fill=DIM)
    return c


def ranking_frame(res, t):
    """All five drop into rank order, greenest on top."""
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    header(d, "Ranked by green view")
    rh, gap, y0 = 290, 26, 250
    for i, r in enumerate(res):
        k = ss(0.15 * (4 - i), 0.15 * (4 - i) + 0.6, t)           # last place lands first, the winner last
        y = y0 + i * (rh + gap) + (1 - k) * 120
        if k <= 0:
            continue
        th = split_photo(r["name"], 220, rh, 1.0, 0.5)
        c.paste(th, (60, int(y)))
        col = GREEN if i == 0 else LIGHT
        d.text((310, y + 10), f"{i + 1}  {CITY[r['name']]}", font=font(50, True), fill=col)
        d.text((310, y + 84), f"{r['greenery']:.1f}% green", font=font(64, True), fill=GREEN)
        bar(d, 310, y + 186, W - 370, 30, r, k)
        d.text((310, y + 230), f"sky {r['sky']:.0f}%   cars {r['cars']:.1f}%", font=font(26), fill=DIM)
    return c


def reel():
    res = ranked()[:5]
    order = list(reversed(res))                                   # least green first: the winner comes last
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19",
                            "-preset", "slow", "-movflags", "+faststart", "media/reel.mp4"], stdin=subprocess.PIPE)
    n = 0
    cover = None
    for i, r in enumerate(order):
        for f in range(round(3.2 * FPS)):
            fr = street_frame(r, f / FPS, len(order) - i, len(order))
            enc.stdin.write(fr.tobytes())
            n += 1
    for f in range(round(5.0 * FPS)):
        fr = ranking_frame(res, f / FPS)
        if f == round(3.0 * FPS):
            cover = fr
        enc.stdin.write(fr.tobytes())
        n += 1
    enc.stdin.close()
    enc.wait()
    cover.save("media/reel_cover.jpg", quality=90)
    print(f"media/reel.mp4: {n / FPS:.1f} s")


if __name__ == "__main__":
    import sys
    strip()
    if "reel" in sys.argv:                                        # make_media.py reel
        reel()
