"""Day 09 · axonometric render of the block + sun hours, and the before/after card.
Plain PIL painter's algorithm, same look as the website and the Day 08 reel."""
import math
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import massing

PAPER, INK, DIM, RULE, GRID = (10, 22, 38), (207, 230, 255), (143, 180, 219), (60, 106, 153), (20, 43, 71)
ACCENT = (255, 107, 61)
DISPLAY = "/System/Library/Fonts/Supplemental/Impact.ttf"   # stand-in for Archivo Black
MONO = "/System/Library/Fonts/Menlo.ttc"                   # stand-in for IBM Plex Mono

# Ladybug's default legend colours
LB = np.array([(75, 107, 169), (115, 147, 202), (170, 200, 247), (193, 213, 208), (245, 239, 103),
               (252, 230, 74), (239, 156, 21), (234, 123, 0), (234, 74, 0), (234, 38, 0)], float)
H_MAX = 10.0


def colour(h):
    t = np.clip(h / H_MAX, 0, 1) * (len(LB) - 1)
    i = np.minimum(t.astype(int), len(LB) - 2)
    f = (t - i)[..., None]
    return LB[i] * (1 - f) + LB[i + 1] * f


def colors_255(hours):
    return [tuple(int(v) for v in c) + (255,) for c in colour(np.asarray(hours))]


# ------------------------------------------------------------------ 3D → 2D
def _split(q, size):
    a, b, c, d = map(np.array, q)
    nu = max(1, math.ceil(np.linalg.norm(b - a) / size))
    nv = max(1, math.ceil(np.linalg.norm(d - a) / size))
    P = lambda u, v: a + (b - a) * u + (d - a) * v + (a - b + c - d) * u * v
    return [[P(i / nu, j / nv), P((i + 1) / nu, j / nv), P((i + 1) / nu, (j + 1) / nv), P(i / nu, (j + 1) / nv)]
            for i in range(nu) for j in range(nv)]


def render_view(result, size=(1000, 1000), az=105, el=56, scale=5.6, ss=2):
    """Axonometric (orthographic) view of the block, its neighbours and the sun-hours cells."""
    W, H = size[0] * ss, size[1] * ss
    az_r, el_r = math.radians(az), math.radians(el)
    f = -np.array([math.cos(el_r) * math.cos(az_r), math.cos(el_r) * math.sin(az_r), math.sin(el_r)])
    r = np.array([-math.sin(az_r), math.cos(az_r), 0.0])
    u = np.cross(r, f)
    light = np.array([-0.5, -0.6, 0.62]); light /= np.linalg.norm(light)
    polys = []                                           # (depth, pts3d, rgb)
    for owner, kind, q in result["scene"].faces:
        if owner != "context" and kind == "inner":
            continue                                     # replaced by the analysis cells
        main = owner != "context"
        if kind == "roof":
            base = np.array((176, 204, 232) if main else (44, 74, 110), float)
        else:
            base = np.array((120, 150, 184) if main else (30, 55, 86), float)
        qa = np.array(q)
        n = np.cross(qa[1] - qa[0], qa[3] - qa[0]); n /= (np.linalg.norm(n) or 1)
        shade = 0.62 + 0.38 * abs(n @ light)
        for piece in _split(q, 6.0):
            polys.append((np.mean(piece, 0) @ f, piece, tuple(int(c) for c in base * shade)))
    cols = colour(result["hours"])
    for q, c in zip(result["pts"]["quads"], cols):
        polys.append((np.mean(q, 0) @ f - 0.01, q, tuple(int(v) for v in c)))
    polys.sort(key=lambda p: -p[0])
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    s = scale * ss
    for _, pts, c in polys:
        xy = [(W / 2 + (np.asarray(p) @ r) * s, H / 2 - (np.asarray(p) @ u) * s + 0.12 * H) for p in pts]
        d.polygon(xy, fill=c, outline=c)
    return img.resize(size, Image.LANCZOS)


# ------------------------------------------------------------------ the card
def _text(d, xy, s, font, fill, anchor="la"):
    d.text(xy, s, font=font, fill=fill, anchor=anchor)


def before_after(before, after, advice, checks, top, path, size=(1080, 1350)):
    W, H = size
    M = 56
    img = Image.new("RGB", size, PAPER)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 40):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 40):
        d.line([(0, y), (W, y)], fill=GRID)
    d.rectangle([24, 24, W - 25, H - 25], outline=RULE, width=2)
    f_disp = ImageFont.truetype(DISPLAY, 64)
    f_big = ImageFont.truetype(DISPLAY, 92)
    f_hud = ImageFont.truetype(MONO, 24)
    f_lab = ImageFont.truetype(MONO, 22)
    f_small = ImageFont.truetype(MONO, 19)

    _text(d, (M, 54), "DAY 09 / 100", f_hud, INK)
    _text(d, (W - M, 54), "AI × ARCHITECTURE", f_hud, DIM, "ra")
    _text(d, (M, 96), "SUN HOURS + AI ADVISOR", f_disp, INK)
    _text(d, (M, 172), "Eixample block, Barcelona · 21 March 08:00-18:00", f_lab, DIM)

    vw = (W - 2 * M - 24) // 2
    top_y = 226
    slider, frm, to = top["slider"], before["summary"]["heights_m"][top["slider"]], top["new_value_m"]
    for k, (res, label) in enumerate(((before, "BEFORE · all wings %g m" % frm if len(set(before["summary"]["heights_m"].values())) == 1
                                       else "BEFORE"), (after, f"AFTER · {slider} {frm:g} → {to:g} m"))):
        x = M + k * (vw + 24)
        view = render_view(res, (vw, vw), scale=vw / 205)
        img.paste(view, (x, top_y + 36))
        d.rectangle([x, top_y + 36, x + vw - 1, top_y + 36 + vw - 1], outline=RULE, width=2)
        _text(d, (x, top_y), label, f_small, ACCENT if k else DIM)
    # legend
    ly = top_y + 36 + vw + 18
    lw = W - 2 * M - 260
    for i in range(lw):
        c = tuple(int(v) for v in colour(np.array([i / lw * H_MAX]))[0])
        d.line([(M + i, ly), (M + i, ly + 14)], fill=c)
    _text(d, (M, ly + 22), "0 h", f_small, DIM)
    _text(d, (M + lw, ly + 22), "10 h direct sun", f_small, DIM, "ra")
    _text(d, (W - M, ly - 2), "viewed from the north", f_small, DIM, "ra")

    # AI suggestion
    ay = ly + 70
    _text(d, (M, ay), "THE AI SAID", f_small, DIM)
    rank = advice["suggestions"].index(top) + 1
    lines = textwrap.wrap(f"#{rank} {top['action']}. {top['reason']}", 66)[:4]
    for i, line in enumerate(lines):
        _text(d, (M, ay + 32 + i * 30), line, f_lab, INK)
    ok = sum(c["ok"] for c in checks if c["slider"])
    _text(d, (M, ay + 40 + len(lines) * 30), f"{ok}/3 suggestions passed the checks · I tested #{rank}", f_small, DIM)

    # result
    b = before["summary"]["courtyard"]["pct_area_with_2h_or_more"]
    a = after["summary"]["courtyard"]["pct_area_with_2h_or_more"]
    ry = H - 300
    _text(d, (M, ry), "COURTYARD WITH ≥2 H OF SUN", f_small, DIM)
    _text(d, (M, ry + 28), f"{b:.0f}% → {a:.0f}%", f_big, INK)
    import advisor
    kb, ka = advisor.key_numbers(before["summary"]), advisor.key_numbers(after["summary"])
    lost = before["gfa_m2"] - after["gfa_m2"]
    cx = W // 2 + 60
    _text(d, (cx, ry + 34), f"inner facades {kb['facades_mean_h']:.1f} → {ka['facades_mean_h']:.1f} h", f_lab, INK)
    _text(d, (cx, ry + 66), f"floor area {-lost:+,} m²", f_lab, ACCENT if lost > 0 else INK)
    _text(d, (cx, ry + 98), "qwen2.5 · runs offline", f_lab, DIM)
    _text(d, (M, H - 120), "2 h on 21 March is a rule of thumb, not a Spanish code requirement", f_small, DIM)
    _text(d, (M, H - 74), "@sneha.computes", f_small, DIM)
    _text(d, (W - M, H - 74), "100 days · 1 tool a day", f_small, DIM, "ra")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path
