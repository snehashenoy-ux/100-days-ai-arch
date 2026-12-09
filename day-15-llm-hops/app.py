"""A local LLM inside Grasshopper, through Hops.

    .venv/bin/python app.py            # serves http://127.0.0.1:6500

In Grasshopper, drop a Hops component and set its path to one of:
    http://127.0.0.1:6500/ask         text in  → text out
    http://127.0.0.1:6500/programme   a brief  → room names, areas and boxes you can see
    http://127.0.0.1:6500/plan        a brief  → a laid-out plan with 3D walls (see layout.py)
Everything runs on this machine through Ollama; nothing leaves the laptop.
"""
import math
import time

import ghhops_server as hs
import ollama
import rhino3dm

import layout
from flask import Flask
from pydantic import BaseModel, Field

DEFAULT_MODEL = "qwen2.5:7b"
DEFAULT_SYSTEM = "You are a concise assistant for architects. Answer in under 80 words."

app = Flask(__name__)
hops = hs.Hops(app)


def chat(messages, model, temperature, schema=None):
    t = time.time()
    res = ollama.chat(model=model or DEFAULT_MODEL, messages=messages,
                      format=schema, options={"temperature": temperature})
    print(f"  {model or DEFAULT_MODEL}: {time.time() - t:.1f} s")
    return res.message.content


# ── 1. text in, text out ────────────────────────────────────────────────

@hops.component(
    "/ask",
    name="Ask LLM",
    nickname="Ask",
    description="Send a prompt to a local LLM (Ollama) and get the answer back as text.",
    inputs=[
        hs.HopsString("Prompt", "P", "What to ask"),
        hs.HopsString("System", "S", "Optional system prompt (who the model should be)", optional=True,
                      default=DEFAULT_SYSTEM),
        hs.HopsString("Model", "M", "Ollama model name", optional=True, default=DEFAULT_MODEL),
        hs.HopsNumber("Temperature", "T", "0 = repeatable, 1 = creative", optional=True, default=0.2),
    ],
    outputs=[hs.HopsString("Answer", "A", "The model's reply")],
)
def ask(prompt, system=DEFAULT_SYSTEM, model=DEFAULT_MODEL, temperature=0.2):
    if not prompt.strip():
        return ""
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    return chat(msgs, model, temperature)


# ── 2. a brief in, geometry out ────────────────────────────────────────

class Room(BaseModel):
    name: str
    area_m2: float = Field(gt=0)


class Programme(BaseModel):
    rooms: list[Room]


PROGRAMME_SYSTEM = """You are an architect writing a room programme from a short brief.
List every space the brief needs:
- every space the brief names (a balcony, a studio, a garage...) gets its own entry;
- a home always has a Kitchen (or Kitchen/Dining), at least one Bath and a Hall;
- add storage where a real plan would have it.
Give each a realistic net area in square metres for European projects
(Bed 10-14, Living 18-28, Kitchen 8-12, Bath 4-6, Hall 4-8, Balcony 4-8).
Use short names (Living, Bed 1, Bath, Studio, Hall). No totals, no explanations."""


def pack(rooms, max_width):
    """Shelf packing: square-ish rooms in rows no wider than max_width (m). Returns rectangles."""
    rects, x, y, row_h, gap = [], 0.0, 0.0, 0.0, 0.6
    for r in sorted(rooms, key=lambda r: -r.area_m2):
        w = math.sqrt(r.area_m2) * (1.25 if r.area_m2 > 12 else 1.0)  # big rooms a bit wider than deep
        d = r.area_m2 / w
        if x > 0 and x + w > max_width:
            x, y, row_h = 0.0, y - row_h - gap, 0.0
        rects.append((r, x, y - d, w, d))
        x += w + gap
        row_h = max(row_h, d)
    return rects


def get_programme(brief, model=DEFAULT_MODEL):
    raw = chat([{"role": "system", "content": PROGRAMME_SYSTEM}, {"role": "user", "content": brief}],
               model, 0.0, schema=Programme.model_json_schema())
    return [r for r in Programme.model_validate_json(raw).rooms if r.area_m2 < 500]


@hops.component(
    "/programme",
    name="Brief to Programme",
    nickname="Prog",
    description="A local LLM turns a brief into rooms with areas; returns names, areas, boxes and label points.",
    inputs=[
        hs.HopsString("Brief", "B", "e.g. 'a 2-bed flat with a home studio'"),
        hs.HopsNumber("Width", "W", "Max row width in metres", optional=True, default=14.0),
        hs.HopsString("Model", "M", "Ollama model name", optional=True, default=DEFAULT_MODEL),
    ],
    outputs=[
        hs.HopsString("Names", "N", "Room names", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Areas", "A", "Room areas in m²", access=hs.HopsParamAccess.LIST),
        hs.HopsCurve("Boxes", "C", "One rectangle per room, area-true, packed in rows", access=hs.HopsParamAccess.LIST),
        hs.HopsPoint("Centres", "P", "Label points", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Total", "T", "Total area in m²"),
    ],
)
def programme(brief, width=14.0, model=DEFAULT_MODEL):
    if not brief.strip():
        return [], [], [], [], 0.0
    rooms = get_programme(brief, model)
    names, areas, boxes, centres = [], [], [], []
    for r, x, y, w, d in pack(rooms, width):
        pts = [rhino3dm.Point3d(*p, 0) for p in ((x, y), (x + w, y), (x + w, y + d), (x, y + d), (x, y))]
        boxes.append(rhino3dm.PolylineCurve(pts))
        centres.append(rhino3dm.Point3d(x + w / 2, y + d / 2, 0))
        names.append(f"{r.name} {r.area_m2:.0f} m²")
        areas.append(round(r.area_m2, 1))
    return names, areas, boxes, centres, round(sum(areas), 1)


# ── 3. a brief in, a plan with walls out ───────────────────────────────

def _rect(x, y, w, d, z=0.0):
    pts = [rhino3dm.Point3d(px, py, z) for px, py in ((x, y), (x + w, y), (x + w, y + d), (x, y + d), (x, y))]
    return rhino3dm.PolylineCurve(pts)


def wall_brep(x1, y1, x2, y2, h, t=layout.WALL_T):
    """Axis-aligned wall centreline → a box, overlapping half a thickness at each end so corners close."""
    x0, x1_ = min(x1, x2) - t / 2, max(x1, x2) + t / 2
    y0, y1_ = min(y1, y2) - t / 2, max(y1, y2) + t / 2
    return rhino3dm.Brep.CreateFromBox(rhino3dm.BoundingBox(x0, y0, 0, x1_, y1_, h))


@hops.component(
    "/plan",
    name="Brief to Plan",
    nickname="Plan",
    description="A local LLM writes the programme; Python lays it out either side of a corridor and builds the walls.",
    inputs=[
        hs.HopsString("Brief", "B", "e.g. 'a 2-bed flat with a home studio and a small balcony'"),
        hs.HopsString("Model", "M", "Ollama model name", optional=True, default=DEFAULT_MODEL),
    ],
    outputs=[
        hs.HopsString("Names", "N", "Room name + area as laid out", access=hs.HopsParamAccess.LIST),
        hs.HopsString("Kinds", "K", "LIVING, BED, KITCHEN, BATH… (for colouring)", access=hs.HopsParamAccess.LIST),
        hs.HopsCurve("Floors", "F", "Room outlines", access=hs.HopsParamAccess.LIST),
        hs.HopsPoint("Centres", "P", "Label points", access=hs.HopsParamAccess.LIST),
        hs.HopsBrep("Walls", "W", "Walls 2.7 m, balcony parapets 1.0 m, doors cut", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Total", "T", "Total indoor area in m²"),
    ],
)
def plan(brief, model=DEFAULT_MODEL):
    if not brief.strip():
        return [], [], [], [], [], 0.0
    p = layout.make_plan([(r.name, r.area_m2) for r in get_programme(brief, model)])
    print(layout.summary(p))
    names = [f"{r.name} {r.real_area:.0f} m²" for r in p.rooms]
    kinds = [r.kind for r in p.rooms]
    floors = [_rect(r.x, r.y, r.w, r.d) for r in p.rooms]
    centres = [rhino3dm.Point3d(*r.centre, 0) for r in p.rooms]
    walls = [wall_brep(*w) for w in p.walls]
    total = round(sum(r.real_area for r in p.rooms if not r.outdoor), 1)
    return names, kinds, floors, centres, walls, total


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=6500, debug=False)
