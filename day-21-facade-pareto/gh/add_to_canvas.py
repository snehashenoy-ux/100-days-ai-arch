# -*- coding: utf-8 -*-
"""Day 21 · adds the Pareto chart + the Hops explainer to the open Day 20 definition (facade.gh).
Run inside Rhino 8 (IronPython): execfile this file. Re-running replaces the Day 21 group.
Needs the Hops server running: ../day-15-llm-hops/.venv/bin/python app.py  (port 6501)
"""
import os
import System
import Grasshopper as gh
from System.Drawing import PointF, RectangleF, Color

D21 = os.path.expanduser("~/Downloads/100-days-ai-arch/day-21-facade-pareto")
GHPY = System.Guid("410755b1-224a-4c1e-a407-bf32fb45ea7e")
ITEM = gh.Kernel.GH_ParamAccess.item
URL = "http://127.0.0.1:6501/explain"
TAG = "Day 21 · trade-offs"

doc = gh.Instances.ActiveCanvas.Document

# remove an earlier Day 21 group and its members
for g in [o for o in doc.Objects if isinstance(o, gh.Kernel.Special.GH_Group) and o.NickName == TAG]:
    for oid in list(g.ObjectIDs):
        m = doc.FindObject(oid, True)
        if m:
            doc.RemoveObject(m, False)
    doc.RemoveObject(g, False)

x0 = max(o.Attributes.Bounds.Right for o in doc.Objects) + 120
y0 = min(o.Attributes.Bounds.Top for o in doc.Objects)
members = []


def add(obj, x, y):
    obj.CreateAttributes()
    obj.Attributes.Pivot = PointF(x, y)
    doc.AddObject(obj, False)
    members.append(obj)
    return obj


def panel(text, x, y, w, h, colour=None):
    p = gh.Kernel.Special.GH_Panel()
    p.CreateAttributes()
    p.UserText = text
    p.NickName = ""
    add(p, x, y)
    p.Attributes.Bounds = RectangleF(x, y, w, h)
    if colour:
        p.Properties.Colour = colour
    return p


def pycomp(nick, path, inputs, outputs, x, y):
    c = gh.Instances.ComponentServer.EmitObject(GHPY)
    add(c, x, y)
    while c.Params.Input.Count:
        c.Params.UnregisterInputParameter(c.Params.Input[0])
    while c.Params.Output.Count > 1:
        c.Params.UnregisterOutputParameter(c.Params.Output[c.Params.Output.Count - 1])
    for name in inputs:
        p = c.CreateParameter(gh.Kernel.GH_ParameterSide.Input, c.Params.Input.Count)
        p.Name = p.NickName = name
        p.Access = ITEM
        p.Optional = True
        c.Params.RegisterInputParam(p)
    for name in outputs:
        p = c.CreateParameter(gh.Kernel.GH_ParameterSide.Output, c.Params.Output.Count)
        p.Name = p.NickName = name
        c.Params.RegisterOutputParam(p)
    c.Params.OnParametersChanged()
    c.VariableParameterMaintenance()
    c.Code = open(path).read()
    c.NickName = c.Name = nick
    return c


def OUT(c, n):
    return [p for p in c.Params.Output if p.NickName == n or p.Name == n][0]


def IN(c, n):
    return [p for p in c.Params.Input if p.NickName == n or p.Name == n][0]


# ---- note + path
panel("DAY 21 · the trade-off curve\n361 facades from the Day 20 run. 48 are on the front:\n"
      "no other facade has more daylight AND less heat.\nA = least heat, C = most light, "
      "B = Day 20's winner (also the knee).\nHops -> local LLM (qwen2.5:7b) explains them to a client.",
      x0, y0, 330, 92, Color.FromArgb(255, 207, 223, 196))
path = panel(os.path.join(D21, "out", "pareto.json"), x0, y0 + 110, 330, 40)

# ---- the chart
par = pycomp("Pareto front", os.path.join(D21, "gh", "pareto_component.py"), ["path", "origin"],
             ["dots", "front", "picks", "axes", "labels", "names", "daylight", "heat", "glass", "top", "bottom"],
             x0 + 90, y0 + 330)          # pivot is the centre: keep it below the panels
IN(par, "path").AddSource(path)

# ---- Hops
proxy = [p for p in gh.Instances.ComponentServer.ObjectProxies if p.Desc.Name == "Hops"][0]
hops = gh.Instances.ComponentServer.EmitObject(proxy.Guid)
add(hops, x0 + 420, y0 + 200)
# Hops caches answers by input (in memory, shared by every Hops component, and on the server): switch both
# off, or a re-solve after changing the server code returns the old answer
from System.Reflection import BindingFlags as BF
for f in ("cacheResultsInMemory", "cacheResultsOnServer"):
    hops.GetType().GetField(f, BF.Instance | BF.NonPublic | BF.Public).SetValue(hops, False)
hops.RemoteDefinitionLocation = URL
hops.NickName = "Explain"
print("hops inputs:", [p.Name for p in hops.Params.Input], "outputs:", [p.Name for p in hops.Params.Output])
for n in ("Names", "Daylight", "Heat", "Glass", "Top", "Bottom"):
    IN(hops, n).AddSource(OUT(par, n.lower()))

# ---- answer panels
ys = y0 + 110
for n, h in (("Headlines", 70), ("Explanations", 230), ("Figures", 90), ("Recommendation", 70), ("Check", 40)):
    p = panel("", x0 + 660, ys, 430, h)
    p.AddSource(OUT(hops, n))
    ys += h + 14

grp = gh.Kernel.Special.GH_Group()
grp.CreateAttributes()
grp.NickName = TAG
grp.Colour = Color.FromArgb(60, 207, 223, 196)
for m in members:
    grp.AddObject(m.InstanceGuid)
doc.AddObject(grp, False)

doc.NewSolution(False)
gh.Instances.ActiveCanvas.Refresh()
print("added Day 21 group at x=%d" % x0)
