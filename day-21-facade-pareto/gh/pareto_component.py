# -*- coding: utf-8 -*-
"""Day 21 · GhPython (IronPython 2.7): the Pareto front of the Day 20 run, drawn as geometry, and the
3 picked facades as lists for the Hops /explain component.

Inputs   path    out/pareto.json (from pareto.py)
         origin  where the chart's (heat, daylight) origin sits in the model (Point3d, default 15,0,1)
Outputs  dots     every facade tested (points)
         front    the trade-off curve (polyline through the 48 non-dominated facades)
         picks    circles around the 3 picks
         axes     axis lines + ticks
         labels   label curves (text)
         names, daylight, heat, glass, top, bottom   one item per pick, in order A, B, C -> Hops

The chart is drawn in the XZ plane so it reads in the Front view next to the facade:
x = summer heat (3,000-9,000 kWh over 12 m), z = daylight (1.0-3.5 % over 5 m).
"""
import json
import Rhino.Geometry as rg
import Rhino

H0, H1, D0, D1 = 3000.0, 9000.0, 1.0, 3.5
W, HT = 12.0, 5.0
o = origin if origin else rg.Point3d(15, 0, 1)


def P(heat_kwh, day):
    return rg.Point3d(o.X + (heat_kwh - H0) / (H1 - H0) * W, o.Y, o.Z + (day - D0) / (D1 - D0) * HT)


def text(s, pt, h=0.28, right=False):
    """Text as curves (Grasshopper previews these; TextDots it doesn't)."""
    plane = rg.Plane(pt, rg.Vector3d.XAxis, rg.Vector3d.ZAxis)
    ds = Rhino.RhinoDoc.ActiveDoc.DimStyles.Current
    te = rg.TextEntity.Create(s, plane, ds, False, 0, 0)
    te.TextHeight = h
    crvs = list(te.CreateCurves(ds, False, 1.0, 0.0))
    if right:                                           # right-align: shift left by the text width
        bb = rg.BoundingBox.Empty
        for c in crvs:
            bb.Union(c.GetBoundingBox(True))
        for c in crvs:
            c.Translate(rg.Vector3d(-(bb.Max.X - bb.Min.X), 0, 0))
    return crvs


data = json.load(open(path))
by_n = dict((d["n"], d) for d in data["designs"])
front_ds = [by_n[n] for n in data["front"]]
picks_order = [("cool", "Option A (shaded)"), ("balanced", "Option B (balanced)"), ("bright", "Option C (bright)")]

dots = [P(d["heat"], d["daylight"]) for d in data["designs"] if d["n"] not in set(data["front"])]
front_pts = [P(d["heat"], d["daylight"]) for d in sorted(front_ds, key=lambda d: d["heat"])]
front = rg.PolylineCurve(front_pts)
dots += front_pts

axes, labels = [], []
axes.append(rg.LineCurve(P(H0, D0), P(H1, D0)))
axes.append(rg.LineCurve(P(H0, D0), P(H0, D1)))
for h in range(3000, 9001, 1000):
    axes.append(rg.LineCurve(P(h, D0), P(h, D0) + rg.Vector3d(0, 0, -0.15)))
    labels += text("{:,}".format(h), P(h, D0) + rg.Vector3d(-0.3, 0, -0.55), 0.22)
for dd in (1.0, 1.5, 2.0, 2.5, 3.0, 3.5):
    axes.append(rg.LineCurve(P(H0, dd), P(H0, dd) + rg.Vector3d(-0.15, 0, 0)))
    labels += text("%.1f" % dd, P(H0, dd) + rg.Vector3d(-0.3, 0, -0.11), 0.22, right=True)
labels += text("summer heat on the glass, kWh  (less is better)", P(H0, D0) + rg.Vector3d(3.0, 0, -1.1), 0.26)
labels += text("daylight %  (more is better)", P(H0, D1) + rg.Vector3d(0, 0, 0.35), 0.26)
labels += text("%d facades tested · %d on the trade-off curve" % (len(data["designs"]), len(front_ds)),
               P(H0, D1) + rg.Vector3d(0, 0, 1.0), 0.36)

picks, names, daylight, heat, glass, top, bottom = [], [], [], [], [], [], []
for key, name in picks_order:
    d = by_n[data["picks"][key]]
    c = P(d["heat"], d["daylight"])
    picks.append(rg.Circle(rg.Plane(c, rg.Vector3d.XAxis, rg.Vector3d.ZAxis), 0.22).ToNurbsCurve())
    labels += text("%s  #%d" % (name.split(" ")[1], d["n"]), c + rg.Vector3d(0.35, 0, 0.12), 0.3)
    names.append(name)
    daylight.append(d["daylight"])
    heat.append(d["heat"])
    glass.append(d["wwr"])
    top.append(d["top"])
    bottom.append(d["bottom"])
