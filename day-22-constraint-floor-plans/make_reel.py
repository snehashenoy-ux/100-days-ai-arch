"""Day 22 · reel: the plan morphing round by round, drawn like an architect's plan.

    .venv/bin/python make_reel.py            # -> media/reel.mp4, media/reel_cover.jpg
    .venv/bin/python make_reel.py --still 9  # one frame at 9 s -> scratch PNG, for checking

Style: white page, walls as double lines (hollow poché), thin grey furniture, door swings, window lines, an
x/y mark in the corner and a bold outlined caption on top. Movement: every room rectangle slides and
resizes from one round's plan to the next, furniture riding along, so the plan "solves itself" on screen.

Every state is a real round from out/runs: the raw-coordinate run first (rooms overlap, spill out of the
flat), then the run where the model picks the layout and Python sizes it, ending on the plan that passes.
"""
import json
import math
import sys
from pathlib import Path

import imageio.v2 as imageio
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from plan import ADJACENT, D, ROOMS, W, check
from render import door_line, segments, street_door

HERE = Path(__file__).parent
RAW = HERE / "out/runs/qwen2.5-7b_box_s0"           # the model writing raw x, y, w, h
GOOD = HERE / "out/runs/qwen2.5-7b_strips_sized_ordered_s0"

FPS = 30
SS = 2                                    # supersample: draw at 2x, shrink for clean thin lines
OUT_W, OUT_H = 1080, 1920
CW, CH = OUT_W * SS, OUT_H * SS
VIEW_X = (-1.2, 12.0)                     # metres across the frame (raw plans spill past the flat)
S = CW / (VIEW_X[1] - VIEW_X[0])          # px per metre (at 2x)
PLAN_CY = 1010 * SS                       # frame y of the flat's middle

INK = (20, 20, 20)
FURN = (120, 120, 120)
HATCH = (170, 170, 170)
RED = (200, 40, 30)
GREEN = (30, 140, 70)
PAPER = (255, 255, 255)

EXT, INT = 0.25, 0.10                     # wall thickness, m
F = "/System/Library/Fonts/"
cap_font = lambda s: ImageFont.truetype(F + "HelveticaNeue.ttc", s, index=1)   # Helvetica Neue Bold
mono = lambda s: ImageFont.truetype(F + "SFNSMono.ttf", s)
small = lambda s: ImageFont.truetype(F + "HelveticaNeue.ttc", s, index=0)


def P(x, y):
    """metres -> frame px (2x)."""
    return ((x - VIEW_X[0]) * S, PLAN_CY - (y - D / 2) * S)


# ---------------------------------------------------------------- data

def load(run):
    out = []
    for f in sorted(run.glob("round_*.json")):
        r = json.loads(f.read_text())
        rooms = {m["name"]: (m["x"], m["y"], m["w"], m["h"]) for m in r["plan"]["rooms"] if m["name"] in ROOMS}
        out.append({"round": r["round"], "rooms": rooms, "n": len(r["problems"]), "score": r["score"]})
    return out


def improving(states):
    out, best = [], None
    for s in states:
        if best is None or s["score"] < best:
            out.append(s)
            best = s["score"]
    return out


# ---------------------------------------------------------------- drawing helpers

def poly_lines(d, geom, fill, width):
    for g in getattr(geom, "geoms", [geom]):
        if g.is_empty:
            continue
        if g.geom_type == "Polygon":
            for ring in [g.exterior, *g.interiors]:
                d.line([P(*c) for c in ring.coords], fill=fill, width=width, joint="curve")
        elif g.geom_type in ("LineString", "LinearRing"):
            d.line([P(*c) for c in g.coords], fill=fill, width=width, joint="curve")
        elif hasattr(g, "geoms"):
            poly_lines(d, g, fill, width)


def rect_m(x0, y0, x1, y1):
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def arc(cx, cy, r, a0, a1, n=24):
    return LineString([(cx + r * math.cos(a0 + (a1 - a0) * i / n), cy + r * math.sin(a0 + (a1 - a0) * i / n))
                       for i in range(n + 1)])


def ellipse(cx, cy, rx, ry, n=36):
    from shapely.geometry import Polygon
    return Polygon([(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)])


# ---------------------------------------------------------------- furniture (metres, inside a room box)

def furniture(name, x0, y0, x1, y1):
    """Thin-line furniture for a room, laid against its back wall (y1, away from the street), as a list of
    pieces (a bed with its pillows is one piece). Sizes are real (a double bed is 1.6 x 2.0 m) and shrink
    if the room is too small. place() moves pieces out of door swings."""
    w, h = x1 - x0, y1 - y0
    G = []                                      # pieces: each a list of shapes that move together
    RUG = []                                    # floor: drawn under everything, never moved

    def new():
        G.append([])
        return G[-1]

    g = new()
    m = 0.12                                    # gap to the wall
    if w < 0.9 or h < 0.9:
        return [], []

    def fit(fw, fh):
        s = min(1.0, (w - 2 * m) / fw, (h - 2 * m) / fh)
        return fw * s, fh * s, s

    cx = (x0 + x1) / 2
    if name == "bed1":
        bw, bh, s = fit(1.6, 2.05)
        bx0, by1 = cx - bw / 2, y1 - m
        g = new()
        g.append(rect_m(bx0, by1 - bh, bx0 + bw, by1))
        g.append(LineString([(bx0, by1 - 0.55 * s), (bx0 + bw, by1 - 0.55 * s)]))       # duvet fold
        for k in (0, 1):
            px = bx0 + 0.1 * s + k * (bw / 2)
            g.append(rect_m(px, by1 - 0.08 * s, px + bw / 2 - 0.2 * s, by1 - 0.42 * s))    # pillows
        if w > bw + 1.1:
            for sx in (bx0 - 0.5, bx0 + bw + 0.05):
                g = new()
                g.append(rect_m(sx, by1, sx + 0.45, by1 - 0.42))                          # bedside tables
        if h > bh + 1.4:
            g = new()
            g.append(rect_m(x0 + m, y0 + m, x1 - m, y0 + m + 0.6))                        # wardrobe
            for k in range(1, int((w - 2 * m) / 0.5)):
                g.append(LineString([(x0 + m + k * 0.5, y0 + m), (x0 + m + k * 0.5, y0 + m + 0.6)]))
    elif name == "bed2":
        bw, bh, s = fit(0.95, 2.0)
        bx0, by1 = x0 + m, y1 - m
        g = new()
        g.append(rect_m(bx0, by1 - bh, bx0 + bw, by1))
        g.append(LineString([(bx0, by1 - 0.5 * s), (bx0 + bw, by1 - 0.5 * s)]))
        g.append(rect_m(bx0 + 0.12 * s, by1 - 0.08 * s, bx0 + bw - 0.12 * s, by1 - 0.4 * s))
        if w > bw + 1.0 and h > 1.4:
            dx1 = x1 - m
            g = new()
            g.append(rect_m(dx1 - 0.6, y0 + h * 0.35, dx1, y0 + h * 0.35 + 1.2))            # desk
            g.append(Point(dx1 - 0.85, y0 + h * 0.35 + 0.6).buffer(0.22))                  # chair
    elif name == "living":
        sw, sh, s = fit(2.3, 0.9)
        sx0, sy1 = cx - sw / 2, y1 - m
        g = new()
        g.append(rect_m(sx0, sy1 - sh, sx0 + sw, sy1))                                    # sofa
        g.append(rect_m(sx0 + 0.15 * s, sy1 - 0.2 * s, sx0 + sw - 0.15 * s, sy1 - sh + 0.05))
        for k in (1, 2):
            xx = sx0 + 0.15 * s + k * (sw - 0.3 * s) / 3
            g.append(LineString([(xx, sy1 - sh + 0.05), (xx, sy1 - 0.2 * s)]))
        ty = sy1 - sh - 0.55 * s
        if h > 2.4:
            g = new()
            g.append(rect_m(cx - 0.55 * s, ty, cx + 0.55 * s, ty - 0.6 * s))              # coffee table
            r = min(w, h) * 0.33
            for k in range(40):                                                             # dotted rug
                a = 2 * math.pi * k / 40
                RUG.append(Point(cx + r * math.cos(a), ty - 0.3 * s + r * math.sin(a)).buffer(0.018))
        if h > 3.4:
            g = new()
            g.append(rect_m(cx - 0.9 * s, y0 + m, cx + 0.9 * s, y0 + m + 0.4))             # TV unit
        if w > sw + 1.3 and h > 2.6:
            ax = sx0 - 1.0
            g = new()
            g.append(rect_m(ax, ty + 0.2, ax + 0.8, ty - 0.6))                             # armchair
            g.append(rect_m(ax + 0.12, ty + 0.05, ax + 0.68, ty - 0.45))
    elif name == "kitchen":
        d = min(0.62, h * 0.3)
        g = new()
        g.append(rect_m(x0 + m, y1 - m, x1 - m, y1 - m - d))                              # counter
        if w > 1.6:
            sx = x0 + m + (w - 2 * m) * 0.25
            g.append(rect_m(sx - 0.35, y1 - m - 0.1, sx + 0.35, y1 - m - d + 0.12))       # sink
            g.append(Point(sx, y1 - m - d / 2).buffer(0.06))
            hx = x0 + m + (w - 2 * m) * 0.72
            for ddx in (-0.16, 0.16):
                for ddy in (-0.14, 0.14):
                    g.append(Point(hx + ddx, y1 - m - d / 2 + ddy).buffer(0.09))          # hob
        if h > d + 1.9 and w > 1.8:
            ty = y0 + (h - d) / 2
            g = new()
            g.append(rect_m(cx - 0.6, ty - 0.4, cx + 0.6, ty + 0.4))                       # table
            for px in (cx - 0.3, cx + 0.3):
                for py in (ty - 0.62, ty + 0.62):
                    g.append(rect_m(px - 0.18, py - 0.17, px + 0.18, py + 0.17))           # chairs
    elif name == "bath":
        if w >= 1.9:
            g = new()
            g.append(rect_m(x1 - m - 1.7, y1 - m, x1 - m, y1 - m - 0.75))                  # bath
            g.append(rect_m(x1 - m - 1.6, y1 - m - 0.08, x1 - m - 0.1, y1 - m - 0.67).buffer(-0.02))
            wx, wy = x0 + m + 0.25, y1 - m - 0.95
        else:
            g = new()
            g.append(rect_m(x0 + m, y1 - m, x0 + m + min(0.9, w - 2 * m), y1 - m - 0.9))   # shower
            g.append(LineString([(x0 + m, y1 - m), (x0 + m + min(0.9, w - 2 * m), y1 - m - 0.9)]))
            wx, wy = x1 - m - 0.25, y1 - m - 0.4
        if h > 1.3:
            g = new()
            g.append(rect_m(x0 + m, y0 + m + 0.05, x0 + m + 0.2, y0 + m + 0.45))           # WC tank
            g.append(ellipse(x0 + m + 0.45, y0 + m + 0.25, 0.25, 0.18))
            if w > 1.4:
                g = new()
                g.append(ellipse(x1 - m - 0.3, y0 + m + 0.22, 0.25, 0.17))                 # basin
    elif name == "hall":
        if w > 1.0 and h > 1.0:
            g = new()
            g.append(rect_m(x0 + m, y1 - m, x0 + m + min(1.0, w - 2 * m), y1 - m - 0.32))  # console
    return [p for p in G if p], RUG


def swing_zone(p0, p1, into):
    """The quarter circle a door leaf sweeps (hinge at p0, opening into `into`)."""
    from shapely.geometry import Polygon
    (x0, y0), (x1, y1) = p0, p1
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    nx, ny = -uy, ux
    if not into.contains(Point((x0 + x1) / 2 + nx * 0.3, (y0 + y1) / 2 + ny * 0.3)):
        nx, ny = -nx, -ny
    a0, a1 = math.atan2(uy, ux), math.atan2(ny, nx)
    if a1 - a0 > math.pi:
        a1 -= 2 * math.pi
    if a0 - a1 > math.pi:
        a1 += 2 * math.pi
    pts = [(x0 + (L + 0.1) * math.cos(a0 + (a1 - a0) * i / 16), y0 + (L + 0.1) * math.sin(a0 + (a1 - a0) * i / 16))
           for i in range(17)]
    return Polygon([(x0, y0)] + pts)


SHIFTS = [(0, 0), (0.3, 0), (-0.3, 0), (0, 0.3), (0, -0.3), (0.6, 0), (-0.6, 0), (0, 0.6), (0, -0.6)]


def place(pieces, room, clear):
    """Keep each piece out of the door zones and off the pieces already placed: try it where it is, slid a
    little along x or y, then mirrored across the room. A piece is dropped only if nothing fits.
    Returns (shapes, placed area)."""
    from shapely import affinity
    c = room.centroid
    placed, out, area = None, [], 0.0
    inside = room.buffer(0.01)
    for pc in pieces:
        done = False
        for fx, fy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            mir = [affinity.scale(q, fx, fy, origin=(c.x, c.y)) for q in pc] if (fx, fy) != (1, 1) else pc
            for dx, dy in SHIFTS:
                cand = [affinity.translate(q, dx, dy) for q in mir] if (dx, dy) != (0, 0) else mir
                foot = unary_union([q.convex_hull for q in cand]).buffer(0.02)
                if (clear is not None and foot.intersects(clear)) or \
                        (placed is not None and foot.intersects(placed)) or not inside.contains(foot):
                    continue
                out += cand
                placed = foot if placed is None else placed.union(foot)
                area += foot.area
                done = True
                break
            if done:
                break
    return out, area


def furnish(name, room, clear):
    """Lay the room's furniture against each of its four walls in turn (the set is drawn for the rotated
    room, then turned into place) and keep the arrangement that fits the most furniture clear of the doors."""
    from shapely import affinity
    x0, y0, x1, y1 = room.bounds
    w, h = x1 - x0, y1 - y0
    c = room.centroid
    best = None
    for k in range(4):
        lw_, lh_ = (w, h) if k % 2 == 0 else (h, w)
        pieces, rug = furniture(name, -lw_ / 2, -lh_ / 2, lw_ / 2, lh_ / 2)
        turn = lambda q: affinity.translate(affinity.rotate(q, 90 * k, origin=(0, 0)), c.x, c.y)
        pieces = [[turn(q) for q in pc] for pc in pieces]
        rug = [turn(q) for q in rug]
        shapes, area = place(pieces, room, clear)
        if best is None or area > best[0] + 1e-6:
            best = (area, shapes, rug)
    _, shapes, rug = best
    if clear is not None:
        rug = [q for q in rug if not q.intersects(clear)]
    return rug + shapes


# ---------------------------------------------------------------- one plan

def draw_plan(d, rooms, final_bits=True):
    """rooms: name -> (x, y, w, h). Walls, doors, windows, furniture, overlap hatching."""
    g = {n: box(x, y, x + w, y + h) for n, (x, y, w, h) in rooms.items() if w > 0.05 and h > 0.05}
    outline = box(0, 0, W, D)
    lw = 2 * SS

    # overlap hatch (raw rounds) and rooms outside the flat
    names = list(g)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            o = g[a].intersection(g[b])
            if o.area > 0.05:
                x0, y0, x1, y1 = o.bounds
                for k in range(-int((y1 - y0) / 0.15) - 2, int((x1 - x0) / 0.15) + 2):
                    ln = LineString([(x0 + k * 0.15, y0), (x0 + k * 0.15 + (y1 - y0), y1)]).intersection(o)
                    for sgm in segments(ln):
                        d.line([P(*c) for c in sgm.coords], fill=HATCH, width=SS)

    # walls: exterior ring + every room's outline, as one hollow shape
    ext = box(-EXT, -EXT, W + EXT, D + EXT).difference(outline)
    inner = unary_union([p.boundary.buffer(INT / 2, cap_style=2, join_style=2) for p in g.values()])
    walls = unary_union([ext, inner])

    # openings: doors that pass the checker, the front door, windows
    doors, wins = [], []
    for a, b in ADJACENT:
        if a in g and b in g:
            dl = door_line(g[a], g[b])
            if dl:
                doors.append((dl, g[b] if a == "hall" else g[a]))
    if "hall" in g:
        sd = street_door(g["hall"])
        if sd:
            doors.append(((sd[0], sd[1]), g["hall"]))
    front = LineString(street_door(g["hall"])) if "hall" in g and street_door(g["hall"]) else None
    for n in ("living", "kitchen", "bed1", "bed2"):
        if n in g:
            segs = [s for s in segments(g[n].boundary.intersection(outline.boundary)) if s.length > 1.0]
            if segs:
                s = max(segs, key=lambda q: q.length)
                L = min(1.8, s.length - 0.6)
                a = s.interpolate((s.length - L) / 2)
                b = s.interpolate((s.length + L) / 2)
                win = LineString([(a.x, a.y), (b.x, b.y)])
                if front is None or win.distance(front) > 0.3:
                    wins.append(((a.x, a.y), (b.x, b.y)))
    # furniture, kept clear of every door: the leaf's swing and a strip in front of the opening on both sides
    clear = []
    for (p0, p1), into in doors:
        clear.append(swing_zone(p0, p1, into))
        clear.append(LineString([p0, p1]).buffer(0.6, cap_style=2))
    clear = unary_union(clear) if clear else None
    for n, p in g.items():
        for f in furnish(n, p, clear):
            poly_lines(d, f, FURN, max(1, int(1.3 * SS)))

    cut = []
    for (p0, p1), _ in doors:
        cut.append(LineString([p0, p1]).buffer(EXT + 0.02, cap_style=2))
    for p0, p1 in wins:
        cut.append(LineString([p0, p1]).buffer(EXT + 0.02, cap_style=2))
    if cut:
        walls = walls.difference(unary_union(cut))
    # white out what's under the walls, then outline them
    mask = Image.new("L", d.im.size, 0)
    md = ImageDraw.Draw(mask)
    for wpoly in getattr(walls, "geoms", [walls]):
        if wpoly.geom_type == "Polygon":
            md.polygon([P(*c) for c in wpoly.exterior.coords], fill=255)
            for ring in wpoly.interiors:
                md.polygon([P(*c) for c in ring.coords], fill=0)
    d._image.paste(PAPER, (0, 0), mask)
    poly_lines(d, walls, INK, lw)

    # door leaves + swings
    for (p0, p1), into in doors:
        (x0, y0), (x1, y1) = p0, p1
        L = math.hypot(x1 - x0, y1 - y0)
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        nx, ny = -uy, ux
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if not into.contains(Point(mx + nx * 0.3, my + ny * 0.3)):
            nx, ny = -nx, -ny
        leaf = LineString([(x0, y0), (x0 + nx * L, y0 + ny * L)])
        a0 = math.atan2(ny, nx)
        a1 = math.atan2(uy, ux)
        if a1 - a0 > math.pi:
            a1 -= 2 * math.pi
        if a0 - a1 > math.pi:
            a1 += 2 * math.pi
        d.line([P(*c) for c in leaf.coords], fill=INK, width=lw)
        d.line([P(*c) for c in arc(x0, y0, L, a0, a1).coords], fill=FURN, width=SS)
    # windows: three thin lines across the exterior wall's thickness (outside the flat's outline)
    for (x0, y0), (x1, y1) in wins:
        L = math.hypot(x1 - x0, y1 - y0)
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if outline.contains(Point(mx + nx * 0.2, my + ny * 0.2)):
            nx, ny = -nx, -ny                                # point outward
        for off in (0.0, EXT / 2, EXT):
            d.line([P(x0 + nx * off, y0 + ny * off), P(x1 + nx * off, y1 + ny * off)], fill=INK, width=SS)
        for (ex, ey) in ((x0, y0), (x1, y1)):
            d.line([P(ex, ey), P(ex + nx * EXT, ey + ny * EXT)], fill=INK, width=lw)


# ---------------------------------------------------------------- frame furniture: caption, axis, counter

def caption(d, lines, y=230 * SS, size=74):
    f = cap_font(size * SS)
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        d.text(((CW - tw) / 2, y + i * (size + 14) * SS), ln, font=f, fill=(255, 255, 255),
               stroke_width=7 * SS, stroke_fill=(0, 0, 0))


def axis_mark(d):
    x, y = 70 * SS, PLAN_CY + 520 * SS
    d.line([(x, y - 60 * SS), (x, y), (x + 60 * SS, y)], fill=INK, width=SS * 2)
    d.text((x - 6 * SS, y - 92 * SS), "y", font=small(24 * SS), fill=INK)
    d.text((x + 66 * SS, y - 14 * SS), "x", font=small(24 * SS), fill=INK)


def counter(d, text, color):
    f = mono(30 * SS)
    tw = d.textlength(text, font=f)
    d.text(((CW - tw) / 2, PLAN_CY + 470 * SS), text, font=f, fill=color)


def footer(d):
    f = small(26 * SS)
    t = "Day 22 / 100 · qwen2.5:7b on a laptop · Python checks every plan"
    tw = d.textlength(t, font=f)
    d.text(((CW - tw) / 2, OUT_H * SS - 300 * SS), t, font=f, fill=(140, 140, 140))


# ---------------------------------------------------------------- timeline

def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp_rooms(a, b, t):
    out = {}
    for n in ROOMS:
        ra, rb = a.get(n), b.get(n)
        if ra and rb:
            out[n] = tuple(ra[i] + (rb[i] - ra[i]) * t for i in range(4))
        elif rb and t > 0.5:
            out[n] = rb
        elif ra and t <= 0.5:
            out[n] = ra
    return out


def build_timeline():
    raw = load(RAW)                            # every round, detours included: that's the mess
    good = load(GOOD)
    good_imp = improving(good)
    seq = []                                   # (rooms, hold s, move s, label, colour, caption lines)
    cap_raw = ["Asking a local AI", "to lay out a flat"]
    cap_math = ["It can't do", "the maths"]
    cap_fix = ["So it picks the layout.", "Python does the numbers"]
    cap_pass = ["Round 4:", "every check passes"]
    for i, s in enumerate(raw):
        seq.append((s["rooms"], 0.15, 0.35, f"round {s['round']} · {s['n']} problems", RED,
                    cap_raw if i < len(raw) // 2 else cap_math))
    for s in good_imp:
        last = s is good_imp[-1]
        seq.append((s["rooms"], 2.4 if last else 0.55, 0.7,
                    "round 4 · passes" if last else f"round {s['round']} · {s['n']} problems",
                    GREEN if last else RED, cap_pass if last else cap_fix))
    return seq


def frame_at(seq, t, total):
    # find the segment
    acc = 0.0
    for i, (rooms, hold, move, label, col, cap) in enumerate(seq):
        if t < acc + hold or i == len(seq) - 1:
            return rooms, label, col, cap, False
        acc += hold
        if t < acc + move:
            k = smooth((t - acc) / move)
            nxt = seq[i + 1]
            return lerp_rooms(rooms, nxt[0], k), (label if k < 0.5 else nxt[3]), (col if k < 0.5 else nxt[4]), \
                (cap if k < 0.5 else nxt[5]), True
        acc += move
    return seq[-1][0], seq[-1][3], seq[-1][4], seq[-1][5], False


def render(seq, t, total):
    rooms, label, col, cap, moving = frame_at(seq, t, total)
    im = Image.new("RGB", (CW, CH), PAPER)
    d = ImageDraw.Draw(im)
    draw_plan(d, rooms)
    axis_mark(d)
    counter(d, label, col)
    end = total - 3.2
    if t > end + 1.0:                        # closing question over the final plan
        caption(d, ["Would you live here?"], y=230 * SS)
    else:
        caption(d, cap)
    footer(d)
    return im.resize((OUT_W, OUT_H), Image.LANCZOS)


def main():
    seq = build_timeline()
    total = sum(h + m for _, h, m, *_ in seq[:-1]) + seq[-1][1] + 3.2
    print(f"{len(seq)} states, {total:.1f} s")
    if "--still" in sys.argv:
        t = float(sys.argv[sys.argv.index("--still") + 1])
        render(seq, t, total).save("/private/tmp/claude-502/s/867205205531/scratchpad/reel22_still.png")
        return
    media = HERE / "media"
    w = imageio.get_writer(media / "reel.mp4", fps=FPS, codec="libx264", quality=8, macro_block_size=8,
                           ffmpeg_params=["-pix_fmt", "yuv420p"])
    n = int(total * FPS)
    cover_t = None
    for i in range(n):
        t = i / FPS
        im = render(seq, t, total)
        w.append_data(np.asarray(im))
        if cover_t is None and t >= total - 2.0:
            im.save(media / "reel_cover.jpg", quality=92)
            cover_t = t
    w.close()
    print("wrote", media / "reel.mp4", n, "frames")


if __name__ == "__main__":
    main()
