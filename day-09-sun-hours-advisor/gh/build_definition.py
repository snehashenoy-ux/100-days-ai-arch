# -*- coding: utf-8 -*-
"""Day 09 · builds sun_advisor.gh on the open Grasshopper canvas (run inside Rhino 8,
IronPython: execfile on this file). Places and wires:

  sliders → Eixample massing → LB Direct Sun Hours ← LB SunPath ← LB Construct Location + LB Analysis Period
                                        ↓
                                   AI advisor (Buttons: ask, apply) → panels
"""
import os
import System
import Grasshopper as gh
from System.Drawing import PointF

FOLDER = os.path.expanduser("~/Downloads/100-days-ai-arch/day-09-sun-hours-advisor")
U = os.path.expanduser("~/Library/Application Support/McNeel/Rhinoceros/8.0/Plug-ins/"
                       "Grasshopper (b45a29b1-4343-4035-989e-044e8580d9cf)/UserObjects/ladybug_grasshopper/user_objects/")
GHPY = System.Guid("410755b1-224a-4c1e-a407-bf32fb45ea7e")
ITEM, LIST, TREE = gh.Kernel.GH_ParamAccess.item, gh.Kernel.GH_ParamAccess.list, gh.Kernel.GH_ParamAccess.tree

canvas = gh.Instances.ActiveCanvas
old_docs = [d for d in gh.Instances.DocumentServer
            if not d.FilePath or d.FilePath.endswith("sun_advisor.gh")]
doc = gh.Kernel.GH_Document()
gh.Instances.DocumentServer.AddDocument(doc)
canvas.Document = doc                                # switch first, then drop earlier builds
for old in old_docs:
    old.Enabled = False
    gh.Instances.DocumentServer.RemoveDocument(old)


def add(obj, x, y):
    obj.CreateAttributes()
    obj.Attributes.Pivot = PointF(x, y)
    doc.AddObject(obj, False)
    return obj


def lb(name, x, y):
    return add(gh.Kernel.GH_UserObject(U + name + ".ghuser").InstantiateObject(), x, y)


def slider(nick, val, lo, hi, x, y, dec=0):
    s = gh.Kernel.Special.GH_NumberSlider()
    s.CreateAttributes()
    s.Slider.Minimum, s.Slider.Maximum, s.Slider.DecimalPlaces = System.Decimal(lo), System.Decimal(hi), dec
    s.SetSliderValue(System.Decimal(val))
    s.NickName = nick
    return add(s, x, y)


def panel(text, x, y, w=None, h=None):
    p = gh.Kernel.Special.GH_Panel()
    p.CreateAttributes()
    p.UserText = text
    p.NickName = ""
    add(p, x, y)
    if w:
        p.Attributes.Bounds = System.Drawing.RectangleF(x, y, w, h)
    return p


def button(nick, x, y):
    b = gh.Kernel.Special.GH_ButtonObject()
    b.NickName = nick
    return add(b, x, y)


def toggle(nick, val, x, y):
    t = gh.Kernel.Special.GH_BooleanToggle()
    t.NickName, t.Value = nick, val
    return add(t, x, y)


def pycomp(nick, path, inputs, outputs, x, y):
    c = gh.Instances.ComponentServer.EmitObject(GHPY)
    add(c, x, y)
    while c.Params.Input.Count:
        c.Params.UnregisterInputParameter(c.Params.Input[0])
    while c.Params.Output.Count > 1:
        c.Params.UnregisterOutputParameter(c.Params.Output[c.Params.Output.Count - 1])
    for name, access in inputs:
        p = c.CreateParameter(gh.Kernel.GH_ParameterSide.Input, c.Params.Input.Count)
        p.Name = p.NickName = name
        p.Access = access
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


def IN(c, n):
    return [p for p in c.Params.Input if p.NickName == n or p.Name == n][0]


def OUT(c, n):
    return [p for p in c.Params.Output if p.NickName == n or p.Name == n][0]


def wire(src, comp, name):
    IN(comp, name).AddSource(src)


# ---------------------------------------------------------------- inputs
sliders = {}
for k, s in enumerate(["h_north", "h_east", "h_south", "h_west"]):
    sliders[s] = slider(s, 27, 6, 30, 40, 60 + k * 30)
grid = slider("grid", 2, 1, 4, 40, 200, 1)

# ---------------------------------------------------------------- massing
mass = pycomp("Eixample massing", os.path.join(FOLDER, "gh", "massing_component.py"),
              [(s, ITEM) for s in sliders], ["analysis", "tags", "context"], 330, 80)
for s, sl in sliders.items():
    wire(sl, mass, s)
OUT(mass, "analysis").Hidden = True

# ---------------------------------------------------------------- sun
loc = lb("LB Construct Location", 330, 330)
for name, val, y in (("_name_", "Barcelona", 300), ("_latitude_", "41.39", 330), ("_longitude_", "2.17", 360),
                     ("_time_zone_", "1", 390), ("_elevation_", "12", 420)):
    wire(panel(val, 120, y), loc, name)
per = lb("LB Analysis Period", 330, 520)
for name, val, y in (("_start_month_", "3", 470), ("_start_day_", "21", 500), ("_start_hour_", "8", 530),
                     ("_end_month_", "3", 560), ("_end_day_", "21", 590), ("_end_hour_", "18", 620),
                     ("_timestep_", "4", 650)):
    wire(panel(val, 120, y), per, name)
sp = lb("LB SunPath", 600, 420)
wire(OUT(loc, "location"), sp, "_location")
wire(OUT(per, "hoys"), sp, "hoys_")
sp.Hidden = True

dsh = lb("LB Direct Sun Hours", 900, 200)
wire(OUT(sp, "vectors"), dsh, "_vectors")
wire(panel("4", 700, 250), dsh, "_timestep_")
wire(OUT(mass, "analysis"), dsh, "_geometry")
wire(OUT(mass, "context"), dsh, "context_")
wire(grid, dsh, "_grid_size")
wire(panel("0.1", 700, 330), dsh, "_offset_dist_")
wire(toggle("run", True, 700, 370), dsh, "_run")

# ---------------------------------------------------------------- advisor
adv = pycomp("AI advisor", os.path.join(FOLDER, "gh", "advisor_component.py"),
             [("folder", ITEM)] + [(s, ITEM) for s in sliders] +
             [("points", LIST), ("results", LIST), ("grid", ITEM),
              ("ask", ITEM), ("apply", ITEM), ("log", ITEM)],
             ["summary", "advice", "courtyard_pct"], 1250, 200)
wire(panel(FOLDER, 1000, 20), adv, "folder")
for s, sl in sliders.items():
    wire(sl, adv, s)
wire(OUT(dsh, "points"), adv, "points")
wire(OUT(dsh, "results"), adv, "results")
wire(grid, adv, "grid")
wire(button("ask", 1080, 420), adv, "ask")
wire(button("apply", 1080, 450), adv, "apply")
wire(toggle("log", False, 1080, 480), adv, "log")
out_adv = panel("", 1450, 120, 520, 360)
out_adv.AddSource(OUT(adv, "advice"))
out_pct = panel("", 1450, 500, 160, 40)
out_pct.AddSource(OUT(adv, "courtyard_pct"))

doc.NewSolution(False)
gh.Kernel.GH_DocumentIO(doc).SaveQuiet(os.path.join(FOLDER, "sun_advisor.gh"))
