# -*- coding: utf-8 -*-
"""Day 20 · replays designs through the live Grasshopper definition and dumps the per-cell results
(run inside Rhino 8 with facade.gh open: execfile this file after setting DESIGNS_IN / DUMP_OUT).

Reads  out/replay.json   [{"id": ..., "a": [12 apertures]}, ...]
Writes out/frames.json   [{"id", "a", "daylight", "heat",
                           "glass": [[x0, z0, x1, z1, kwh_m2], ...],        # facade cells
                           "floor": [[x0, y0, x1, y1, sky_view_pct], ...]}] # floor cells
"""
import os
import json
import System
import Grasshopper as gh

FOLDER = os.path.expanduser("~/Downloads/100-days-ai-arch/day-20-facade-optimiser")
try:
    DESIGNS_IN                                        # set by the caller (e.g. Day 21) to replay other designs
except NameError:
    DESIGNS_IN = os.path.join(FOLDER, "out", "replay.json")
    DUMP_OUT = os.path.join(FOLDER, "out", "frames.json")
doc = gh.Instances.ActiveCanvas.Document
obj = dict((o.NickName, o) for o in doc.Objects if hasattr(o, "NickName"))
sliders = sorted([o for o in doc.Objects if isinstance(o, gh.Kernel.Special.GH_NumberSlider)
                  and len(o.NickName) == 3 and o.NickName.startswith("a")], key=lambda s: s.NickName)
log = [o for o in doc.Objects if isinstance(o, gh.Kernel.Special.GH_BooleanToggle) and o.NickName == "log"][0]


def out(comp, name):
    p = [q for q in comp.Params.Output if q.NickName == name][0]
    return [g for g in p.VolatileData.AllData(True)]


def rects_from_mesh(mesh, values):
    rows = []
    for i in range(mesh.Faces.Count):
        f = mesh.Faces[i]
        pts = [mesh.Vertices[k] for k in (f.A, f.B, f.C, f.D)]
        # mesh vertices are System.Single, which IronPython's json can't write: cast to float
        xs, ys, zs = [float(p.X) for p in pts], [float(p.Y) for p in pts], [float(p.Z) for p in pts]
        rows.append([round(v, 4) for v in (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs), values[i])])
    return rows


designs = json.load(open(DESIGNS_IN))
was_logging = log.Value
log.Value = False
log.ExpireSolution(False)
frames = []
for d in designs:
    for s, v in zip(sliders, d["a"]):
        s.Slider.Value = System.Decimal(v)
        s.ExpireSolution(False)
    doc.NewSolution(False)
    gain, vp, score = obj["Summer solar gain"], obj["ViewPercent"], obj["Score + log"]
    kwh = [float(x.Value) for x in out(gain, "kwh_m2")]
    g = rects_from_mesh(out(gain, "mesh")[0].Value, kwh)
    sv = [float(x.Value) for x in out(vp, "results")]
    f = rects_from_mesh(out(vp, "mesh")[0].Value, sv)
    frames.append({"id": d["id"], "a": d["a"],
                   "daylight": float(out(score, "daylight")[0].Value),
                   "heat": float(out(score, "heat")[0].Value),
                   "glass": [[r[0], r[2], r[3], r[5], r[6]] for r in g],
                   "floor": [[r[0], r[1], r[3], r[4], r[6]] for r in f]})
log.Value = was_logging
log.ExpireSolution(False)
with open(DUMP_OUT, "w") as fh:   # close it, or IronPython truncates
    json.dump(frames, fh)
print("dumped %d frames" % len(frames))
