# -*- coding: utf-8 -*-
"""Day 20 · builds facade_optimiser.gh on the open Grasshopper canvas (run inside Rhino 8 with
Grasshopper open: execfile / exec this file). Places and wires:

  12 aperture sliders ─┬─► Facade ──glazing, sun_ctx──► Summer solar gain ──heat_kwh───┐
                       │          ──floor, view_ctx──► LB View Percent (SkyView) ──────┤
  (ladybug Sunpath + ASHRAE clear sky, Jun–Sep, ray-cast)                              │
                       └──────────────────────────────────────────────► Score + log ◄──┘
                                                                         │ fitness
                       Galapagos (genome = 12 sliders) ◄─────────────────┘
"""
import os
import System
import Grasshopper as gh
from System.Drawing import PointF

FOLDER = os.path.expanduser("~/Downloads/100-days-ai-arch/day-20-facade-optimiser")
U = os.path.expanduser("~/Library/Application Support/McNeel/Rhinoceros/8.0/Plug-ins/"
                       "Grasshopper (b45a29b1-4343-4035-989e-044e8580d9cf)/UserObjects/ladybug_grasshopper/user_objects/")
GHPY = System.Guid("410755b1-224a-4c1e-a407-bf32fb45ea7e")
ITEM, LIST = gh.Kernel.GH_ParamAccess.item, gh.Kernel.GH_ParamAccess.list
GENES = 12
REPORT = []

canvas = gh.Instances.ActiveCanvas
old_docs = [d for d in gh.Instances.DocumentServer
            if not d.FilePath or d.FilePath.endswith("facade_optimiser.gh")]
doc = gh.Kernel.GH_Document()
gh.Instances.DocumentServer.AddDocument(doc)
canvas.Document = doc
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


def slider(nick, val, lo, hi, x, y, dec=2):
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


def IN(c, n):
    return [p for p in c.Params.Input if p.NickName == n or p.Name == n][0]


def OUT(c, n):
    return [p for p in c.Params.Output if p.NickName == n or p.Name == n][0]


def wire(src, comp, name):
    IN(comp, name).AddSource(src)


# ---------------------------------------------------------------- genes
genes = [slider("a%02d" % i, 0.45, 0.05, 0.85, 40, 40 + i * 26) for i in range(GENES)]
over = slider("overhang", 0.8, 0.0, 1.5, 40, 40 + GENES * 26 + 20)

# ---------------------------------------------------------------- facade
fac = pycomp("Facade", os.path.join(FOLDER, "gh", "facade_component.py"),
             [("apertures", LIST), ("overhang", ITEM)],
             ["glazing", "floor", "view_ctx", "sun_ctx", "wwr"], 330, 120)
for g in genes:
    wire(g, fac, "apertures")
wire(over, fac, "overhang")
for o in ("view_ctx", "sun_ctx"):
    OUT(fac, o).Hidden = True

# ---------------------------------------------------------------- heat: summer radiation on glass
# LB Cumulative Sky Matrix needs Radiance, which isn't installed: this component uses ladybug-core's
# Sunpath + ASHRAE clear sky and ray-casts like LB Incident Radiation (see solar_gain_component.py).
rad = pycomp("Summer solar gain", os.path.join(FOLDER, "gh", "solar_gain_component.py"),
             [("glazing", LIST), ("sun_ctx", LIST), ("grid", ITEM)],
             ["heat_kwh", "kwh_m2", "mesh", "legend"], 900, 380)
wire(OUT(fac, "glazing"), rad, "glazing")
wire(OUT(fac, "sun_ctx"), rad, "sun_ctx")
wire(panel("0.25", 700, 420), rad, "grid")
OUT(fac, "glazing").Hidden = True

# ---------------------------------------------------------------- daylight: sky view over the floor
vp = lb("LB View Percent", 900, 40)
wire(panel("4", 700, 20), vp, "_view_type")     # 4 = SkyView (cosine-weighted, like daylight)
wire(OUT(fac, "floor"), vp, "_geometry")
wire(OUT(fac, "view_ctx"), vp, "context_")
wire(panel("0.5", 700, 50), vp, "_grid_size")
wire(panel("0.8", 700, 80), vp, "_offset_dist_")   # work plane at 0.8 m
wire(toggle("run", True, 700, 110), vp, "_run")

# ---------------------------------------------------------------- score + log
score = pycomp("Score + log", os.path.join(FOLDER, "gh", "score_component.py"),
               [("apertures", LIST), ("sky_view", LIST), ("heat_kwh", ITEM),
                ("d_ref", ITEM), ("h_ref", ITEM), ("w", ITEM), ("log", ITEM), ("csv", ITEM)],
               ["daylight", "heat", "fitness", "row"], 1250, 200)
for g in genes:
    wire(g, score, "apertures")
wire(OUT(vp, "results"), score, "sky_view")
wire(OUT(rad, "heat_kwh"), score, "heat_kwh")
d_ref = panel("3.949", 1080, 250)    # all-open (0.85) daylight, from the sanity check
h_ref = panel("10462", 1080, 280)    # all-open (0.85) heat, kWh
wire(d_ref, score, "d_ref")
wire(h_ref, score, "h_ref")
wire(slider("w", 0.5, 0.0, 1.0, 1000, 310), score, "w")
wire(toggle("log", True, 1080, 340), score, "log")
wire(panel(os.path.join(FOLDER, "out", "evaluations.csv"), 1000, 370), score, "csv")
for i, n in enumerate(("daylight", "heat", "fitness")):
    p = panel("", 1450, 160 + i * 40, 160, 30)
    p.AddSource(OUT(score, n))
pw = panel("", 1450, 300, 160, 30)
pw.AddSource(OUT(fac, "wwr"))

# ---------------------------------------------------------------- Galapagos
# Galapagos is a GalapagosObject, not a component: its genome is a list of slider ids (Inputs)
# and its fitness is one output-parameter id (Output).
gal = None
for proxy in gh.Instances.ComponentServer.ObjectProxies:
    if proxy.Desc.Name == "Galapagos":
        gal = proxy.CreateInstance()
        break
add(gal, 1250, 520)
for g in genes:
    gal.Inputs.Add(g.InstanceGuid)
gal.Output = OUT(score, "fitness").InstanceGuid
gal.Settings.GA_InitialSize = 30          # population
gal.Settings.GA_FruitlessLimit = 10       # max stagnant generations
gal.Settings.UseRuntimeLimit = True
gal.Settings.RuntimeLimit = System.TimeSpan.FromMinutes(20)
REPORT.append("Galapagos wired: %d genes, maximise fitness" % gal.Inputs.Count)

doc.NewSolution(False)
gh.Kernel.GH_DocumentIO(doc).SaveQuiet(os.path.join(FOLDER, "facade_optimiser.gh"))
REPORT.append("saved facade_optimiser.gh")
for c in (fac, rad, vp, score):
    for m in c.RuntimeMessages(gh.Kernel.GH_RuntimeMessageLevel.Error):
        REPORT.append("ERROR %s: %s" % (c.NickName, m))
    for m in c.RuntimeMessages(gh.Kernel.GH_RuntimeMessageLevel.Warning):
        REPORT.append("warn %s: %s" % (c.NickName, m))
print("\n".join(REPORT))
