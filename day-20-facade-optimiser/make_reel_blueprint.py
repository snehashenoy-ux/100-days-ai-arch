"""Day 20 · 9:16 reel (Day 09 look: blueprint navy, Impact + Menlo).

    python3 make_reel.py              # media/reel.mp4 + media/reel_cover.jpg
    python3 make_reel.py --stills 1 6 14

Structure (from what performs on #computationaldesign / parametric-facade reels: the hook is on
screen in the first frame, the facade is already moving, live numbers, a "Day N" series label and
an open loop to part 2):

  0.0–2.2  hook     "I let evolution design my facade", generation-1 facades flicker
  2.2–4.6  problem  more glass = more daylight AND more summer heat
  4.4–10.4 evolve   generation counter, each generation's best facade, population fitness rising
  10.4–13.4 twist   the winner was a random gen-0 design; evolution never beat it
  13.4–18.6 result  what it did (glass under the balcony), part 1 of 2, open loop to Day 21

All facades and numbers are real: out/frames.json is dumped from the Grasshopper definition
(gh/dump_designs.py), out/evaluations.csv is the Galapagos log.
"""
import argparse
import csv
import json
import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
W, H, FPS = 1080, 1920, 30
PAPER, INK, DIM, RULE, GRID = (10, 22, 38), (207, 230, 255), (143, 180, 219), (60, 106, 153), (20, 43, 71)
ACC = (255, 107, 61)
DISPLAY = "/System/Library/Fonts/Supplemental/Impact.ttf"
MONO = "/System/Library/Fonts/Menlo.ttc"
M = 60

f_huge = ImageFont.truetype(DISPLAY, 118)
f_disp = ImageFont.truetype(DISPLAY, 100)
f_big = ImageFont.truetype(DISPLAY, 92)
f_mid = ImageFont.truetype(DISPLAY, 60)
f_hud = ImageFont.truetype(MONO, 30)
f_lab = ImageFont.truetype(MONO, 26)
f_small = ImageFont.truetype(MONO, 22)

# facade elevation panel: x 0..12 m, z 2.4..8.6 m at 80 px/m
EL = (M, 480)
EPX = 80
Z_LO, Z_HI = 2.4, 8.6
# floor plan panel: 12 x 6 m at 40 px/m (lower 20 % of the frame is left for Instagram's caption overlay)
PL = (300, 1094)
PPX = 40

HEAT_RAMP = [(75, 107, 169), (115, 147, 202), (170, 200, 247), (193, 213, 208), (245, 239, 103),
             (252, 230, 74), (239, 156, 21), (234, 123, 0), (234, 74, 0), (234, 38, 0)]
DAY_RAMP = [(14, 30, 52), (30, 70, 120), (70, 130, 200), (150, 200, 245), (230, 245, 255), (255, 244, 190)]

T_HOOK, T_PROB, T_EVO, T_TWIST, T_RES, T_OUT, T_END = 0.0, 2.2, 4.4, 10.4, 13.4, 16.2, 18.6


def ramp(colors, t):
    t = min(0.999, max(0.0, t)) * (len(colors) - 1)
    k = int(t)
    a, b = colors[k], colors[min(k + 1, len(colors) - 1)]
    f = t - k
    return tuple(int(a[i] + (b[i] - a[i]) * f) for i in range(3))


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def mix(c, a):
    return tuple(int(PAPER[i] + (c[i] - PAPER[i]) * min(max(a, 0), 1)) for i in range(3))


def text(d, xy, s, font, fill=INK, anchor="la", alpha=1.0):
    if alpha > 0:
        d.text(xy, s, font=font, fill=mix(fill, alpha), anchor=anchor)


def background():
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=GRID)
    d.rectangle([24, 24, W - 25, H - 25], outline=RULE, width=2)
    return im


BG = background()


def ex(x):
    return EL[0] + x * EPX


def ez(z):
    return EL[1] + (Z_HI - z) * EPX


def draw_design(fr):
    """Elevation + floor plan of one design, on a transparent-free layer the size of the canvas."""
    im = BG.copy()
    d = ImageDraw.Draw(im)
    # --- elevation: storeys above and below, faint
    wall_dim, wall = (34, 58, 88), (150, 174, 200)
    d.rectangle([ex(0), ez(Z_HI), ex(12), ez(Z_LO)], fill=wall_dim)
    for z0 in (0.0, 7.0):
        for c in range(6):
            x0 = c * 2 + 0.55
            za, zb = max(z0 + 0.4, Z_LO), min(z0 + 2.6, Z_HI)      # clip to the panel
            if zb - za > 0.15:
                d.rectangle([ex(x0), ez(zb), ex(x0 + 0.9), ez(za)], outline=(52, 84, 120), width=2)
    # our storey
    d.rectangle([ex(0), ez(7.0), ex(12), ez(3.5)], fill=wall)
    for x0, z0, x1, z1, v in fr["glass"]:
        d.rectangle([ex(x0), ez(z1), ex(x1), ez(z0)], fill=ramp(HEAT_RAMP, v / 600.0))
    # balcony slab edge + floor slab
    d.rectangle([ex(-0.2), ez(7.2), ex(12.2), ez(7.0)], fill=INK)
    d.rectangle([ex(-0.2), ez(3.5), ex(12.2), ez(3.35)], fill=(90, 120, 155))
    d.rectangle([ex(0), ez(Z_HI), ex(12), ez(Z_LO)], outline=INK, width=2)
    # --- floor plan: where the daylight lands (facade at the top edge)
    for x0, y0, x1, y1, v in fr["floor"]:
        d.rectangle([PL[0] + x0 * PPX, PL[1] + y0 * PPX, PL[0] + x1 * PPX, PL[1] + y1 * PPX],
                    fill=ramp(DAY_RAMP, v / 22.0))
    # facade line with the openings marked in plan
    d.line([(PL[0], PL[1]), (PL[0] + 12 * PPX, PL[1])], fill=wall, width=7)
    for i, a in enumerate(fr["a"][:6]):
        w = 2.0 * a ** 0.5
        cx = i * 2 + 1
        d.line([(PL[0] + (cx - w / 2) * PPX, PL[1]), (PL[0] + (cx + w / 2) * PPX, PL[1])], fill=(170, 220, 255), width=8)
    d.rectangle([PL[0], PL[1], PL[0] + 12 * PPX, PL[1] + 6 * PPX], outline=INK, width=2)
    return im


def chrome(d, t, alpha=1.0):
    text(d, (M, 70), "DAY 20 / 100", f_hud, INK)
    text(d, (W - M, 70), "AI × ARCHITECTURE", f_hud, DIM, anchor="ra")
    text(d, (M, ez(Z_HI) - 44), "SOUTH FACADE · BARCELONA · SUMMER HEAT ON THE GLASS", f_small, DIM)
    # heat legend
    lx, ly = W - M - 300, ez(Z_LO) + 18
    for i in range(300):
        d.line([(lx + i, ly), (lx + i, ly + 14)], fill=ramp(HEAT_RAMP, i / 300))
    text(d, (lx, ly + 22), "0", f_small, DIM)
    text(d, (lx + 300, ly + 22), "600 kWh/m²", f_small, DIM, anchor="ra")
    text(d, (ex(12) - 8, ez(7.2) - 30), "0.8 m balcony", f_small, INK, anchor="ra")
    text(d, (PL[0], PL[1] - 36), "FLOOR PLAN · WHERE DAYLIGHT LANDS", f_small, DIM)
    text(d, (W - M, H - 92), "100 days · 1 tool a day", f_lab, DIM, anchor="ra")
    text(d, (M, H - 92), "@sneha.computes", f_lab, DIM)


def counters(d, fr, base, y, label_alpha=1.0, show_delta=True):
    dl, ht = fr["daylight"], fr["heat"]
    text(d, (M, y), "DAYLIGHT (sky view)", f_lab, DIM, alpha=label_alpha)
    text(d, (W / 2 + 20, y), "SUMMER HEAT ON GLASS", f_lab, DIM, alpha=label_alpha)
    text(d, (M, y + 40), "%.2f %%" % dl, f_big, INK)
    text(d, (W / 2 + 20, y + 40), "{:,.0f} kWh".format(ht), f_big, INK)
    if show_delta and base:
        dd = 100 * (dl / base["daylight"] - 1)
        dh = 100 * (ht / base["heat"] - 1)
        text(d, (M, y + 150), "%+.0f%% vs start" % dd, f_lab, ACC if dd < 0 else (120, 220, 140))
        text(d, (W / 2 + 20, y + 150), "%+.0f%% vs start" % dh, f_lab, (120, 220, 140) if dh < 0 else ACC)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", type=float, nargs="*")
    args = ap.parse_args()
    frames = {f["id"]: f for f in json.load(open(HERE / "out" / "frames.json"))}
    meta = json.load(open(HERE / "out" / "replay_meta.json"))
    gens = meta["generations"]                      # [{"gen", "best_id", "best_fitness"}]
    base = frames["start"]
    best = frames["best"]
    random_ids = meta["random_ids"]
    cache = {}

    def layer(fid):
        if fid not in cache:
            cache[fid] = draw_design(frames[fid])
        return cache[fid]

    means = [g["mean_fitness"] for g in gens]
    m_lo, m_hi = min(means), max(means)
    pop_gain = 100 * (means[-1] / means[0] - 1)
    ev = meta["evaluations"]

    def gen_at(t):
        p = (t - T_EVO) / (T_TWIST - T_EVO - 0.5)
        return min(len(gens) - 1, int(max(p, 0) * len(gens)))

    def render(t):
        if t < T_PROB:                               # hook: random generation-0 facades flicker
            fid = random_ids[int(t * 7) % len(random_ids)]
        elif t < T_EVO:
            fid = "start"
        elif t < T_TWIST:
            fid = gens[gen_at(t)]["best_id"]
        else:
            fid = "best"
        im = layer(fid).copy()
        d = ImageDraw.Draw(im)
        chrome(d, t)
        if t < T_PROB:
            text(d, (M, 150), "I LET EVOLUTION", f_huge, INK, alpha=ease(t / 0.25))
            text(d, (M, 278), "DESIGN MY FACADE", f_huge, ACC, alpha=ease((t - 0.35) / 0.3))
            text(d, (M, 1352), "GEN 0 · 60 random facades", f_hud, DIM)
            counters(d, frames[fid], None, 1440, show_delta=False)
        elif t < T_EVO:
            text(d, (M, 150), "MORE GLASS =", f_disp, INK)
            text(d, (M, 262), "MORE LIGHT + MORE HEAT", f_disp, ACC, alpha=ease((t - T_PROB - 0.4) / 0.4))
            text(d, (M, 1352), "start: every window 45 % open", f_hud, DIM)
            counters(d, base, None, 1440, show_delta=False)
        elif t < T_TWIST:
            k = gen_at(t)
            g = gens[k]
            text(d, (M, 150), "GENERATION", f_disp, INK)
            text(d, (M, 262), "%d" % g["gen"], f_huge, ACC)
            text(d, (W - M, 160), "%d facades tested" % g["evaluated"], f_hud, DIM, anchor="ra")
            text(d, (W - M, 205), "Galapagos · 12 genes", f_hud, DIM, anchor="ra")
            # mean fitness of the population, rising
            cx0, cy0, cw, ch = W - M - 360, 262, 360, 150
            d.rectangle([cx0, cy0, cx0 + cw, cy0 + ch], outline=RULE, width=2)
            pts = [(cx0 + cw * i / (len(gens) - 1), cy0 + ch - 10 - (ch - 20) * (means[i] - m_lo) / (m_hi - m_lo))
                   for i in range(k + 1)]
            if len(pts) > 1:
                d.line(pts, fill=ACC, width=5)
            d.ellipse([pts[-1][0] - 7, pts[-1][1] - 7, pts[-1][0] + 7, pts[-1][1] + 7], fill=ACC)
            text(d, (cx0, cy0 + ch + 8), "population fitness %+.0f%%" % (100 * (means[k] / means[0] - 1)), f_small, DIM)
            text(d, (M, 1352), "best of this generation", f_hud, DIM)
            counters(d, frames[g["best_id"]], base, 1440)
        elif t < T_RES:
            a = ease((t - T_TWIST) / 0.3)
            text(d, (M, 150), "PLOT TWIST:", f_disp, INK, alpha=a)
            text(d, (M, 262), "THE WINNER WAS GEN 0", f_disp, ACC, alpha=ease((t - T_TWIST - 0.5) / 0.3))
            text(d, (M, 1352), "a random guess, #%d of %d" % (meta["best_index"], ev), f_hud, ACC, alpha=a)
            text(d, (M, 1394), "9 more generations never beat it", f_hud, DIM, alpha=ease((t - T_TWIST - 1.0) / 0.3))
            if t > T_TWIST + 1.6:
                counters(d, best, base, 1440)
        else:
            a = ease((t - T_RES) / 0.3)
            text(d, (M, 150), "IT MOVED THE GLASS", f_disp, INK, alpha=a)
            text(d, (M, 262), "UNDER THE BALCONY", f_disp, ACC, alpha=ease((t - T_RES - 0.4) / 0.3))
            if t >= T_OUT:
                text(d, (M, 1352), "PART 1 OF 2 · next: plot all %d." % ev, f_hud, ACC)
                text(d, (M, 1394), "is -7 % heat the best trade-off?", f_hud, INK)
            else:
                text(d, (M, 1352), "top row 54 % open · bottom row 36 %", f_hud, DIM)
            counters(d, best, base, 1440)
        return im

    out = HERE / "media"
    out.mkdir(exist_ok=True)
    if args.stills:
        for s in args.stills:
            render(s).save(out / ("still_%04.1f.jpg" % s), quality=90)
        return
    n = int(T_END * FPS)
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart",
                          str(out / "reel.mp4")], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for i in range(n):
        p.stdin.write(render(i / FPS).tobytes())
    p.stdin.close()
    p.wait()
    render(T_TWIST + 2.4).save(out / "reel_cover.jpg", quality=92)
    print("wrote media/reel.mp4 (%d frames) and media/reel_cover.jpg" % n)


if __name__ == "__main__":
    main()
