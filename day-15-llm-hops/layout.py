"""Room programme → a small plan: two bands of rooms either side of a corridor.

Pure Python (no Rhino), shared by the Hops server and the reel.

  north band  bedrooms, studio, and a stacked column of bath / WC / storage
  corridor    1.2 m wide, the full length: this *is* the hall, entered from the west end
  south band  living, kitchen / dining, garage
  balcony     hung off the south side of the living room

Each band is one depth; a room's width is area / depth. The shorter band's biggest room
is stretched so both bands end flush, so a few areas grow a little (reported).
Walls are found from the room edges, shared edges become one wall, and doors are cut
where rooms meet the corridor.
"""
from dataclasses import dataclass, field

CORRIDOR_W = 1.2
NORTH_D, SOUTH_D, BALCONY_D = 3.6, 4.2, 1.6
WALL_H, PARAPET_H, WALL_T = 2.7, 1.0, 0.15
DOOR_W, FRONT_DOOR_W = 0.9, 1.0

KINDS = {  # keyword → (kind, band)
    "bed": ("BED", "N"), "studio": ("STUDIO", "N"), "office": ("STUDIO", "N"), "study": ("STUDIO", "N"),
    "bath": ("BATH", "W"), "wc": ("BATH", "W"), "toilet": ("BATH", "W"), "shower": ("BATH", "W"),
    "stor": ("STORAGE", "W"), "utility": ("STORAGE", "W"), "laundry": ("STORAGE", "W"), "closet": ("STORAGE", "W"),
    "pantry": ("STORAGE", "W"),
    "living": ("LIVING", "S"), "lounge": ("LIVING", "S"), "kitchen": ("KITCHEN", "S"), "dining": ("KITCHEN", "S"),
    "garage": ("GARAGE", "S"),
    "balcony": ("BALCONY", "B"), "terrace": ("BALCONY", "B"), "garden": ("BALCONY", "B"),
    "hall": ("HALL", "C"), "entr": ("HALL", "C"), "corridor": ("HALL", "C"), "circulation": ("HALL", "C"),
}


def classify(name):
    n = name.lower()
    for k, v in KINDS.items():
        if k in n:
            return v
    return ("OTHER", "S")


@dataclass
class Room:
    name: str
    kind: str
    area: float               # what the LLM asked for
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    d: float = 0.0
    outdoor: bool = False

    @property
    def real_area(self):
        return round(self.w * self.d, 1)

    @property
    def centre(self):
        return (self.x + self.w / 2, self.y + self.d / 2)


@dataclass
class Plan:
    rooms: list
    walls: list = field(default_factory=list)   # (x1, y1, x2, y2, height), axis-aligned centrelines
    doors: list = field(default_factory=list)   # (x, y, width, axis)
    width: float = 0.0
    depth: float = 0.0


def make_plan(programme):
    """programme: list of (name, area_m2). Returns a Plan."""
    north, wet, south, balc, halls = [], [], [], [], []
    for name, area in programme:
        kind, band = classify(name)
        r = Room(name, kind, float(area), outdoor=(band == "B"))
        {"N": north, "W": wet, "S": south, "B": balc, "C": halls}[band].append(r)
    # Balance the bands: a studio can sit on either side; move it south if that evens them out.
    def lens():
        return sum(r.area for r in north + wet) / NORTH_D, sum(r.area for r in south) / SOUTH_D
    for st in [r for r in north if r.kind == "STUDIO"]:
        n, s_ = lens()
        if abs((n - st.area / NORTH_D) - (s_ + st.area / SOUTH_D)) < abs(n - s_):
            north.remove(st)
            south.append(st)
    # North band, west → east: bedrooms (largest first), the wet stack in the middle, studio last.
    beds = sorted([r for r in north if r.kind == "BED"], key=lambda r: -r.area)
    others = [r for r in north if r.kind != "BED"]
    order = beds[:1] + beds[1:] + others
    y0 = CORRIDOR_W / 2
    x = 0.0
    north_cols = []
    mid = max(1, len(order) // 2)
    for i, r in enumerate(order):
        if i == mid and wet:
            north_cols.append(wet)
        north_cols.append([r])
    if wet and not order:
        north_cols.append(wet)
    if wet and len(order) == 1:
        north_cols.append(wet) if wet not in north_cols else None
    for col in north_cols:
        w = sum(r.area for r in col) / NORTH_D
        yy = y0
        for r in col:
            r.x, r.w = x, w
            r.d = r.area / w
            r.y = yy
            yy += r.d
        x += w
    north_len = x

    # South band, west → east: kitchen, living, studio, then garage / other.
    # Its depth flexes (3.4–5.0 m) so it ends close to where the north band does.
    rank = {"KITCHEN": 0, "LIVING": 1, "STUDIO": 2, "OTHER": 3, "GARAGE": 4}
    south.sort(key=lambda r: rank.get(r.kind, 3))
    a_south = sum(r.area for r in south)
    sd = min(4.6, max(3.4, a_south / north_len)) if north_len and a_south else SOUTH_D
    x = 0.0
    for r in south:
        r.w, r.d = max(r.area / sd, 2.4), sd   # nothing narrower than 2.4 m on the living side
        r.x, r.y = x, -CORRIDOR_W / 2 - sd
        x += r.w
    south_len = x

    # Make both bands end flush: widen every room of the shorter band by the same factor.
    L = max(north_len, south_len, 3.0)
    if south and south_len < L:
        f = L / south_len
        for r in south:
            r.w *= f
        _restack(south)
    if north_cols and north_len < L:
        f = L / north_len
        x = 0.0
        for c in north_cols:
            for r in c:
                r.w *= f
                r.x = x
            x += c[0].w

    # The LLM's hall becomes the corridor (its area is whatever the corridor needs).
    corridor = Room(halls[0].name if halls else "Hall", "HALL", sum(h.area for h in halls),
                    0.0, -CORRIDOR_W / 2, L, CORRIDOR_W)
    rooms = [corridor] + [r for c in north_cols for r in c] + south

    # Balconies hang off the living room (or the widest south room).
    host = next((r for r in south if r.kind == "LIVING"), max(south, key=lambda r: r.w) if south else corridor)
    bx = host.x
    for b in balc:
        b.d = BALCONY_D
        b.w = min(b.area / BALCONY_D, max(host.w, 2.0))
        b.x, b.y = bx, host.y - BALCONY_D
        bx += b.w
        rooms.append(b)

    plan = Plan(rooms, width=L)
    ys = [r.y for r in rooms] + [r.y + r.d for r in rooms]
    plan.depth = max(ys) - min(ys)
    _walls(plan, corridor, host)
    return plan


def _restack(band):
    x = 0.0
    for r in band:
        r.x = x
        x += r.w


# ── walls ──────────────────────────────────────────────────────────────

def _r(v):
    return round(v, 3)


def _walls(plan, corridor, host):
    # Every room edge, as (axis, line coordinate, start, end, indoor?)
    edges = []
    for r in plan.rooms:
        x0, y0, x1, y1 = r.x, r.y, r.x + r.w, r.y + r.d
        edges += [("H", y0, x0, x1, not r.outdoor), ("H", y1, x0, x1, not r.outdoor),
                  ("V", x0, y0, y1, not r.outdoor), ("V", x1, y0, y1, not r.outdoor)]
    # Split each line at every breakpoint so shared stretches can be merged.
    lines = {}
    for ax, c, a, b, indoor in edges:
        lines.setdefault((ax, _r(c)), []).append((min(a, b), max(a, b), indoor))
    # Door gaps: rooms that touch the corridor get one door on that edge; the corridor's west
    # end gets the front door; the living room gets a door onto the balcony.
    gaps = {}
    for r in plan.rooms:
        if r is corridor or r.outdoor:
            continue
        for yline in (corridor.y, corridor.y + corridor.d):
            if abs(r.y - yline) < 1e-6 or abs(r.y + r.d - yline) < 1e-6:
                cx = r.x + min(r.w / 2, 0.4 + DOOR_W / 2) if r.w > 1.6 else r.x + r.w / 2
                gaps.setdefault(("H", _r(yline)), []).append((cx - DOOR_W / 2, cx + DOOR_W / 2))
                plan.doors.append((cx, yline, DOOR_W, "H"))
    gaps.setdefault(("V", _r(corridor.x)), []).append((corridor.y + 0.1, corridor.y + 0.1 + FRONT_DOOR_W))
    plan.doors.append((corridor.x, corridor.y + 0.6, FRONT_DOOR_W, "V"))
    if any(r.outdoor for r in plan.rooms):
        cx = host.x + host.w / 2
        gaps.setdefault(("H", _r(host.y)), []).append((cx - 0.75, cx + 0.75))
        plan.doors.append((cx, host.y, 1.5, "H"))

    for (ax, c), spans in lines.items():
        cuts = sorted({_r(v) for s in spans for v in s[:2]})
        pieces = []
        for a, b in zip(cuts, cuts[1:]):
            m = (a + b) / 2
            covering = [s for s in spans if s[0] - 1e-6 <= m <= s[1] + 1e-6]
            if not covering:
                continue
            indoor = sum(1 for s in covering if s[2])
            h = WALL_H if indoor else PARAPET_H
            pieces.append([a, b, h])
        # cut door gaps
        for g0, g1 in gaps.get((ax, c), []):
            new = []
            for a, b, h in pieces:
                if b <= g0 or a >= g1:
                    new.append([a, b, h])
                    continue
                if a < g0:
                    new.append([a, g0, h])
                if b > g1:
                    new.append([g1, b, h])
            pieces = new
        # merge neighbours of equal height
        merged = []
        for p in sorted(pieces):
            if merged and abs(merged[-1][1] - p[0]) < 1e-6 and merged[-1][2] == p[2]:
                merged[-1][1] = p[1]
            else:
                merged.append(p)
        for a, b, h in merged:
            if b - a < 0.05:
                continue
            plan.walls.append((a, c, b, c, h) if ax == "H" else (c, a, c, b, h))
    return plan


def summary(plan):
    rows = [f"{r.name:<16}{r.kind:<9}asked {r.area:5.1f}  got {r.real_area:5.1f} m²  {r.w:4.1f} × {r.d:4.1f}"
            for r in plan.rooms]
    rows.append(f"footprint {plan.width:.1f} × {plan.depth:.1f} m, {len(plan.walls)} walls, {len(plan.doors)} doors")
    return "\n".join(rows)


if __name__ == "__main__":
    demo = [("Living", 24), ("Bed 1", 12), ("Bed 2", 10), ("Studio", 10), ("Kitchen/Dining", 9),
            ("Hall", 6), ("Balcony", 6), ("Bath", 5), ("Storage", 3)]
    print(summary(make_plan(demo)))
