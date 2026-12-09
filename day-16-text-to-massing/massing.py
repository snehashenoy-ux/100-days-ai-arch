"""A description → massing parameters (LLM) → floor plates (plain Python).

The LLM only fills in a small, bounded schema. Everything geometric is rules:
  shape      bar · L · U · courtyard · tower, built from axis-aligned rectangles
  facing     the main façade's direction; U and L open towards it, terraces step down towards it
  setbacks   every N floors the plate retreats by S metres on the facing side
Floors are 3.2 m. Coordinates are metres, +y = north, origin at the massing's centre.

    .venv/bin/python massing.py "mid-rise, stepped terraces facing south, central courtyard"
"""
import json
import math
import sys
from typing import Literal

from pydantic import BaseModel, Field

FLOOR_H = 3.2
MODEL = "qwen2.5:7b"


class Massing(BaseModel):
    reason: str = Field(description="under 25 words: how the description maps to these numbers")
    shape: Literal["bar", "L", "U", "courtyard", "tower"]
    floors: int = Field(ge=1, le=40)
    length_m: float = Field(ge=10, le=120, description="longest side of the footprint")
    width_m: float = Field(ge=8, le=120, description="the other side of the footprint")
    wing_depth_m: float = Field(ge=8, le=20, description="thickness of each wing for L / U / courtyard")
    courtyard_ratio: float = Field(ge=0, le=0.6, description="open area / footprint area, courtyard shape only")
    facing: Literal["N", "S", "E", "W"]
    setback_every: int = Field(ge=0, le=10, description="floors between setbacks; 0 = no setbacks")
    setback_m: float = Field(ge=0, le=8)
    setback_all_sides: bool = Field(False, description="true = wedding cake / ziggurat; false = terraces on the facing side")


SYSTEM_V1 = """You turn an architect's short description of a building into massing parameters.
Return every field. Use these anchors:
- floors: low-rise 1-3, mid-rise 4-8, high-rise 9-15, tower 16-40. Floors are 3.2 m.
- shape: "bar" = one long block; "L" and "U" = wings around an open side; "courtyard" = closed ring
  around a central void; "tower" = compact footprint, length and width both under 40 m.
- length_m / width_m: a bar is long and thin (e.g. 60 x 14); a Barcelona perimeter block is 60 x 60;
  a slender tower is about 25 x 25. width_m is never more than length_m.
- wing_depth_m: 10-14 for housing (light from both sides), up to 20 for offices.
- courtyard_ratio: only for shape "courtyard"; 0.3 is a typical block, 0.5 a generous garden. Else 0.
- facing: the side the main façade, the open arms, or the terraces face. "Facing the sea to the west" = W.
  If nothing is said, use S.
- setbacks: "stepped", "terraces" or "ziggurat" means setback_every 1-3 and setback_m 2-4.
  Otherwise setback_every 0 and setback_m 0.
Write the reason first, then the numbers."""

SYSTEM = None  # set after v2

# v2: what v1 got wrong, fixed one rule at a time (see README)
SYSTEM_V2 = """You turn an architect's short description of a building into massing parameters.
Return every field.
- floors: if the description states a number of floors or storeys, use EXACTLY that number.
  Otherwise: low-rise 1-3, mid-rise 5-8, high-rise 9-15, tower 16-40. Floors are 3.2 m.
- shape: "bar" = one long block; "L" and "U" = wings around an open side; "courtyard" = closed ring
  around a central void (a perimeter block, an urban block, a cloister, "around a courtyard");
  "tower" = compact footprint.
- length_m / width_m (both at least 8; width_m never more than length_m):
  a house is about 12 x 9; a bar is long and thin (e.g. 60 x 14); a Barcelona block is 110 x 110;
  a tower is 30 x 30, a SLENDER tower 20 x 18 or less.
- wing_depth_m: 10-14 for housing, 12-16 for schools, up to 20 for offices.
- courtyard_ratio: only for shape "courtyard" (0.3 typical, 0.5 generous). Otherwise exactly 0.
- facing: the side the main façade, the open arms, or the terraces face. "Facing the sea to the west" = W,
  "opens to the east" = E, "garden to the north" = N. If nothing is said, use S.
- setbacks: "stepped", "terraces", "ziggurat", "wedding cake", "pyramid" mean setback_every 1-3 and
  setback_m 2-4; otherwise setback_every 0 and setback_m 0.
  setback_all_sides: true for ziggurat / wedding cake / pyramid (steps on every side),
  false for terraces that face one direction.
Write the reason first, then the numbers."""

# v3: v2 added setbacks and courtyards nobody asked for, so say what the default is.
SYSTEM = SYSTEM_V2.replace("Return every field.", """Return every field. Do NOT add features the description does not ask for:
unless it says stepped / terraces / ziggurat / wedding cake / pyramid, setback_every and setback_m are 0;
unless the shape is "courtyard", courtyard_ratio is 0. "Wedding cake" and "ziggurat" are towers or blocks
with setback_all_sides true, never a bar.""")


def clamp(raw):
    """Ollama's `format=` enforces the JSON shape and the Literal choices, but not ge/le bounds.
    Pull out-of-range numbers back inside and say which ones moved."""
    fixed = []
    for name, f in Massing.model_fields.items():
        lo = next((m.ge for m in f.metadata if hasattr(m, "ge")), None)
        hi = next((m.le for m in f.metadata if hasattr(m, "le")), None)
        v = raw.get(name)
        if isinstance(v, (int, float)) and lo is not None and hi is not None and not lo <= v <= hi:
            raw[name] = min(max(v, lo), hi)
            fixed.append(f"{name} {v}→{raw[name]}")
    return raw, fixed


def ask(description, model=MODEL, system=None):
    """Returns (Massing, list of clamped fields)."""
    import ollama
    res = ollama.chat(model=model, format=Massing.model_json_schema(), options={"temperature": 0},
                      messages=[{"role": "system", "content": system or SYSTEM},
                                {"role": "user", "content": description}])
    raw, fixed = clamp(json.loads(res.message.content))
    return Massing.model_validate(raw), fixed


STEP_WORDS = ("step", "terrace", "ziggurat", "wedding cake", "pyramid", "setback")
ALL_SIDES_WORDS = ("ziggurat", "wedding cake", "pyramid")
COURTYARD_WORDS = ("courtyard", "perimeter block", "cloister")


def guard(description, m):
    """Deterministic checks after the LLM: features only when the words ask for them.
    Returns (Massing, list of changes). This is code, not AI: it only overrides what the text contradicts."""
    d = description.lower()
    q, changes = m.model_dump(), []
    wants_steps = any(w in d for w in STEP_WORDS)
    if not wants_steps and (q["setback_every"] or q["setback_m"]):
        q["setback_every"], q["setback_m"], q["setback_all_sides"] = 0, 0.0, False
        changes.append("setbacks removed (not asked for)")
    all_sides = any(w in d for w in ALL_SIDES_WORDS)
    if wants_steps and all_sides and not q["setback_all_sides"]:
        q["setback_all_sides"] = True
        changes.append("setbacks on all sides")
    if wants_steps and not all_sides and q["setback_all_sides"]:      # plain "stepped" = terraces on one side
        q["setback_all_sides"] = False
        changes.append("terraces on the facing side only")
    if any(w in d for w in COURTYARD_WORDS) and q["shape"] != "courtyard":
        changes.append(f"shape {q['shape']}→courtyard")
        q["shape"] = "courtyard"
        q["courtyard_ratio"] = q["courtyard_ratio"] or 0.3
    if q["shape"] != "courtyard" and q["courtyard_ratio"]:
        q["courtyard_ratio"] = 0.0
    if "slender" in d and max(q["length_m"], q["width_m"]) > 22:
        changes.append(f"slender: {q['length_m']:.0f}x{q['width_m']:.0f}→20x18")
        q["length_m"], q["width_m"] = 20.0, 18.0
    return Massing.model_validate(q), changes


# ── geometry ───────────────────────────────────────────────────────────────

def footprint(m):
    """Rectangles (x0, y0, x1, y1) in a local frame where the facing side is -y and length runs along x."""
    L, W = max(m.length_m, m.width_m), min(m.length_m, m.width_m)
    if m.shape == "tower":
        L, W = min(L, 40.0), min(W, 40.0)
    d = min(m.wing_depth_m, W / 2 - 1, L / 2 - 1) if m.shape != "bar" else W
    if m.shape in ("bar", "tower"):
        return [(0, 0, L, W)]
    if m.shape == "L":
        return [(0, W - d, L, W), (0, 0, d, W - d)]
    if m.shape == "U":
        return [(0, W - d, L, W), (0, 0, d, W - d), (L - d, 0, L, W - d)]
    # courtyard: a ring whose void is courtyard_ratio of the footprint; (L-2t)(W-2t) = r·L·W
    r = max(m.courtyard_ratio, 0.15)
    a, b, c = 4.0, -2.0 * (L + W), L * W * (1 - r)
    t = (-b - math.sqrt(b * b - 4 * a * c)) / (2 * a)
    t = max(6.0, min(t, W / 2 - 3))
    return [(0, 0, L, t), (0, W - t, L, W), (0, t, t, W - t), (L - t, t, L, W - t)]


def floors(m):
    """One list of rectangles per floor, in world coordinates (centred, rotated to face m.facing)."""
    base = footprint(m)
    out = []
    bx0, by0 = min(r[0] for r in base), min(r[1] for r in base)
    bx1, by1 = max(r[2] for r in base), max(r[3] for r in base)
    for k in range(m.floors):
        steps = k // m.setback_every if m.setback_every else 0
        cut = steps * m.setback_m
        if m.setback_all_sides:                                # wedding cake: retreat from every outer edge
            box = (bx0 + cut, by0 + cut, bx1 - cut, by1 - cut)
        else:                                                  # terraces: retreat from the facing (-y) side only
            box = (bx0, by0 + cut, bx1, by1)
        plate = [(max(x0, box[0]), max(y0, box[1]), min(x1, box[2]), min(y1, box[3])) for x0, y0, x1, y1 in base]
        plate = [r for r in plate if r[2] - r[0] > 2.0 and r[3] - r[1] > 2.0]
        if not plate:
            break
        out.append(plate)
    xs = [v for r in base for v in (r[0], r[2])]
    ys = [v for r in base for v in (r[1], r[3])]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    rot = {"S": 0, "E": 1, "N": 2, "W": 3}[m.facing]        # quarter turns CCW: local -y → facing

    def world(x, y):
        x, y = x - cx, y - cy
        for _ in range(rot):
            x, y = -y, x
        return x, y

    def rect(r):
        (ax, ay), (bx, by) = world(r[0], r[1]), world(r[2], r[3])
        return (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))

    return [[rect(r) for r in plate] for plate in out]


def stats(m, fl):
    gfa = sum((r[2] - r[0]) * (r[3] - r[1]) for plate in fl for r in plate)
    xs = [v for r in fl[0] for v in (r[0], r[2])]
    ys = [v for r in fl[0] for v in (r[1], r[3])]
    return {"floors": len(fl), "height_m": round(len(fl) * FLOOR_H, 1), "gfa_m2": round(gfa),
            "footprint_m": [round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)]}


if __name__ == "__main__":
    desc = sys.argv[1] if len(sys.argv) > 1 else "mid-rise, stepped terraces facing south, central courtyard"
    m, fixed = ask(desc)
    print(json.dumps(m.model_dump(), indent=1), "clamped:", fixed)
    print(stats(m, floors(m)))
