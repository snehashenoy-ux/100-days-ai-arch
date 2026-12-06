# -*- coding: utf-8 -*-
"""Day 09 · AI advisor (GhPython, IronPython 2.7).

Turns LB Direct Sun Hours output into the summary JSON, asks the LLM on a click,
shows the checked advice, and can apply the top passing suggestion by moving
its slider. The actual work runs in the project's Python (gh_bridge.py →
advisor.py), so the logic is the same as run.py.

Inputs:  folder (str)  path to day-09-sun-hours-advisor/
         h_north, h_east, h_south, h_west (float, from the sliders)
         points (list) LB Direct Sun Hours points
         results (list) LB Direct Sun Hours results, same order
         grid (float)  grid size used by LB Direct Sun Hours
         ask (bool)    Button: call the LLM (Grasshopper waits ~1 min)
         apply (bool)  Button: move the slider of the top passing suggestion
         log (bool)    Toggle: append each answer to data/advisor_pairs.jsonl
Outputs: summary, advice (str), courtyard_pct (float)
"""
import json
import os
import tempfile

import System
import Grasshopper as gh
import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc

PY = os.path.join(folder, ".venv", "bin", "python")
BRIDGE = os.path.join(folder, "gh_bridge.py")
KEY = "day09_advice"


def bridge(req):
    path = os.path.join(tempfile.gettempdir(), "day09_request.json")
    with open(path, "w") as f:
        f.write(json.dumps(req))
    psi = System.Diagnostics.ProcessStartInfo(PY, '"%s" "%s"' % (BRIDGE, path))
    psi.UseShellExecute = False
    psi.RedirectStandardOutput = True
    psi.RedirectStandardError = True
    psi.WorkingDirectory = folder
    for var in ("PYTHONHOME", "PYTHONPATH", "PYTHONEXECUTABLE"):   # Rhino's own Python sets these
        if psi.EnvironmentVariables.ContainsKey(var):
            psi.EnvironmentVariables.Remove(var)
    p = System.Diagnostics.Process.Start(psi)
    out, err = p.StandardOutput.ReadToEnd(), p.StandardError.ReadToEnd()
    p.WaitForExit()
    if p.ExitCode != 0:
        raise Exception(err[-800:])
    return json.loads(out)


heights = {"h_north": h_north, "h_east": h_east, "h_south": h_south, "h_west": h_west}


def group(p):
    """LB Direct Sun Hours returns one flat list, so sort points by where they are:
    on the ground → courtyard, otherwise the wing whose 45° wedge they sit in."""
    if p.Z < 0.5:
        return "courtyard"
    if abs(p.Y) >= abs(p.X):
        return "north" if p.Y > 0 else "south"
    return "east" if p.X > 0 else "west"


sc.doc = ghdoc                       # untyped geometry inputs arrive as ids in the GH document
pts = [rs.coerce3dpoint(p) for p in points]
sc.doc = Rhino.RhinoDoc.ActiveDoc
cells = [[group(p), p.Z, float(h), grid * grid] for p, h in zip(pts, results)]

req = {"heights": heights, "cells": cells, "possible": 10, "ask": bool(ask), "log": bool(log)}
reply = bridge(req)
summary = json.dumps(reply["summary"], indent=1)
courtyard_pct = reply["summary"]["courtyard"]["pct_area_with_2h_or_more"]
if reply["advice"]:
    sc.sticky[KEY] = {"heights": heights, "advice": reply["advice"], "checks": reply["checks"]}

cached = sc.sticky.get(KEY)
if apply and cached:
    top = next((s for s, c in zip(cached["advice"]["suggestions"], cached["checks"]) if c["ok"]), None)
    if top:
        name = top["slider"]
        param = [p for p in ghenv.Component.Params.Input if p.NickName == name][0]
        for src in param.Sources:
            slider = src.Attributes.GetTopLevel.DocObject
            if isinstance(slider, gh.Kernel.Special.GH_NumberSlider):
                doc = ghenv.Component.OnPingDocument()
                doc.ScheduleSolution(10, lambda d: slider.SetSliderValue(System.Decimal(top["new_value_m"])))

if cached:
    stale = cached["heights"] != heights
    lines = []
    if stale:
        lines.append("(heights changed since this advice. Click ask again.)")
    lines.append(cached["advice"].get("summary", ""))
    for i, (s, c) in enumerate(zip(cached["advice"]["suggestions"], cached["checks"])):
        mark = "OK" if c["ok"] else "FLAGGED: " + "; ".join(c["notes"])
        lines.append("%d. %s [%s -> %g m] %s\n   %s" % (i + 1, s["action"], s["slider"], s["new_value_m"], mark, s["reason"]))
    advice = "\n".join(lines)
else:
    advice = "Click ask."
