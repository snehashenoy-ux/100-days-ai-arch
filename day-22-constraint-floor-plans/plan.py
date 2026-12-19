"""Day 22 · the brief and the checker.

A plan is a list of rooms, each an axis-aligned rectangle in metres:
    {"name": "bed1", "x": 0.0, "y": 4.2, "w": 4.3, "h": 2.8}
with (x, y) the lower-left corner and the flat's outline running from (0, 0) to (W, D).
y = 0 is the street (south) side, where the front door is.

check(plan) returns a list of Problem(kind, rooms, message, amount). The messages are what the LLM
reads in the repair round, so they say what is wrong, by how much, and where.
"""
from dataclasses import dataclass, asdict
from itertools import combinations

from shapely.geometry import box
from shapely.ops import unary_union

W, D = 10.0, 7.0                      # a 70 m² flat
OUTLINE = box(0, 0, W, D)
TOL = 0.01                            # m² / m: below this it's rounding

ROOMS = {                             # name: (min area m², min width m, needs an outside wall)
    "living":  (20.0, 3.0, True),
    "kitchen": (8.0, 2.2, True),
    "bed1":    (12.0, 2.8, True),
    "bed2":    (9.0, 2.6, True),
    "bath":    (4.0, 1.6, False),
    "hall":    (4.0, 1.1, False),
}
ADJACENT = [("kitchen", "living"), ("hall", "living"), ("hall", "bed1"), ("hall", "bed2"), ("hall", "bath")]
DOOR = 0.9                            # shared wall needed for a door
WINDOW = 1.2                          # outside wall needed for a window
COVER = 0.95                          # rooms must fill this share of the flat
ENTRANCE = "hall"                     # the front door opens into the hall, on the street side (y = 0)

BRIEF = f"""A two-bedroom flat inside a rectangle {W:g} m wide (x from 0 to {W:g}) and {D:g} m deep (y from 0 to {D:g}).
y = 0 is the street side, where the front door is.
Rooms (name: minimum area, minimum width):
""" + "\n".join(f"- {n}: at least {a:g} m², at least {w:g} m wide" + (", needs an outside wall for a window" if ext else "")
                for n, (a, w, ext) in ROOMS.items()) + f"""
Doors needed (rooms must share at least {DOOR:g} m of wall): """ + ", ".join(f"{a}–{b}" for a, b in ADJACENT) + f""".
The front door opens into the {ENTRANCE}, so the {ENTRANCE} must touch the street side (y = 0) for at least {DOOR:g} m.
Rooms must not overlap, must stay inside the rectangle, and together must fill at least {COVER:.0%} of it.
"""


@dataclass
class Problem:
    kind: str           # missing, outside, overlap, area, width, adjacency, window, entrance, gaps
    rooms: tuple
    message: str
    amount: float       # how far off, in m or m², for the score

    def as_dict(self):
        return asdict(self)


def rect(r):
    return box(r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"])


def shared(a, b):
    """Length of wall two rooms share (0 if they only touch at a corner)."""
    return a.boundary.intersection(b.boundary).length


def span(g):
    x0, y0, x1, y1 = g.bounds
    return f"x {x0:.1f}–{x1:.1f}, y {y0:.1f}–{y1:.1f}"


def check(plan):
    rooms = {r["name"]: r for r in plan["rooms"]}
    out = []
    for n in ROOMS:
        if n not in rooms:
            out.append(Problem("missing", (n,), f"{n} is missing.", 10.0))
    names = [r["name"] for r in plan["rooms"]]
    for n in sorted(set(names)):
        if names.count(n) > 1:
            out.append(Problem("missing", (n,), f"{n} appears {names.count(n)} times; each room once.", 5.0))
    for n in rooms:
        if n not in ROOMS:
            out.append(Problem("missing", (n,), f"{n} is not in the brief; use only {', '.join(ROOMS)}.", 5.0))
    g = {n: rect(r) for n, r in rooms.items() if n in ROOMS and r["w"] > 0 and r["h"] > 0}

    for n, p in g.items():
        over = p.difference(OUTLINE).area
        if over > TOL:
            out.append(Problem("outside", (n,), f"{n} ({span(p)}) sticks out of the flat by {over:.1f} m²; "
                               f"the flat is x 0–{W:g}, y 0–{D:g}.", over))
    for a, b in combinations(g, 2):
        i = g[a].intersection(g[b])
        if i.area > TOL:
            out.append(Problem("overlap", (a, b), f"{a} and {b} overlap by {i.area:.1f} m² ({span(i)}).", i.area))
    for n, p in g.items():
        amin, wmin, ext = ROOMS[n]
        area = p.intersection(OUTLINE).area
        r = rooms[n]
        if area < amin - TOL:
            out.append(Problem("area", (n,), f"{n} is {r['w']:.1f} m (x) × {r['h']:.1f} m (y) = {area:.1f} m², needs at least "
                               f"{amin:g} m²: at this depth it needs {amin / r['h']:.1f} m along x, or at this width "
                               f"{amin / r['w']:.1f} m along y.", amin - area))
        if min(r["w"], r["h"]) < wmin - TOL:
            axis = "x" if r["w"] < r["h"] else "y"
            out.append(Problem("width", (n,), f"{n} is only {min(r['w'], r['h']):.2f} m along {axis}, needs at least {wmin:g} m.",
                               wmin - min(r["w"], r["h"])))
        if ext:
            wall = p.boundary.intersection(OUTLINE.boundary).length
            if wall < WINDOW - TOL:
                out.append(Problem("window", (n,), f"{n} has {wall:.1f} m of outside wall, needs {WINDOW:g} m for a window; "
                                   f"move it to an edge of the flat.", WINDOW - wall))
    for a, b in ADJACENT:
        if a in g and b in g:
            s = shared(g[a], g[b])
            if s < DOOR - TOL:
                out.append(Problem("adjacency", (a, b), f"{a} ({span(g[a])}) and {b} ({span(g[b])}) share {s:.1f} m of wall, "
                                   f"need {DOOR:g} m for a door.", DOOR - s))
    if ENTRANCE in g:
        street = g[ENTRANCE].boundary.intersection(box(0, 0, W, 0).buffer(1e-6)).length
        if street < DOOR - TOL:
            out.append(Problem("entrance", (ENTRANCE,), f"{ENTRANCE} ({span(g[ENTRANCE])}) touches the street side (y = 0) for "
                               f"{street:.1f} m, needs {DOOR:g} m for the front door.", DOOR - street))
    if g:
        filled = unary_union(list(g.values())).intersection(OUTLINE).area
        if filled < COVER * OUTLINE.area - TOL:
            empty = OUTLINE.difference(unary_union(list(g.values())))
            parts = sorted(getattr(empty, "geoms", [empty]), key=lambda q: -q.area)
            where = "; ".join(f"{q.area:.1f} m² at {span(q)}" for q in parts[:3] if q.area > 0.1)
            out.append(Problem("gaps", tuple(), f"Rooms fill {filled:.1f} of {OUTLINE.area:g} m², need {COVER * OUTLINE.area:.1f}. "
                               f"Empty: {where}.", COVER * OUTLINE.area - filled))
    return out


LETTER = {"living": "L", "kitchen": "K", "bed1": "1", "bed2": "2", "bath": "B", "hall": "H"}


def ascii_map(plan, cell=0.5):
    """The plan as text, one character per 0.5 m cell, street at the bottom. '.' empty, '#' two rooms overlap,
    ' ' outside the flat (rooms that stick out are drawn there too)."""
    import math
    g = {r["name"]: rect(r) for r in plan["rooms"] if r["w"] > 0 and r["h"] > 0}
    xs = [0.0, W] + [v for p in g.values() for v in (p.bounds[0], p.bounds[2])]
    ys = [0.0, D] + [v for p in g.values() for v in (p.bounds[1], p.bounds[3])]
    i0, i1 = math.floor(min(xs) / cell), math.ceil(max(xs) / cell)
    j0, j1 = math.floor(min(ys) / cell), math.ceil(max(ys) / cell)
    rows = []
    for j in range(j1 - 1, j0 - 1, -1):
        y = (j + 0.5) * cell
        line = ""
        for i in range(i0, i1):
            x = (i + 0.5) * cell
            hit = [n for n, p in g.items() if p.contains(box(x - 0.01, y - 0.01, x + 0.01, y + 0.01))]
            inside = 0 <= x <= W and 0 <= y <= D
            line += "#" if len(hit) > 1 else LETTER.get(hit[0], "?") if hit else ("." if inside else " ")
        rows.append(f"y {j * cell:4.1f} {line}")
    axis = [" "] * (i1 - i0 + 6)
    for i in range(i0, i1 + 1):
        if (i * cell) % 2 == 0:
            for k, ch in enumerate(f"{i * cell:g}"):
                if i - i0 + k < len(axis):
                    axis[i - i0 + k] = ch
    rows.append("x      " + "".join(axis).rstrip())
    key = ", ".join(f"{v} = {k}" for k, v in LETTER.items())
    return ("\n".join(rows) + f"\n(one character = {cell:g} m square; each row is labelled with the y at its bottom edge, "
            f"each x label sits at the left edge of its column; the flat is x 0–{W:g}, y 0–{D:g}, street at the bottom. "
            f"{key}, '.' = empty floor, '#' = overlap, blank = outside the flat)")


def score(problems):
    """Lower is better; 0 means the plan passes."""
    return round(sum(p.amount for p in problems) + len(problems), 3)


if __name__ == "__main__":         # a hand-made plan that should pass, and a broken copy that shouldn't
    ok = {"rooms": [
        {"name": "bed2", "x": 0, "y": 0, "w": 4.3, "h": 2.6},
        {"name": "bath", "x": 0, "y": 2.6, "w": 4.3, "h": 1.6},
        {"name": "bed1", "x": 0, "y": 4.2, "w": 4.3, "h": 2.8},
        {"name": "hall", "x": 4.3, "y": 0, "w": 1.2, "h": 7},
        {"name": "kitchen", "x": 5.5, "y": 0, "w": 4.5, "h": 2.4},
        {"name": "living", "x": 5.5, "y": 2.4, "w": 4.5, "h": 4.6}]}
    print(BRIEF)
    print("hand-made plan:", [p.message for p in check(ok)] or "passes")
    bad = {"rooms": [dict(r) for r in ok["rooms"]]}
    bad["rooms"][4].update(w=3.0, h=2.0)            # small kitchen, gap next to it
    bad["rooms"][0].update(x=-0.5)                  # bed2 sticks out
    bad["rooms"][3].update(y=0.5, h=6.5)            # hall off the street
    bad["rooms"][2].update(h=3.2)                   # bed1 out of the top
    for p in check(bad):
        print(" -", p.kind, "|", p.message)
    print("score", score(check(bad)))
