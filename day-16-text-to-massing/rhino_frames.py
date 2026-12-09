# Run INSIDE Rhino 8 (IronPython 2.7 via the Rhino MCP, or the ScriptEditor) in an empty document.
#
# Reads media/scene.json (from export_scene.py) and captures:
#   frames/s{i}_pan_000..   camera glides to massing i (none for the first)
#   frames/s{i}_grow_000..  massing i rises floor by floor
#   frames/back_000..       camera pulls back to all three (Pen)
#   frames/backr_000..      the same frames in Rendered mode, for the cross-fade in make_reel.py
# Grow and pan frames use the Pen display mode (line drawing, ~0.4 s a frame); Rendered takes ~1.8 s.
# Python 2 syntax on purpose: the Rhino MCP runs IronPython.
import json
import math
import os

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc
import System
from Rhino.Geometry import Point3d, Vector3d

ROOT = "/Users/snehashenoy/Downloads/100-days-ai-arch/day-16-text-to-massing/"
FR = ROOT + "frames/"
W, H = 1080, 1350
N_GROW, N_PAN, N_BACK = 50, 24, 40
AZ, EL = -128, 30
FLOOR_H = 3.2
COLS = [(236, 172, 152), (152, 182, 226), (242, 206, 122)]
PLOT = (226, 222, 213)
LAYER = "D16"

S = json.load(open(ROOT + "media/scene.json"))
ITEMS = S["items"]
VIEW = sc.doc.Views.Find("Perspective", False)
VP = VIEW.ActiveViewport
MODES = dict((m.EnglishName, m) for m in Rhino.Display.DisplayModeDescription.GetDisplayModes())


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def plot_rect(it, pad=6.0):
    xs = [v for plate in it["floors"] for r in plate for v in (r[0], r[2])]
    ys = [v for plate in it["floors"] for r in plate for v in (r[1], r[3])]
    return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def item_pts(it):
    x0, y0, x1, y1 = plot_rect(it, 2.0)
    h = len(it["floors"]) * FLOOR_H
    return [Point3d(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (0, h)]


ALL_PTS = [p for it in ITEMS for p in item_pts(it)]
CENTRE = Point3d(sum(p.X for p in ALL_PTS) / len(ALL_PTS), sum(p.Y for p in ALL_PTS) / len(ALL_PTS), 0)


# ── scene objects ──────────────────────────────────────────────────────────────
if not rs.IsLayer(LAYER):
    rs.AddLayer(LAYER)


def clear():
    for g in (rs.ObjectsByLayer(LAYER) or []):
        sc.doc.Objects.Delete(g, True)


def material(obj, rgb):
    rs.ObjectColor(obj, rgb)
    m = rs.AddMaterialToObject(obj)
    rs.MaterialColor(m, rgb)
    rs.MaterialShine(m, 0)


def box(x0, y0, z0, x1, y1, z1, rgb):
    b = rs.AddBox([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                   (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])
    rs.ObjectLayer(b, LAYER)
    material(b, rgb)


def plot(i, it):
    x0, y0, x1, y1 = plot_rect(it)
    box(x0, y0, 0.0, x1, y1, 0.04, PLOT)          # a thin slab: a single surface shades dark from this side
    t = rs.AddText(str(i + 1), (x0 + 3.5, y0 + 3.5, 0.06), 5.0, justification=2 | 131072)
    rs.RotateObject(t, (x0 + 3.5, y0 + 3.5, 0.06), AZ + 90)   # read along the screen's x
    rs.ObjectLayer(t, LAYER)
    rs.ObjectColor(t, (40, 40, 40))


def massing(i, it, progress):
    """progress in floors (float): whole floors drawn, the top one partly grown."""
    rgb = COLS[i % len(COLS)]
    full = int(progress)
    for k, plate in enumerate(it["floors"]):
        if k > full:
            break
        frac = 1.0 if k < full else progress - full
        if frac <= 0.02:
            continue
        z0 = k * FLOOR_H
        z1 = z0 + FLOOR_H * frac - (0.12 if frac == 1.0 else 0)   # thin reveal between floors
        for r in plate:
            box(r[0], r[1], z0, r[2], r[3], z1, rgb)


def scene(progress_by_item):
    clear()
    for i, it in enumerate(ITEMS):
        plot(i, it)
        p = progress_by_item[i]
        if p > 0:
            massing(i, it, p)


# ── camera + capture (parallel axo, frustum interpolated between framings) ─────────
def frustum(pts, right, up, margin=1.18):
    xs = [(c - CENTRE) * right for c in pts]
    ys = [(c - CENTRE) * up for c in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    hw, hh = (max(xs) - min(xs)) / 2 * margin, (max(ys) - min(ys)) / 2 * margin
    a = float(W) / H
    if hw / hh > a:
        hh = hw / a
    else:
        hw = hh * a
    cy -= hh * 0.06                      # leave a little more room at the top for the caption
    return cx, cy, hw, hh


def set_cam(pts_a, pts_b, mix):
    az, el = math.radians(AZ), math.radians(EL)
    d = Vector3d(math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    VP.ChangeToParallelProjection(False)
    VP.SetCameraLocations(CENTRE, CENTRE + d * 500)
    up = Vector3d(0, 0, 1) - d * d.Z
    up.Unitize()
    VP.CameraUp = up
    right = Vector3d.CrossProduct(up, d)
    a, b = frustum(pts_a, right, up), frustum(pts_b, right, up)
    cx, cy, hw, hh = [p + (q - p) * mix for p, q in zip(a, b)]
    vi = Rhino.DocObjects.ViewportInfo(VP)
    vi.SetFrustum(cx - hw, cx + hw, cy - hh, cy + hh, 1, 3000)
    VP.SetViewProjection(vi, False)


def shot(path, mode="Pen"):
    VP.DisplayMode = MODES[mode]
    VIEW.Redraw()                        # builds the render meshes; without it new boxes capture as wireframe
    Rhino.RhinoApp.Wait()
    cap = Rhino.Display.ViewCapture()
    cap.Width, cap.Height = W, H
    cap.ScaleScreenItems = False
    cap.DrawAxes = cap.DrawGrid = cap.DrawGridAxes = False
    cap.TransparentBackground = True
    bmp = cap.CaptureToBitmap(VIEW)
    bmp.Save(path)
    bmp.Dispose()


def setup():
    rs.UnitSystem(4, False)
    try:
        import Grasshopper
        d = Grasshopper.Instances.ActiveCanvas.Document
        if d:
            d.PreviewMode = Grasshopper.Kernel.GH_PreviewMode.Disabled
    except Exception:
        pass
    s = sc.doc.RenderSettings
    s.Sun.Enabled = True
    s.Sun.ManualControlOn = True
    s.Sun.Azimuth, s.Sun.Altitude, s.Sun.Intensity = 150, 52, 0.6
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


def run_item(i):
    """Pan from massing i-1 (all earlier ones built), then grow massing i. One Rhino MCP call each."""
    done = [float(len(ITEMS[k]["floors"])) if k < i else 0.0 for k in range(len(ITEMS))]
    n = len(ITEMS[i]["floors"])
    if i > 0:
        for f in range(N_PAN):
            set_cam(item_pts(ITEMS[i - 1]), item_pts(ITEMS[i]), ease(f / float(N_PAN - 1)))
            scene(done)
            shot(FR + "s%d_pan_%03d.png" % (i, f))
    set_cam(item_pts(ITEMS[i]), item_pts(ITEMS[i]), 0)
    for f in range(N_GROW):
        done[i] = n * ease(f / float(N_GROW - 1))
        scene(done)
        shot(FR + "s%d_grow_%03d.png" % (i, f))


def run_back(start=0, stop=N_BACK):
    """Rendered frames are slow; run it in chunks (e.g. 0-20, 20-40) to stay under the MCP timeout."""
    scene([float(len(it["floors"])) for it in ITEMS])
    for f in range(start, stop):
        set_cam(item_pts(ITEMS[-1]), ALL_PTS, ease(f / float(N_BACK - 1)))
        shot(FR + "back_%03d.png" % f)
        shot(FR + "backr_%03d.png" % f, "Rendered")


def main():
    setup()
    for i in range(len(ITEMS)):
        run_item(i)
    run_back()
