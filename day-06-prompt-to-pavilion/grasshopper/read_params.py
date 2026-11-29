"""Grasshopper · Python 3 Script component: read params.json.

Setup in Grasshopper (Rhino 8):
  1. Place a "Python 3 Script" component and paste this code into it.
  2. Zoom in on the component. Inputs: rename x -> path (Type hint: str), delete y.
  3. Outputs: add span, depth, height, cells, opening, curvature, member, seed, rationale
     (remove the default "a" output, or rename it to span).
  4. Wire a File Path component into `path`, right-click it -> "Set one file" ->
     pick day-06-prompt-to-pavilion/params.json, then right-click -> "Synchronise"
     so Grasshopper recomputes every time the file changes.
"""
import json

with open(path) as f:  # noqa: F821  (`path` is the component input)
    p = json.load(f)

span = p["span"]
depth = p["depth"]
height = p["height"]
cells = int(p["cells"])
opening = p["opening"]
curvature = p["curvature"]
member = p["member"]
seed = int(p["seed"])
rationale = p.get("prompt", "") + "\n→ " + p["rationale"]
