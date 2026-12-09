"""Text → massing, as a Grasshopper Hops component.

    .venv/bin/python app.py              # http://127.0.0.1:6501/massing

Day 15's server (port 6500) can run alongside it.
"""
import time

import ghhops_server as hs
import rhino3dm
from flask import Flask

import massing

app = Flask(__name__)
hops = hs.Hops(app)


def boxes(fl):
    """Floor plates → Breps. Consecutive identical plates are merged into one taller box."""
    out, k = [], 0
    while k < len(fl):
        j = k
        while j + 1 < len(fl) and fl[j + 1] == fl[k]:
            j += 1
        z0, z1 = k * massing.FLOOR_H, (j + 1) * massing.FLOOR_H
        for x0, y0, x1, y1 in fl[k]:
            out.append(rhino3dm.Brep.CreateFromBox(rhino3dm.BoundingBox(x0, y0, z0, x1, y1, z1)))
        k = j + 1
    return out


@hops.component(
    "/massing",
    name="Text to Massing",
    nickname="Mass",
    description="Describe a building; a local LLM picks massing parameters and Python builds it.",
    inputs=[
        hs.HopsString("Description", "D", "e.g. 'mid-rise, stepped terraces facing south, central courtyard'"),
        hs.HopsBoolean("Guard", "G", "Apply the keyword checks after the LLM", optional=True, default=True),
        hs.HopsString("Model", "M", "Ollama model name", optional=True, default=massing.MODEL),
    ],
    outputs=[
        hs.HopsBrep("Massing", "B", "One box per floor plate (identical floors merged)", access=hs.HopsParamAccess.LIST),
        hs.HopsString("Params", "P", "What the model chose, one line per field", access=hs.HopsParamAccess.LIST),
        hs.HopsString("Reason", "R", "The model's one-line reason"),
        hs.HopsString("Notes", "N", "Clamped values and guard changes", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("GFA", "A", "Gross floor area, m²"),
        hs.HopsNumber("Height", "H", "Height, m"),
    ],
)
def text_to_massing(description, guard=True, model=massing.MODEL):
    if not description.strip():
        return [], [], "", [], 0.0, 0.0
    t = time.time()
    m, notes = massing.ask(description, model)
    if guard:
        m, changes = massing.guard(description, m)
        notes += changes
    fl = massing.floors(m)
    st = massing.stats(m, fl)
    print(f"  {time.time() - t:.1f} s  {description!r} → {m.shape} {st}")
    params = [f"{k}: {v}" for k, v in m.model_dump().items() if k != "reason"]
    return boxes(fl), params, m.reason, notes or ["none"], float(st["gfa_m2"]), float(st["height_m"])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=6501, debug=False)
