"""Day 22 · draw each round of a run as SVG + PNG, and the PNGs as a GIF.

    .venv/bin/python render.py out/runs/qwen2.5-14b_s0        # -> <run>/round_NN.svg/.png, media/plan_rounds.gif

Rooms are filled by type, walls black. What the checker flagged is drawn in red: parts outside the flat,
overlaps (hatched), missing doors (dashed line between the two rooms), empty floor (red dots).
Doors that pass are drawn as gaps in the shared wall. A checklist on the right ticks off as rounds pass.
"""
import json
import sys
from pathlib import Path

import imageio.v2 as imageio
import svgwrite
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from plan import ADJACENT, DOOR, OUTLINE, ROOMS, D, W, rect

F = "/System/Library/Fonts/"
georgia = lambda s: ImageFont.truetype(F + "Supplemental/Georgia.ttf", s)
georgia_i = lambda s: ImageFont.truetype(F + "Supplemental/Georgia Italic.ttf", s)
monaco = lambda s: ImageFont.truetype(F + "Monaco.ttf", s)

PAPER = (247, 244, 236)
INK = (28, 28, 28)
RED = (205, 45, 35)
GREEN = (40, 140, 70)
GREY = (150, 146, 138)
FILL = {"living": (232, 214, 170), "kitchen": (226, 190, 160), "bed1": (184, 205, 222), "bed2": (198, 214, 228),
        "bath": (190, 222, 214), "hall": (222, 222, 214)}
LABEL = {"living": "Living", "kitchen": "Kitchen", "bed1": "Bed 1", "bed2": "Bed 2", "bath": "Bath", "hall": "Hall"}
CHECKS = [("missing", "all six rooms"), ("outside", "inside the flat"), ("overlap", "no overlaps"),
          ("area", "room sizes"), ("width", "room widths"), ("adjacency", "doors between rooms"),
          ("window", "windows"), ("entrance", "front door on the street"), ("gaps", "floor filled")]

SIZE = 1080
VIEW = (-2.0, -1.6, 12.4, 8.4)          # metres shown: room for plans that spill out of the flat
S = 66                                   # px per m
OX, OY = 60, 170                         # top-left of the plan area on the frame


def px(x, y):
    return OX + (x - VIEW[0]) * S, OY + (VIEW[3] - y) * S


def segments(g):
    if g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    if hasattr(g, "geoms"):
        return [s for p in g.geoms for s in segments(p)]
    return []


def door_line(a, b):
    """The middle 0.9 m of the longest wall two rooms share, or None."""
    segs = [s for s in segments(a.boundary.intersection(b.boundary)) if s.length >= DOOR - 0.01]
    if not segs:
        return None
    s = max(segs, key=lambda q: q.length)
    m = s.interpolate(0.5, normalized=True)
    (x0, y0), (x1, y1) = s.coords[0], s.coords[-1]
    dx, dy = (x1 - x0) / s.length, (y1 - y0) / s.length
    h = DOOR / 2 - 0.05
    return (m.x - dx * h, m.y - dy * h), (m.x + dx * h, m.y + dy * h)


def street_door(hall):
    segs = [s for s in segments(hall.boundary.intersection(box(0, 0, W, 0).buffer(1e-6)))
            if s.length >= DOOR - 0.01]
    if not segs:
        return None
    s = max(segs, key=lambda q: q.length)
    x0, x1 = sorted([s.bounds[0], s.bounds[2]])
    m = (x0 + x1) / 2
    return (m - DOOR / 2 + 0.05, 0), (m + DOOR / 2 - 0.05, 0)


def dashed(d, p, q, fill, width=4, dash=14, gap=10):
    (x0, y0), (x1, y1) = p, q
    n = max(1, int(((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5 / (dash + gap)))
    for k in range(n + 1):
        t0, t1 = k / (n + 0.0001), min(1, (k + dash / (dash + gap)) / (n + 0.0001))
        d.line([(x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0), (x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1)],
               fill=fill, width=width)


def hatch(d, poly, fill, step=10):
    x0, y0, x1, y1 = poly.bounds
    for k in range(-int((y1 - y0) / (step / S)) - 2, int((x1 - x0) / (step / S)) + 2):
        line = LineString([(x0 + k * step / S, y0), (x0 + k * step / S + (y1 - y0), y1)]).intersection(poly)
        for s in segments(line):
            d.line([px(*c) for c in s.coords], fill=fill, width=3)


def draw_png(rec, total_rounds=None, final=False):
    im = Image.new("RGB", (SIZE, SIZE), PAPER)
    d = ImageDraw.Draw(im)
    plan, probs = rec["plan"], rec["problems"]
    g = {r["name"]: rect(r) for r in plan["rooms"] if r["name"] in ROOMS and r["w"] > 0 and r["h"] > 0}
    bad = {p["kind"] for p in probs}
    bad_rooms = {n for p in probs for n in p["rooms"]}

    # header
    n = len(probs)
    title = "Round 0 · first try" if rec["round"] == 0 else f"Round {rec['round']} · repair"
    d.text((60, 46), title, font=georgia(54), fill=INK)
    if rec.get("mode") == "strips" and rec.get("sizing"):
        sub = f"{rec['model']} picks the layout · Python sizes" + (" & orders" if rec.get("ordering") else "") + " · shapely checks"
    else:
        sub = f"{rec['model']} writes the rooms · checked in Python (shapely)"
    d.text((60, 112), sub, font=georgia_i(28), fill=GREY)
    badge = "PASSES" if n == 0 else f"{n} problem{'s' * (n != 1)}"
    bw = d.textlength(badge, font=monaco(34)) + 40
    d.rounded_rectangle([SIZE - 60 - bw, 52, SIZE - 60, 108], radius=10, fill=GREEN if n == 0 else RED)
    d.text((SIZE - 60 - bw + 20, 60), badge, font=monaco(34), fill=(255, 255, 255))

    # the flat's outline (grid + street)
    for x in range(0, int(W) + 1):
        d.line([px(x, 0), px(x, D)], fill=(228, 224, 214), width=1)
    for y in range(0, int(D) + 1):
        d.line([px(0, y), px(W, y)], fill=(228, 224, 214), width=1)
    x0, y0 = px(0, 0)
    x1, y1 = px(W, 0)
    d.text((x0, y0 + 12), "street", font=georgia_i(24), fill=GREY)

    # empty floor
    if g and "gaps" in bad:
        empty = OUTLINE.difference(unary_union(list(g.values())))
        for e in getattr(empty, "geoms", [empty]):
            if e.area > 0.05:
                ex0, ey0, ex1, ey1 = e.bounds
                for gx in [ex0 + 0.25 + 0.5 * i for i in range(int((ex1 - ex0) / 0.5) + 1)]:
                    for gy in [ey0 + 0.25 + 0.5 * j for j in range(int((ey1 - ey0) / 0.5) + 1)]:
                        if e.buffer(-0.05).contains(box(gx - 0.01, gy - 0.01, gx + 0.01, gy + 0.01)):
                            cx, cy = px(gx, gy)
                            d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=RED)

    # rooms
    for name, p in g.items():
        d.rectangle([px(p.bounds[0], p.bounds[3]), px(p.bounds[2], p.bounds[1])], fill=FILL[name])
    for name, p in g.items():                       # parts outside the flat: red tint
        out = p.difference(OUTLINE)
        if out.area > 0.01:
            for o in getattr(out, "geoms", [out]):
                hatch(d, o, (235, 150, 140), step=12)
    for name, p in g.items():
        d.rectangle([px(p.bounds[0], p.bounds[3]), px(p.bounds[2], p.bounds[1])], outline=INK, width=5)
    names = list(g)
    for i, a in enumerate(names):                   # overlaps
        for b in names[i + 1:]:
            o = g[a].intersection(g[b])
            if o.area > 0.01:
                hatch(d, o, RED, step=9)
                d.rectangle([px(o.bounds[0], o.bounds[3]), px(o.bounds[2], o.bounds[1])], outline=RED, width=4)
    d.rectangle([px(0, D), px(W, 0)], outline=INK, width=9)           # the flat's outer wall

    # doors: gaps in walls that pass, dashed red line between rooms that need one
    for a, b in ADJACENT:
        if a in g and b in g:
            dl = door_line(g[a], g[b])
            if dl:
                d.line([px(*dl[0]), px(*dl[1])], fill=FILL["hall"] if "hall" in (a, b) else FILL[b], width=9)
                (ax, ay), (bx, by) = px(*dl[0]), px(*dl[1])
                d.line([(ax, ay), (bx, by)], fill=PAPER, width=0)
            else:
                ca, cb = g[a].centroid, g[b].centroid
                dashed(d, px(ca.x, ca.y), px(cb.x, cb.y), RED, width=4)
    if "hall" in g:
        sd = street_door(g["hall"])
        if sd:
            d.line([px(*sd[0]), px(*sd[1])], fill=PAPER, width=11)

    # labels
    for name, p in g.items():
        c = p.centroid
        cx, cy = px(c.x, c.y)
        col = RED if name in bad_rooms else INK
        lab, area = LABEL[name], f"{p.intersection(OUTLINE).area:.1f} m²"
        f1, f2 = georgia(28 if p.area > 6 else 22), monaco(20)
        d.text((cx - d.textlength(lab, font=f1) / 2, cy - 30), lab, font=f1, fill=col)
        d.text((cx - d.textlength(area, font=f2) / 2, cy + 4), area, font=f2, fill=col)

    # checklist
    ty = OY + (VIEW[3] - VIEW[1]) * S + 18
    cols = [CHECKS[:5], CHECKS[5:]]
    for ci, col in enumerate(cols):
        for ri, (kind, text) in enumerate(col):
            x, y = 70 + ci * 480, ty + ri * 40
            ok = kind not in bad
            d.text((x, y), "✓" if ok else "✗", font=ImageFont.truetype(F + "Supplemental/Arial Unicode.ttf", 28),
                   fill=GREEN if ok else RED)
            k = sum(1 for p in probs if p["kind"] == kind)
            d.text((x + 38, y + 2), text + ("" if ok else f"  ({k})"), font=georgia(26), fill=INK if ok else RED)
    return im


def draw_svg(rec, path):
    """A plain vector version of the plan for the repo (rooms, flags, labels)."""
    s = 60
    dwg = svgwrite.Drawing(str(path), size=(f"{(W + 4) * s}px", f"{(D + 4) * s}px"))
    T = lambda x, y: ((x + 2) * s, (D + 2 - y) * s)
    dwg.add(dwg.rect((0, 0), ((W + 4) * s, (D + 4) * s), fill="rgb(247,244,236)"))
    g = {r["name"]: rect(r) for r in rec["plan"]["rooms"] if r["name"] in ROOMS and r["w"] > 0 and r["h"] > 0}
    for n, p in g.items():
        x0, y0, x1, y1 = p.bounds
        dwg.add(dwg.rect(T(x0, y1), ((x1 - x0) * s, (y1 - y0) * s), fill="rgb(%d,%d,%d)" % FILL[n],
                         fill_opacity=0.85, stroke="black", stroke_width=3))
        c = p.centroid
        dwg.add(dwg.text(f"{LABEL[n]} {p.area:.1f} m²", insert=T(c.x - 1.0, c.y), font_size=16, font_family="Georgia"))
    names = list(g)
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            o = g[a].intersection(g[b])
            if o.area > 0.01:
                x0, y0, x1, y1 = o.bounds
                dwg.add(dwg.rect(T(x0, y1), ((x1 - x0) * s, (y1 - y0) * s), fill="red", fill_opacity=0.5))
    for a, b in ADJACENT:
        if a in g and b in g and not door_line(g[a], g[b]):
            ca, cb = g[a].centroid, g[b].centroid
            dwg.add(dwg.line(T(ca.x, ca.y), T(cb.x, cb.y), stroke="red", stroke_width=3, stroke_dasharray="10,6"))
    dwg.add(dwg.rect(T(0, D), (W * s, D * s), fill="none", stroke="black", stroke_width=6))
    dwg.add(dwg.text(f"Round {rec['round']} · {len(rec['problems'])} problems", insert=(10, 30), font_size=22,
                     font_family="Georgia"))
    dwg.save()


def improving(recs):
    """The rounds that beat the best plan so far: the plan's actual progress, without the detours."""
    out, best = [], None
    for r in recs:
        if best is None or r["score"] < best:
            out.append(r)
            best = r["score"]
    return out


def render_run(run, gif=None, hold=2.0, per=1.2):
    recs = [json.loads(p.read_text()) for p in sorted(Path(run).glob("round_*.json"))]
    frames = []
    for r in recs:
        im = draw_png(r)
        im.save(Path(run) / f"round_{r['round']:02d}.png")
        draw_svg(r, Path(run) / f"round_{r['round']:02d}.svg")
        if r in improving(recs):
            frames.append(im)
    if gif:
        durs = [per] * len(frames)
        durs[-1] = hold * 2
        small = [f.resize((720, 720), Image.LANCZOS).convert("P", palette=Image.ADAPTIVE, colors=128) for f in frames]
        small[0].save(gif, save_all=True, append_images=small[1:], duration=[int(x * 1000) for x in durs], loop=0)
    return recs


if __name__ == "__main__":
    run = Path(sys.argv[1])
    recs = render_run(run, gif=Path(__file__).parent / "media" / f"{run.name}.gif")
    print(f"{len(recs)} rounds drawn in {run}; GIF has the {len(improving(recs))} that improved: "
          f"{[r['round'] for r in improving(recs)]}")
