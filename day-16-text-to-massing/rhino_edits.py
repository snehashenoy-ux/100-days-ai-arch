# Run INSIDE Rhino 8 (IronPython 2.7 via the Rhino MCP, or the ScriptEditor) in an empty document.
#
# media/edits.json (from export_edits.py) → frames_edits/seg{j}_{f}.png, Rendered display mode.
# Segment 0 grows the first massing from nothing; segment j morphs state j-1 into state j:
#   floor plates interpolate rectangle by rectangle (a bar splits into the four bands of a ring),
#   floors appear or collapse one by one, a change of facing rotates the building, colours blend.
# Rendered frames take ~2 s, which is longer than one MCP call allows for a whole segment, so
# start() queues every frame and Rhino's Idle event renders one per tick. frames_edits/done.txt
# appears at the end. Python 2 syntax on purpose.
import json
import math
import os

import Rhino
import rhinoscriptsyntax as rs
import scriptcontext as sc
import System
from Rhino.Geometry import Point3d, Vector3d

ROOT = "/Users/snehashenoy/Downloads/100-days-ai-arch/day-16-text-to-massing/"
FR = ROOT + "frames_edits/"
W, H = 1080, 1350
AZ, EL = -128, 30
FLOOR_H = 3.2
LAYER = "D16E"
SEG_FRAMES = [26, 24, 24, 30, 24, 30, 20]       # grow, south→west, 3→9, bar→courtyard, +stepped, →v1 tower, v1→v3
COLOURS = {"bar": (242, 206, 122), "courtyard": (236, 172, 152), "tower": (152, 182, 226)}
WRONG = (196, 190, 184)                          # the v1 answer is drawn grey

STEPS = json.load(open(ROOT + "media/edits.json"))["steps"]
VIEW = sc.doc.Views.Find("Perspective", False)
VP = VIEW.ActiveViewport
MODES = dict((m.EnglishName, m) for m in Rhino.Display.DisplayModeDescription.GetDisplayModes())


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def colour(st):
    return WRONG if st["version"] == "v1" else COLOURS[st["params"]["shape"]]


EMPTY = {"floors": [], "angle": None}


def morph(a, b, t):
    """→ (boxes [(x0,y0,z0,x1,y1,z1)] in the local frame, angle in degrees)."""
    fa, fb = a["floors"], b["floors"]
    n = max(len(fa), len(fb))
    boxes, z = [], 0.0
    for k in range(n):
        ra = fa[k] if k < len(fa) else (fa[-1] if fa else None)
        rb = fb[k] if k < len(fb) else (fb[-1] if fb else None)
        ra, rb = ra or rb, rb or ra
        m = max(len(ra), len(rb))
        ra = list(ra) + [ra[-1]] * (m - len(ra))
        rb = list(rb) + [rb[-1]] * (m - len(rb))
        pa, pb = (1.0 if k < len(fa) else 0.0), (1.0 if k < len(fb) else 0.0)
        # floors appear / vanish in order from the bottom, not all at once
        if pa != pb:
            lo, hi = (len(fb), len(fa)) if pa > pb else (len(fa), len(fb))
            s = (k - lo) / float(max(hi - lo, 1))
            local = ease((t - s * 0.6) / 0.4) if pb > pa else 1 - ease(((1 - t) - (1 - s) * 0.6) / 0.4)
            h = FLOOR_H * local
        else:
            h = FLOOR_H * pa
        if h > 0.05:
            for r0, r1 in zip(ra, rb):
                x0, y0, x1, y1 = [p + (q - p) * t for p, q in zip(r0, r1)]
                boxes.append((x0, y0, z, x1, y1, z + h - min(0.12, h * 0.04)))
        z += h
    aa = a["angle"] if a["angle"] is not None else b["angle"]
    d = ((b["angle"] - aa + 180) % 360) - 180
    return boxes, aa + d * t


def rot_pt(x, y, ang):
    c, s = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    return x * c - y * s, x * s + y * c


# ── scene ─────────────────────────────────────────────────────────────────────
if not rs.IsLayer(LAYER):
    rs.AddLayer(LAYER)


def clear():
    for g in (rs.ObjectsByLayer(LAYER) or []):
        sc.doc.Objects.Delete(g, True)


def draw(boxes, ang, rgb):
    clear()
    for x0, y0, z0, x1, y1, z1 in boxes:
        c = [rot_pt(x, y, ang) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        b = rs.AddBox([(c[i][0], c[i][1], z0) for i in range(4)] + [(c[i][0], c[i][1], z1) for i in range(4)])
        rs.ObjectLayer(b, LAYER)
        rs.ObjectColor(b, rgb)
        m = rs.AddMaterialToObject(b)
        rs.MaterialColor(m, rgb)
        rs.MaterialShine(m, 0)


# ── camera: parallel axo, framing interpolated between the two states ──────────
def state_pts(st):
    boxes, ang = morph(st, st, 1.0)
    pts = []
    for x0, y0, z0, x1, y1, z1 in boxes:
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            px, py = rot_pt(x, y, ang)
            pts += [Point3d(px, py, z0), Point3d(px, py, z1)]
    return pts


def axes():
    az, el = math.radians(AZ), math.radians(EL)
    d = Vector3d(math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    up = Vector3d(0, 0, 1) - d * d.Z
    up.Unitize()
    return d, up, Vector3d.CrossProduct(up, d)


def frustum(pts, margin=1.3):
    d, up, right = axes()
    xs = [(p - Point3d.Origin) * right for p in pts]
    ys = [(p - Point3d.Origin) * up for p in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    hw, hh = (max(xs) - min(xs)) / 2 * margin, (max(ys) - min(ys)) / 2 * margin
    hw, hh = max(hw, 22.0), max(hh, 22.0)
    a = float(W) / H
    if hw / hh > a:
        hh = hw / a
    else:
        hw = hh * a
    return cx, cy + hh * 0.12, hw, hh            # building sits a little low: the sentence goes on top


def set_cam(fa, fb, t):
    d, up, right = axes()
    VP.ChangeToParallelProjection(False)
    VP.SetCameraLocations(Point3d.Origin, Point3d.Origin + d * 800)
    VP.CameraUp = up
    cx, cy, hw, hh = [p + (q - p) * t for p, q in zip(fa, fb)]
    vi = Rhino.DocObjects.ViewportInfo(VP)
    vi.SetFrustum(cx - hw, cx + hw, cy - hh, cy + hh, 1, 4000)
    VP.SetViewProjection(vi, False)


def shot(path):
    VP.DisplayMode = MODES["Rendered"]
    VIEW.Redraw()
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
    try:                                         # the Grasshopper preview would show up in the captures
        import Grasshopper
        d = Grasshopper.Instances.ActiveCanvas.Document
        if d:
            d.PreviewMode = Grasshopper.Kernel.GH_PreviewMode.Disabled
    except Exception:
        pass
    s = sc.doc.RenderSettings
    s.Sun.Enabled = True
    s.Sun.ManualControlOn = True
    s.Sun.Azimuth, s.Sun.Altitude, s.Sun.Intensity = 150, 55, 0.6
    s.Skylight.Enabled = True
    s.GroundPlane.Enabled = True
    s.GroundPlane.ShadowOnly = True
    s.GroundPlane.Altitude = 0
    sc.doc.RenderSettings = s
    sc.doc.Views.ActiveView = VIEW
    for lay in ("D16",):
        for g in (rs.ObjectsByLayer(lay) or []):
            sc.doc.Objects.Delete(g, True)
    if not os.path.isdir(FR):
        os.makedirs(FR)


def jobs():
    states = [EMPTY] + STEPS
    out = []
    for j in range(len(states) - 1):
        a, b = states[j], states[j + 1]
        fa = frustum(state_pts(b) if a is EMPTY else state_pts(a))
        fb = frustum(state_pts(b))
        ca = colour(b) if a is EMPTY else colour(a)
        cb = colour(b)
        n = SEG_FRAMES[j]
        for f in range(n):
            t = ease(f / float(n - 1))
            rgb = tuple(int(p + (q - p) * t) for p, q in zip(ca, cb))
            out.append((FR + "seg%d_%03d.png" % (j, f), a, b, t, fa, fb, rgb))
    return out


QUEUE = []


def on_idle(sender, e):
    if not QUEUE:
        Rhino.RhinoApp.Idle -= on_idle
        open(FR + "done.txt", "w").write("ok")
        return
    path, a, b, t, fa, fb, rgb = QUEUE.pop(0)
    boxes, ang = morph(a, b, t)
    draw(boxes, ang, rgb)
    set_cam(fa, fb, t)
    shot(path)
    open(FR + "progress.txt", "w").write(str(len(QUEUE)))


def start(only=None):
    """Queue all frames (or only the given segment indices) and render them on Idle."""
    setup()
    if os.path.exists(FR + "done.txt"):
        os.remove(FR + "done.txt")
    del QUEUE[:]
    QUEUE.extend(j for j in jobs() if only is None or int(j[0].split("seg")[1].split("_")[0]) in only)
    Rhino.RhinoApp.Idle += on_idle
    return len(QUEUE)
