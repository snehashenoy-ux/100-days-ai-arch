"""Day 20 · 9:16 reel in the Galapagos editor's own look: an old-Mac desktop with three windows.

    ../day-09-sun-hours-advisor/.venv/bin/python make_reel.py            # media/reel.mp4 + reel_cover.jpg
    ../day-09-sun-hours-advisor/.venv/bin/python make_reel.py --stills 1 8 13

  notes window   sage panel + Georgia Italic, like the editor's blog pane: the hook and each beat
  viewport       Rhino-style front view of the facade (glass coloured by summer kWh/m²), command line,
                 status bar with the live numbers
  Galapagos      redrawn from out/evaluations.csv: fitness bands per generation, the generation's
                 genomes as parallel coordinates, a daylight/heat map, the top-10 list with striped bars
  captures       real screenshots of the editor (media/captures/) for the settings, the species record
                 behind the plot twist, and the actual run at the end

Beats: hook (random gen-0 facades) → the trade-off → generations 0–9 → plot twist: the winner was gen 0
→ it moved the glass under the balcony → part 1 of 2. Every facade and number is from the real run
(out/frames.json is dumped from Grasshopper by gh/dump_designs.py). The previous blueprint-style reel
is make_reel_blueprint.py.
"""
import argparse
import csv
import json
import statistics as st
import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).parent
W, H, FPS = 1080, 1920, 30
F = "/System/Library/Fonts/"
geneva = lambda s: ImageFont.truetype(F + "LucidaGrande.ttc", s)      # Aqua-era UI font; Geneva mis-spaces at these sizes
monaco = lambda s: ImageFont.truetype(F + "Monaco.ttf", s)
georgia_i = lambda s: ImageFont.truetype(F + "Supplemental/Georgia Italic.ttf", s)
times = lambda s: ImageFont.truetype(F + "Supplemental/Times New Roman.ttf", s)

# palette sampled from the Galapagos editor
DESK, DESK2 = (176, 180, 188), (168, 172, 181)
WIN, TITLE, LINE = (217, 217, 217), (236, 236, 234), (150, 150, 150)
PANEL, GRIDC = (237, 237, 237), (222, 222, 222)
YELLOW, ORANGE, HATCH, MEANC = (250, 226, 104), (245, 175, 61), (214, 128, 40), (150, 40, 20)
LAV, LAV_D = (160, 160, 228), (40, 40, 110)
SAGE, SAGE_H, SAGE_T = (232, 241, 222), (205, 219, 190), (48, 65, 31)
LINK, RED = (60, 60, 200), (206, 70, 48)
BAR_L, BAR_D = (214, 236, 160), (120, 160, 70)
INK = (30, 30, 30)
HEAT_RAMP = [(75, 107, 169), (115, 147, 202), (170, 200, 247), (193, 213, 208), (245, 239, 103),
             (252, 230, 74), (239, 156, 21), (234, 123, 0), (234, 74, 0), (234, 38, 0)]

# window rectangles (x0, y0, x1, y1); everything that matters stays above y≈1540 (caption overlay)
NOTES = (40, 70, 1040, 380)
VIEW = (40, 400, 1040, 890)
GAL = (40, 915, 1040, 1545)
T_HOOK, T_PROB, T_EVO, T_TWIST, T_RES, T_OUT, T_END = 0.0, 2.4, 5.0, 11.4, 14.6, 17.4, 20.0


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def ramp(cs, t):
    t = min(0.999, max(0.0, t)) * (len(cs) - 1)
    k = int(t)
    a, b = cs[k], cs[min(k + 1, len(cs) - 1)]
    return tuple(int(a[i] + (b[i] - a[i]) * (t - k)) for i in range(3))


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ------------------------------------------------------------------ window chrome
def window(im, box, title, shadow=True):
    x0, y0, x1, y1 = box
    if shadow:
        sh = Image.new("L", (W, H), 0)
        ImageDraw.Draw(sh).rounded_rectangle([x0 + 6, y0 + 10, x1 + 6, y1 + 12], 14, fill=110)
        im.paste((40, 40, 50), mask=sh.filter(ImageFilter.GaussianBlur(10)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(box, 12, fill=WIN, outline=LINE, width=1)
    d.rounded_rectangle([x0 + 1, y0 + 1, x1 - 1, y0 + 38], 11, fill=TITLE)
    d.rectangle([x0 + 1, y0 + 26, x1 - 1, y0 + 38], fill=TITLE)
    d.line([(x0, y0 + 38), (x1, y0 + 38)], fill=(200, 200, 200))
    for k in range(3):
        cx = x0 + 22 + k * 22
        d.ellipse([cx - 7, y0 + 12, cx + 7, y0 + 26], fill=(208, 208, 208), outline=(170, 170, 170))
    d.text(((x0 + x1) / 2, y0 + 19), title, font=geneva(19), fill=(110, 110, 110), anchor="mm")


def desktop():
    im = Image.new("RGB", (W, H), DESK)
    d = ImageDraw.Draw(im)
    for y in range(0, H, 4):                      # soft old-Mac stipple
        for x in range((y // 4) % 2 * 4, W, 8):
            d.rectangle([x, y, x + 3, y + 3], fill=DESK2)
    d.rectangle([0, 0, W, 40], fill=(246, 246, 246))
    d.line([(0, 40), (W, 40)], fill=(120, 120, 120))
    d.text((28, 20), "Rhino   File   Edit   View   Galapagos", font=geneva(21), fill=INK, anchor="lm")
    d.text((W - 28, 20), "Day 20 / 100", font=geneva(21), fill=INK, anchor="rm")
    d.text((40, H - 70), "@sneha.computes · 100 days · 1 tool a day", font=geneva(22), fill=(60, 60, 70))
    for k, name in enumerate(("facade.gh", "evaluations.csv", "reel.mp4", "Trash")):
        ix, iy = 120 + k * 230, 1640
        if name == "Trash":
            d.rectangle([ix - 26, iy - 34, ix + 26, iy + 34], fill=(232, 232, 236), outline=(70, 70, 80), width=2)
            for j in range(-14, 16, 10):
                d.line([(ix + j, iy - 24), (ix + j, iy + 26)], fill=(120, 120, 130), width=2)
            d.rectangle([ix - 32, iy - 44, ix + 32, iy - 34], fill=(210, 210, 216), outline=(70, 70, 80), width=2)
        else:
            d.polygon([(ix - 30, iy - 40), (ix + 14, iy - 40), (ix + 30, iy - 24), (ix + 30, iy + 40), (ix - 30, iy + 40)],
                      fill=(252, 252, 252), outline=(70, 70, 80))
            d.polygon([(ix + 14, iy - 40), (ix + 14, iy - 24), (ix + 30, iy - 24)], fill=(210, 210, 216), outline=(70, 70, 80))
            for j in range(4):
                d.line([(ix - 20, iy - 10 + j * 11), (ix + 20, iy - 10 + j * 11)], fill=(160, 160, 170), width=2)
        tw = d.textlength(name, font=geneva(20))
        d.rectangle([ix - tw / 2 - 6, iy + 50, ix + tw / 2 + 6, iy + 76], fill=(250, 250, 250))
        d.text((ix, iy + 63), name, font=geneva(20), fill=INK, anchor="mm")
    window(im, NOTES, "Notes — day 20")
    window(im, VIEW, "Front — facade.3dm")
    window(im, GAL, "Galapagos Editor")
    return im


# ------------------------------------------------------------------ data
def load():
    rows = list(csv.DictReader(open(HERE / "out" / "evaluations.csv")))
    run = [r for r in rows if r["time"] >= "2026-12-18T19:12"]
    rec = [{"f": float(r["fitness"]), "d": float(r["daylight_pct"]), "h": float(r["heat_kwh"]),
            "a": [float(r["a%02d" % i]) for i in range(12)]} for r in run]
    rest = rec[60:]
    n = len(rest)
    chunks = [rec[:60]] + [rest[round(k * n / 9):round((k + 1) * n / 9)] for k in range(9)]
    gens = []
    for c in chunks:
        fs = sorted(x["f"] for x in c)
        q = lambda p: fs[min(len(fs) - 1, int(p * len(fs)))]
        gens.append({"pop": c, "min": fs[0], "max": fs[-1], "q25": q(0.25), "q75": q(0.75),
                     "mean": st.mean(fs), "best": max(c, key=lambda x: x["f"])})
    frames = {f["id"]: f for f in json.load(open(HERE / "out" / "frames.json"))}
    meta = json.load(open(HERE / "out" / "replay_meta.json"))
    return rec, gens, frames, meta


# ------------------------------------------------------------------ viewport
VX0, VZ0, VPX = 120, 822, 70           # x = 0 m at px 120, z = 3.0 m at px 822, 70 px/m
Z_LO, Z_HI = 3.0, 8.0


def ex(x):
    return VX0 + x * VPX


def ez(z):
    return VZ0 - (z - Z_LO) * VPX


def viewport(im, fr):
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = VIEW
    d.rectangle([x0 + 10, y0 + 80, x1 - 10, y1 - 44], fill=(198, 201, 205))
    for gx in range(int(x0 + 10), int(x1 - 10), 25):
        d.line([(gx, y0 + 80), (gx, y1 - 44)], fill=(190, 193, 197))
    for gy in range(int(y0 + 80), int(y1 - 44), 25):
        d.line([(x0 + 10, gy), (x1 - 10, gy)], fill=(190, 193, 197))
    top, bot = y0 + 80, y1 - 44
    d.rectangle([ex(0), max(top, ez(Z_HI)), ex(12), min(bot, ez(Z_LO))], fill=(214, 214, 210), outline=(120, 120, 120))
    for c in range(6):                                    # storeys above/below, ghosted
        xa = c * 2 + 0.55
        d.rectangle([ex(xa), max(top, ez(Z_HI)), ex(xa + 0.9), ez(7.4)], outline=(165, 165, 165), width=2)
    d.rectangle([ex(0), ez(7.0), ex(12), ez(3.5)], fill=(240, 240, 236), outline=(90, 90, 90))
    for gx0, gz0, gx1, gz1, v in fr["glass"]:
        d.rectangle([ex(gx0), ez(gz1), ex(gx1), ez(gz0)], fill=ramp(HEAT_RAMP, v / 600.0))
    d.rectangle([ex(-0.25), ez(7.18), ex(12.25), ez(7.0)], fill=(70, 70, 76))
    d.rectangle([ex(-0.25), ez(3.5), ex(12.25), ez(3.36)], fill=(120, 120, 126))
    d.text((ex(12), ez(7.18) - 6), "0.8 m balcony", font=geneva(18), fill=(50, 50, 55), anchor="rb")
    # legend
    lx, ly = ex(0), ez(Z_LO) + 4
    for i in range(240):
        d.line([(lx + i, ly), (lx + i, ly + 10)], fill=ramp(HEAT_RAMP, i / 240))
    d.text((lx + 250, ly + 5), "0–600 kWh/m² · Jun–Sep sun on the glass", font=geneva(17), fill=(40, 40, 45), anchor="lm")


def command_line(d, s):
    x0, y0, x1, _ = VIEW
    d.rectangle([x0 + 10, y0 + 46, x1 - 10, y0 + 74], fill=(255, 255, 255), outline=(170, 170, 170))
    d.text((x0 + 18, y0 + 60), s, font=monaco(19), fill=INK, anchor="lm")


def status_bar(d, fr, base):
    x0, _, x1, y1 = VIEW
    d.rectangle([x0 + 10, y1 - 40, x1 - 10, y1 - 10], fill=(246, 246, 246), outline=(170, 170, 170))
    s = "Daylight %.2f %%   Heat %s kWh" % (fr["daylight"], "{:,.0f}".format(fr["heat"]))
    d.text((x0 + 18, y1 - 25), s, font=monaco(20), fill=INK, anchor="lm")
    if base:
        dd = 100 * (fr["daylight"] / base["daylight"] - 1)
        dh = 100 * (fr["heat"] / base["heat"] - 1)
        d.text((x1 - 18, y1 - 25), "vs start  %+.0f %% light  %+.0f %% heat" % (dd, dh), font=monaco(20),
               fill=(30, 120, 40) if dh < 0 else RED, anchor="rm")


# ------------------------------------------------------------------ notes window (hook + beats)
def notes(d, line1, line2, sub, a2=1.0):
    x0, y0, x1, y1 = NOTES
    d.rectangle([x0 + 10, y0 + 46, x1 - 10, y1 - 10], fill=SAGE, outline=(190, 200, 180))
    d.rectangle([x0 + 10, y0 + 46, x1 - 10, y0 + 230], fill=SAGE_H)
    d.line([(x0 + 10, y0 + 230), (x1 - 10, y0 + 230)], fill=(150, 165, 135), width=2)
    d.text((x0 + 34, y0 + 60), line1, font=georgia_i(72), fill=SAGE_T)
    if a2 > 0:
        d.text((x0 + 34, y0 + 140), line2, font=georgia_i(72), fill=lerp(SAGE_H, (150, 40, 20), a2))
    d.text((x0 + 34, y0 + 250), sub, font=times(30), fill=LINK)
    w = d.textlength(sub, font=times(30))
    d.line([(x0 + 34, y0 + 284), (x0 + 34 + w, y0 + 284)], fill=LINK, width=1)


# ------------------------------------------------------------------ Galapagos editor, redrawn
def button(d, box, label, enabled=True, icon=None):
    d.rounded_rectangle(box, 7, fill=(250, 250, 250) if enabled else (238, 238, 238), outline=(185, 185, 185))
    col = INK if enabled else (175, 175, 175)
    tx = box[0] + 14
    if icon == "play":
        cy = (box[1] + box[3]) / 2
        d.polygon([(tx, cy - 9), (tx, cy + 9), (tx + 15, cy)], fill=(230, 140, 40) if enabled else (230, 200, 170))
        tx += 26
    if icon == "stop":
        cy = (box[1] + box[3]) / 2
        d.line([(tx, cy - 8), (tx + 16, cy + 8)], fill=(230, 140, 40) if enabled else (240, 200, 170), width=5)
        d.line([(tx, cy + 8), (tx + 16, cy - 8)], fill=(230, 140, 40) if enabled else (240, 200, 170), width=5)
        tx += 26
    d.text((tx, (box[1] + box[3]) / 2), label, font=geneva(20), fill=col, anchor="lm")


def tabs(d, active):
    cx, y = (GAL[0] + GAL[2]) / 2, GAL[1] + 50
    d.rounded_rectangle([cx - 160, y, cx + 160, y + 30], 7, fill=(225, 225, 225), outline=(195, 195, 195))
    for k, name in enumerate(("Options", "Solvers", "Record")):
        bx = cx - 160 + k * 107
        if name == active:
            d.rounded_rectangle([bx + 2, y + 2, bx + 105, y + 28], 6, fill=(250, 250, 250), outline=(200, 200, 200))
        d.text((bx + 53, y + 15), name, font=geneva(19), fill=INK, anchor="mm")


def galapagos(im, gens, rec, k, frac, running=True):
    """Solvers tab at generation k (frac = how much of generation k's population is in)."""
    d = ImageDraw.Draw(im, "RGBA")
    gx0, gy0, gx1, gy1 = GAL
    tabs(d, "Solvers")
    button(d, [gx0 + 16, gy0 + 92, gx0 + 226, gy0 + 126], "Start Solver", enabled=not running, icon="play")
    button(d, [gx0 + 240, gy0 + 92, gx0 + 440, gy0 + 126], "Stop Solver", enabled=running, icon="stop")
    # --- fitness chart
    cx0, cy0, cx1, cy1 = gx0 + 14, gy0 + 136, gx1 - 14, gy0 + 290
    d.rectangle([cx0, cy0, cx1, cy1], fill=PANEL, outline=(120, 120, 120))
    for yy in range(cy0 + 20, cy1, 20):
        d.line([(cx0, yy), (cx1, yy)], fill=GRIDC)
    lo = min(g["min"] for g in gens)
    hi = max(g["max"] for g in gens)
    X = lambda i: cx0 + 8 + i * (cx1 - cx0 - 60) / 10.0
    Y = lambda f: cy1 - 6 - (cy1 - cy0 - 12) * (f - lo) / (hi - lo)
    upto = gens[:k + 1]
    if len(upto) > 1:
        xs = [X(i) for i in range(len(upto))]
        d.polygon([(x, Y(g["max"])) for x, g in zip(xs, upto)] + [(x, Y(g["min"])) for x, g in reversed(list(zip(xs, upto)))], fill=YELLOW)
        d.polygon([(x, Y(g["q75"])) for x, g in zip(xs, upto)] + [(x, Y(g["q25"])) for x, g in reversed(list(zip(xs, upto)))], fill=ORANGE)
        for x in range(int(xs[0]) + 16, int(xs[-1]), 9):       # hatching in the lower band
            i = min(len(upto) - 2, int((x - xs[0]) / (xs[1] - xs[0])))
            t = (x - xs[i]) / (xs[1] - xs[0])
            a = Y(upto[i]["q25"] + (upto[i + 1]["q25"] - upto[i]["q25"]) * t)
            b = Y(upto[i]["min"] + (upto[i + 1]["min"] - upto[i]["min"]) * t)
            d.line([(x, a), (x - 14, b)], fill=HATCH + (150,), width=1)
        d.line([(x, Y(g["mean"])) for x, g in zip(xs, upto)], fill=MEANC, width=3)
    # current generation column
    d.rectangle([X(k) - 12, cy0 + 1, X(k) + 12, cy1 - 1], fill=LAV + (150,), outline=LAV_D)
    for i in range(10):
        d.text((X(i), cy1 + 12), str(i), font=geneva(15), fill=(60, 60, 60), anchor="mm")
    # --- display row
    ry = gy0 + 314
    d.text((gx0 + 18, ry + 14), "Display", font=geneva(19), fill=INK, anchor="lm")
    for j, c in enumerate(((230, 120, 40), (235, 140, 70), (200, 140, 110), (150, 150, 150))):
        d.ellipse([gx0 + 110 + j * 40, ry + 2, gx0 + 134 + j * 40, ry + 26], fill=c, outline=(110, 110, 110))
    button(d, [gx1 - 160, ry - 2, gx1 - 16, ry + 30], "Reinstate", enabled=not running)
    # --- bottom panels
    by0, by1 = gy0 + 352, gy1 - 16
    p1, p2, p3 = (gx0 + 14, gx0 + 300), (gx0 + 306, gx0 + 640), (gx0 + 646, gx1 - 14)
    pop = gens[k]["pop"][:max(1, int(len(gens[k]["pop"]) * frac))]
    seen = [x for g in gens[:k] for x in g["pop"]]
    # daylight / heat map
    d.rectangle([p1[0], by0, p1[1], by1], fill=PANEL, outline=(150, 150, 150))
    for xx in range(p1[0], p1[1], 22):
        d.line([(xx, by0), (xx, by1)], fill=GRIDC)
    for yy in range(by0, by1, 22):
        d.line([(p1[0], yy), (p1[1], yy)], fill=GRIDC)
    MX = lambda v: p1[0] + 12 + (p1[1] - p1[0] - 24) * (v - 1.4) / (3.2 - 1.4)
    MY = lambda v: by1 - 12 - (by1 - by0 - 24) * (v - 3600) / (8300 - 3600)
    for x in seen:
        d.ellipse([MX(x["d"]) - 3, MY(x["h"]) - 3, MX(x["d"]) + 3, MY(x["h"]) + 3], fill=(150, 150, 150, 150))
    for x in pop:
        d.ellipse([MX(x["d"]) - 5, MY(x["h"]) - 5, MX(x["d"]) + 5, MY(x["h"]) + 5], fill=(20, 20, 20))
    b = max(seen + pop, key=lambda x: x["f"])
    bx, byy = MX(b["d"]), MY(b["h"])
    d.line([(bx - 8, byy - 8), (bx + 8, byy + 8)], fill=RED, width=3)
    d.line([(bx - 8, byy + 8), (bx + 8, byy - 8)], fill=RED, width=3)
    d.text((p1[0] + 8, by1 - 8), "more daylight >", font=geneva(15), fill=(90, 90, 90), anchor="lb")
    d.text((p1[0] + 8, by0 + 6), "^ more heat", font=geneva(15), fill=(90, 90, 90))
    # genomes as parallel coordinates
    d.rectangle([p2[0], by0, p2[1], by1], fill=PANEL, outline=(150, 150, 150))
    AX = lambda i: p2[0] + 14 + i * (p2[1] - p2[0] - 28) / 11.0
    AY = lambda v: by1 - 12 - (by1 - by0 - 24) * (v - 0.05) / 0.8
    for i in range(12):
        d.line([(AX(i), by0), (AX(i), by1)], fill=GRIDC, width=2)
    if pop:
        top_ = [AY(max(x["a"][i] for x in pop)) for i in range(12)]
        bot_ = [AY(min(x["a"][i] for x in pop)) for i in range(12)]
        d.polygon([(AX(i), top_[i]) for i in range(12)] + [(AX(i), bot_[i]) for i in reversed(range(12))],
                  fill=LAV + (170,), outline=LAV_D)
        for x in pop:
            d.line([(AX(i), AY(x["a"][i])) for i in range(12)], fill=(30, 30, 40, 70), width=2)
        gb = max(pop, key=lambda x: x["f"])
        d.line([(AX(i), AY(gb["a"][i])) for i in range(12)], fill=(10, 10, 10), width=5)
    # top-8 list with striped bars
    d.rectangle([p3[0], by0, p3[1], by1], fill=(250, 250, 250), outline=(150, 150, 150))
    uniq = {}                                             # elites get re-scored: one row per genome
    for x in seen + pop:
        uniq[tuple(x["a"])] = x
    ranked = sorted(uniq.values(), key=lambda x: -x["f"])[:8]
    rh = (by1 - by0) / 8.0
    for j, x in enumerate(ranked):
        ry0 = by0 + j * rh
        if j % 2:
            d.rectangle([p3[0] + 1, ry0, p3[1] - 1, ry0 + rh], fill=(236, 236, 236))
        d.text((p3[0] + 10, ry0 + rh / 2), "%.5f" % x["f"], font=geneva(19), fill=INK, anchor="lm")
        bx0, bx1 = p3[0] + 120, p3[1] - 8
        d.rounded_rectangle([bx0, ry0 + 5, bx1, ry0 + rh - 5], int(rh / 2) - 5, fill=BAR_L, outline=(70, 70, 70))
        seg = (bx1 - bx0 - 16) / 12.0
        for i, v in enumerate(x["a"]):
            sx = bx0 + 8 + i * seg
            d.rectangle([sx + 2, ry0 + 9, sx + seg - 2, ry0 + rh - 9], fill=lerp(BAR_L, BAR_D, v))


def capture_over(im, path, label, t_in):
    """A real screenshot of the editor, dropped onto the Galapagos window."""
    cap = Image.open(path).convert("RGB")
    gx0, gy0, gx1, gy1 = GAL
    h = gy1 - gy0 - 20
    w = int(cap.width * h / cap.height)
    cap = cap.resize((w, h), Image.LANCZOS)
    a = ease(t_in / 0.35)
    off = int((1 - a) * 60)
    x, y = int((gx0 + gx1 - w) / 2), gy0 + 10 + off
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rectangle([x + 8, y + 12, x + w + 8, y + h + 12], fill=int(120 * a))
    im.paste((30, 30, 40), mask=sh.filter(ImageFilter.GaussianBlur(12)))
    im.paste(Image.blend(im.crop((x, y, x + w, y + h)), cap, a), (x, y))
    d = ImageDraw.Draw(im)
    tw = d.textlength(label, font=geneva(19)) + 24
    d.rounded_rectangle([x + w - tw - 10, y + h - 44, x + w - 10, y + h - 12], 6, fill=(255, 250, 205), outline=(120, 110, 60))
    d.text((x + w - tw / 2 - 10, y + h - 28), label, font=geneva(19), fill=INK, anchor="mm")


def alert(im, t_in, idx, ev):
    a = ease(t_in / 0.25)
    if a <= 0:
        return
    bw, bh = 820, 300
    x0 = int((W - bw) / 2)
    y0 = int(VIEW[1] + 120 + (1 - a) * 40)
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 8, y0 + 14, x0 + bw + 8, y0 + bh + 14], 14, fill=int(140 * a))
    im.paste((20, 20, 30), mask=sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], 14, fill=(244, 244, 244), outline=(110, 110, 110), width=2)
    # caution icon
    ix, iy = x0 + 70, y0 + 92
    d.polygon([(ix, iy - 46), (ix - 48, iy + 38), (ix + 48, iy + 38)], fill=(250, 210, 60), outline=(120, 90, 20))
    d.text((ix, iy + 8), "!", font=geneva(52), fill=INK, anchor="mm")
    d.text((x0 + 150, y0 + 44), "Plot twist.", font=geneva(40), fill=INK)
    d.text((x0 + 150, y0 + 104), "The winner was in Generation 0.", font=geneva(30), fill=INK)
    d.text((x0 + 150, y0 + 148), "Facade #%d of %d, a random guess." % (idx, ev), font=geneva(24), fill=(70, 70, 70))
    d.text((x0 + 150, y0 + 180), "9 more generations never beat it.", font=geneva(24), fill=(70, 70, 70))
    d.rounded_rectangle([x0 + bw - 170, y0 + bh - 70, x0 + bw - 30, y0 + bh - 26], 10, fill=(70, 130, 230), outline=(40, 80, 170))
    d.text((x0 + bw - 100, y0 + bh - 48), "OK", font=geneva(24), fill=(255, 255, 255), anchor="mm")


# ------------------------------------------------------------------ timeline
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", type=float, nargs="*")
    args = ap.parse_args()
    rec, gens, frames, meta = load()
    base, best = frames["start"], frames["best"]
    caps = HERE / "media" / "captures"
    ev, idx = meta["evaluations"], meta["best_index"]
    BG = desktop()
    pop_gain = lambda k: 100 * (gens[k]["mean"] / gens[0]["mean"] - 1)

    def gen_at(t):
        p = (t - T_EVO) / (T_TWIST - T_EVO - 0.4)
        x = max(0.0, min(0.999, p)) * 10
        return int(x), x - int(x)

    def render(t):
        im = BG.copy()
        d = ImageDraw.Draw(im)
        if t < T_PROB:
            fid = meta["random_ids"][int(t * 7) % len(meta["random_ids"])]
            notes(d, "I let evolution", "design my facade.", "Galapagos · 12 genes · a south facade in Barcelona",
                  ease((t - 0.3) / 0.3))
            viewport(im, frames[fid])
            command_line(d, "Command: _Galapagos  > Start Solver")
            status_bar(d, frames[fid], None)
            galapagos(im, gens, rec, 0, min(1.0, 0.15 + t / T_PROB))
        elif t < T_EVO:
            notes(d, "More glass =", "more light + more heat.", "12 windows, 5–85 % open each · fitness = light − heat",
                  ease((t - T_PROB - 0.3) / 0.3))
            viewport(im, base)
            command_line(d, "Command: _SetFitness  daylight up, heat down")
            status_bar(d, base, None)
            galapagos(im, gens, rec, 0, 1.0)
            capture_over(im, caps / "galapagos_options.jpg", "the real settings", t - T_PROB - 0.6)
        elif t < T_TWIST:
            k, frac = gen_at(t)
            notes(d, "Generation %d" % k, "population fitness %+.0f %%" % pop_gain(k),
                  "%d facades tested · black line = the generation's best" % sum(len(g["pop"]) for g in gens[:k + 1]))
            viewport(im, frames["g%d" % k])
            command_line(d, "Command: _Galapagos  > generation %d of 9 ..." % k)
            status_bar(d, frames["g%d" % k], base)
            galapagos(im, gens, rec, k, max(0.2, frac * 1.4))
        elif t < T_RES:
            notes(d, "…wait.", "", "#%d of %d" % (idx, ev))
            viewport(im, best)
            command_line(d, "Command: _Reinstate  best genome")
            status_bar(d, best, base)
            galapagos(im, gens, rec, 9, 1.0, running=False)
            capture_over(im, caps / "galapagos_record.jpg", "real record: the winner tops the first generation", t - T_TWIST)
            alert(im, t - T_TWIST - 0.5, idx, ev)
        elif t < T_OUT:
            notes(d, "It moved the glass", "under the balcony.", "top row 54 % open · bottom row 36 % · same glass area",
                  ease((t - T_RES - 0.3) / 0.3))
            viewport(im, best)
            command_line(d, "Command: _Reinstate  best genome")
            status_bar(d, best, base)
            galapagos(im, gens, rec, 9, 1.0, running=False)
        else:
            notes(d, "Part 1 of 2.", "Is −7 % the best deal?", "next: plot all %d facades as a trade-off curve" % ev,
                  ease((t - T_OUT - 0.3) / 0.3))
            viewport(im, best)
            command_line(d, "Command: _Galapagos  > solver stopped")
            status_bar(d, best, base)
            galapagos(im, gens, rec, 9, 1.0, running=False)
            capture_over(im, caps / "galapagos_solvers.jpg", "the actual run", t - T_OUT - 0.4)
        return im

    out = HERE / "media"
    if args.stills:
        for s in args.stills:
            render(s).save(out / ("still_%04.1f.jpg" % s), quality=90)
        return
    n = int(T_END * FPS)
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart",
                          str(out / "reel.mp4")], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for i in range(n):
        p.stdin.write(render(i / FPS).tobytes())
    p.stdin.close()
    p.wait()
    render(T_RES + 1.2).save(out / "reel_cover.jpg", quality=92)
    print("wrote media/reel.mp4 (%d frames) and media/reel_cover.jpg" % n)


if __name__ == "__main__":
    main()
