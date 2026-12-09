# Run INSIDE Rhino 8 (IronPython 2.7 via the Rhino MCP, or the ScriptEditor) in an empty document.
#
# Reads media/scene.json (from export_scene.py) and captures the frames make_reel.py edits:
#   frames/grow_000..   top view: the programme's rooms pop in, one by one, in rows
#   frames/morph_000..  the rows slide into the plan; the corridor opens up between them
#   frames/rise_000..   walls rise 0 -> 2.7 m while the camera tilts into a 32 deg axonometric
#   frames/render.png   Rhino Render (Cycles) of the last camera
#
# Set ROOT before running. Python 2 syntax on purpose: the Rhino MCP runs IronPython.
import json
import math
import os

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc
import System
from Rhino.Geometry import Point3d, Vector3d

ROOT = "/Users/snehashenoy/Downloads/100-days-ai-arch/day-15-llm-hops/"
FR = ROOT + "frames/"
W, H = 1080, 1350
N_GROW_EACH, N_MORPH, N_RISE = 5, 45, 90
EL = 48                       # final axo elevation: high enough to see into the rooms

COL = {"LIVING": (236, 172, 152), "BED": (152, 182, 226), "STUDIO": (190, 170, 226),
       "KITCHEN": (242, 206, 122), "BATH": (150, 206, 200), "STORAGE": (205, 200, 192),
       "HALL": (238, 232, 214), "BALCONY": (176, 210, 150), "GARAGE": (190, 190, 190),
       "OTHER": (210, 200, 190)}
WALL_COL = (244, 241, 235)
INK = (38, 38, 38)            # walls read as ink in plan, then lighten as they rise

S = json.load(open(ROOT + "media/scene.json"))
VIEW = sc.doc.Views.Find("Perspective", False)
VP = VIEW.ActiveViewport
MODES = dict((m.EnglishName, m) for m in Rhino.Display.DisplayModeDescription.GetDisplayModes())


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ── layouts: rows are re-centred on the plan so the morph stays in frame ──────────
plan_xs = [r["plan"][0] for r in S["rooms"]] + [r["plan"][0] + r["plan"][2] for r in S["rooms"]]
plan_ys = [r["plan"][1] for r in S["rooms"]] + [r["plan"][1] + r["plan"][3] for r in S["rooms"]]
rows = [r for r in S["rooms"] if r["row"]]
row_xs = [r["row"][0] for r in rows] + [r["row"][0] + r["row"][2] for r in rows]
row_ys = [r["row"][1] for r in rows] + [r["row"][1] + r["row"][3] for r in rows]
DX = (min(plan_xs) + max(plan_xs)) / 2 - (min(row_xs) + max(row_xs)) / 2
DY = (min(plan_ys) + max(plan_ys)) / 2 - (min(row_ys) + max(row_ys)) / 2
CENTRE = Point3d((min(plan_xs) + max(plan_xs)) / 2, (min(plan_ys) + max(plan_ys)) / 2, 1.0)


def row_rect(r):
    if r["row"]:
        x, y, w, d = r["row"]
        return [x + DX, y + DY, w, d]
    x, y, w, d = r["plan"]            # the corridor: born as a zero-width line on its centreline
    return [x, y + d / 2, w, 0.0]


def corners(rect_list, z0=0.0, z1=0.0):
    pts = []
    for x, y, w, d in rect_list:
        for px in (x, x + w):
            for py in (y, y + d):
                pts += [Point3d(px, py, z0), Point3d(px, py, z1)]
    return pts


PTS_ROWS = corners([row_rect(r) for r in S["rooms"]])
PTS_PLAN = corners([r["plan"] for r in S["rooms"]], 0, 2.7)


# ── scene objects, rebuilt every frame ──────────────────────────────────────────
LAYER = "D15"
if not rs.IsLayer(LAYER):
    rs.AddLayer(LAYER)
LIVE = []


def clear():
    for g in (rs.ObjectsByLayer(LAYER) or []):
        sc.doc.Objects.Delete(g, True)
    del LIVE[:]


def material(obj, rgb):
    rs.ObjectColor(obj, rgb)
    m = rs.AddMaterialToObject(obj)
    rs.MaterialColor(m, rgb)
    rs.MaterialShine(m, 0)


def floor(rect, rgb, z=0.02):   # just above the ground plane, which hides z = 0 in Shaded
    x, y, w, d = rect
    if w < 0.02 or d < 0.02:
        return
    s = rs.AddSrfPt([(x, y, z), (x + w, y, z), (x + w, y + d, z), (x, y + d, z)])
    rs.ObjectLayer(s, LAYER)
    material(s, rgb)
    LIVE.append(s)


def label(text, x, y, size, z=0.05):
    t = rs.AddText(text, (x, y, z), size, justification=2 | 131072)
    rs.ObjectLayer(t, LAYER)
    rs.ObjectColor(t, (35, 35, 35))
    LIVE.append(t)


def room_label(r, rect, alpha=1.0):
    x, y, w, d = rect
    if alpha <= 0 or w < 0.5 or d < 0.5:
        return
    name = r["name"].replace("Kitchen/Dining", "Kitchen")
    size = 0.28 if min(w, d) > 1.6 else 0.2
    label(name, x + w / 2, y + d / 2 + size * 0.7, size)
    area = r["real_area"] if rect == r["plan"] else r["area"]
    label("%d m2" % round(area), x + w / 2, y + d / 2 - size * 0.7, size * 0.8)


def walls(h_frac):
    if h_frac <= 0.001:
        return
    k = ease((h_frac - 0.05) / 0.35)
    col = tuple(int(a + (b - a) * k) for a, b in zip(INK, WALL_COL))
    t = 0.15
    for x1, y1, x2, y2, h in S["walls"]:
        hh = max(h * h_frac, 0.02)
        x0, x3 = min(x1, x2) - t / 2, max(x1, x2) + t / 2
        y0, y3 = min(y1, y2) - t / 2, max(y1, y2) + t / 2
        b = rs.AddBox([(x0, y0, 0), (x3, y0, 0), (x3, y3, 0), (x0, y3, 0),
                       (x0, y0, hh), (x3, y0, hh), (x3, y3, hh), (x0, y3, hh)])
        rs.ObjectLayer(b, LAYER)
        material(b, col)
        LIVE.append(b)


# ── camera + capture (same parallel axo framing as Day 14) ────────────────────────
def frustum(pts, right, up, margin):
    xs = [(c - CENTRE) * right for c in pts]
    ys = [(c - CENTRE) * up for c in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    hw, hh = (max(xs) - min(xs)) / 2 * margin, (max(ys) - min(ys)) / 2 * margin
    a = float(W) / H
    if hw / hh > a:
        hh = hw / a
    else:
        hw = hh * a
    return cx, cy, hw, hh


def set_cam(az, el, mix, margin=1.22):
    """mix 0 = frame the rows, 1 = frame the finished plan."""
    az, el = math.radians(az), math.radians(min(el, 89.9))
    d = Vector3d(math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    VP.ChangeToParallelProjection(False)
    VP.SetCameraLocations(CENTRE, CENTRE + d * 200)
    up = Vector3d(0, 0, 1) - d * d.Z
    up.Unitize()
    VP.CameraUp = up
    right = Vector3d.CrossProduct(up, d)
    a = frustum(PTS_ROWS, right, up, margin)
    b = frustum(PTS_PLAN, right, up, margin)
    cx, cy, hw, hh = [p + (q - p) * mix for p, q in zip(a, b)]
    vi = Rhino.DocObjects.ViewportInfo(VP)
    vi.SetFrustum(cx - hw, cx + hw, cy - hh, cy + hh, 1, 1000)
    VP.SetViewProjection(vi, False)


def shot(path, mode="Shaded"):
    VP.DisplayMode = MODES[mode]
    cap = Rhino.Display.ViewCapture()
    cap.Width, cap.Height = W, H
    cap.ScaleScreenItems = False
    cap.DrawAxes = cap.DrawGrid = cap.DrawGridAxes = False
    cap.TransparentBackground = True
    bmp = cap.CaptureToBitmap(VIEW)
    bmp.Save(path)
    bmp.Dispose()


def setup():
    rs.UnitSystem(4, False)                      # metres
    try:                                         # hide any open Grasshopper preview
        import Grasshopper
        d = Grasshopper.Instances.ActiveCanvas.Document
        if d:
            d.PreviewMode = Grasshopper.Kernel.GH_PreviewMode.Disabled
    except Exception:
        pass
    s = sc.doc.RenderSettings
    s.Sun.Enabled = True
    s.Sun.ManualControlOn = True
    s.Sun.Azimuth, s.Sun.Altitude, s.Sun.Intensity = 135, 38, 0.6
    s.Skylight.Enabled = True
    s.GroundPlane.Enabled = True
    s.GroundPlane.ShadowOnly = True
    s.GroundPlane.Altitude = 0
    s.UseViewportSize = False
    s.ImageSize = System.Drawing.Size(W, H)
    s.BackgroundStyle = Rhino.Display.BackgroundStyle.SolidColor
    s.BackgroundColorTop = System.Drawing.Color.FromArgb(246, 243, 237)
    sc.doc.RenderSettings = s
    sc.doc.Views.ActiveView = VIEW
    if not os.path.isdir(FR):
        os.makedirs(FR)


# ── the sequence ──────────────────────────────────────────────────────────────────
def grow_frames():
    order = sorted([r for r in S["rooms"] if r["row"]], key=lambda r: (-round(r["row"][1], 1), r["row"][0]))
    n = len(order) * N_GROW_EACH + 6
    set_cam(-90, 90, 0.0)
    for i in range(n):
        clear()
        for k, r in enumerate(order):
            t = ease((i - k * N_GROW_EACH) / float(N_GROW_EACH + 2))
            if t <= 0:
                continue
            x, y, w, d = row_rect(r)
            s = 0.15 + 0.85 * t
            rect = [x + w * (1 - s) / 2, y + d * (1 - s) / 2, w * s, d * s]
            floor(rect, COL[r["kind"]])
            if t > 0.6:
                room_label(r, row_rect(r))
        shot(FR + "grow_%03d.png" % i)
    return n


def lerp_rect(a, b, t):
    return [p + (q - p) * t for p, q in zip(a, b)]


def morph_frames():
    rooms = S["rooms"]
    for i in range(N_MORPH):
        clear()
        u = i / float(N_MORPH - 1)
        set_cam(-90, 90, ease(u))
        for k, r in enumerate(rooms):
            delay = 0.25 * k / max(1, len(rooms) - 1)          # staggered: rooms leave one after another
            t = ease((u - delay) / 0.75)
            rect = lerp_rect(row_rect(r), r["plan"], t)
            floor(rect, COL[r["kind"]])
            if t < 0.15 or t > 0.85:
                room_label(r, r["plan"] if t > 0.85 else row_rect(r))
        if u > 0.97:                                          # only once every room has landed
            walls(0.02)                                           # walls appear as ink on the finished plan
        shot(FR + "morph_%03d.png" % i)


def rise_frames():
    rooms = S["rooms"]
    for i in range(N_RISE):
        clear()
        u = i / float(N_RISE - 1)
        t = ease(u)
        set_cam(-90 + (-125 + 90) * t, 90 + (EL - 90) * t, 1.0)
        for r in rooms:
            floor(r["plan"], COL[r["kind"]])
            room_label(r, r["plan"])
        walls(0.02 + 0.98 * ease(min(1.0, u * 1.15)))
        shot(FR + "rise_%03d.png" % i)


def render():
    VP.DisplayMode = MODES["Shaded"]
    rs.Command("_-Render", False)
    rs.Command('_-SaveRenderWindowAs "%s"' % (FR + "render.png"), False)
    rs.Command("_-CloseRenderWindow", False)


def main(stage="all"):
    setup()
    if stage in ("all", "grow"):
        grow_frames()
    if stage in ("all", "morph"):
        morph_frames()
    if stage in ("all", "rise"):
        rise_frames()
    if stage in ("all", "render"):
        render()
