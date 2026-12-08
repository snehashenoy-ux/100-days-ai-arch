"""Run INSIDE Rhino 8 (ScriptEditor, or the Rhino MCP) with out/gaylord.3dm open.

Captures the frames make_reel.py turns into the reel:
  frames/pen_000..029.png   top view, Technical mode, walls dark and flat
  frames/sh_000..104.png    Shaded, walls rising 0 → 9 ft while the camera tilts to a 32° axonometric
  frames/render.png         Rhino Render (Cycles) of the last camera

Set FRAMES below before running. Leaves the walls at 9 ft.
"""
FRAMES = "frames/"
import math
import Rhino, scriptcontext as sc, rhinoscriptsyntax as rs
from Rhino.Geometry import Point3d, Vector3d, BoundingBox, Transform, Plane

W, H = 1080, 1350
T = Point3d(75.0, 67.5, 3.0)
VIEW = sc.doc.Views.Find("Perspective", False)
VP = VIEW.ActiveViewport
MODES = {m.EnglishName: m for m in Rhino.Display.DisplayModeDescription.GetDisplayModes()}
TALL = [sc.doc.Objects.FindId(i) for i in rs.ObjectsByLayer("3D-WALL") + rs.ObjectsByLayer("3D-COLS")]


def _pts():
    p = []
    for o in TALL:
        b = o.Geometry.GetBoundingBox(True)
        for x in (b.Min.X, b.Max.X):
            for y in (b.Min.Y, b.Max.Y):
                p += [Point3d(x, y, 0), Point3d(x, y, 9)]
    return p


PTS = _pts()


def height():
    return max(o.Geometry.GetBoundingBox(True).Max.Z for o in TALL)


def set_height(h):
    cur = height()
    s = h / cur
    if abs(s - 1) < 1e-9:
        return
    x = Transform.Scale(Plane.WorldXY, 1, 1, s)
    for o in TALL:
        sc.doc.Objects.Transform(o.Id, x, True)
    TALL[:] = [sc.doc.Objects.FindId(o.Id) for o in TALL]


def set_cam(az, el, margin=1.12, pts=None):
    """Parallel (axonometric) camera looking at T from azimuth/elevation, framed to box at W:H."""
    pts = pts or PTS
    az, el = math.radians(az), math.radians(min(el, 89.9))
    d = Vector3d(math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el))
    VP.ChangeToParallelProjection(False)
    VP.SetCameraLocations(T, T + d * 1000)
    up = Vector3d(0, 0, 1) - d * d.Z
    up.Unitize()
    VP.CameraUp = up
    right = Vector3d.CrossProduct(up, d)
    xs = [(c - T) * right for c in pts]
    ys = [(c - T) * up for c in pts]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    hw, hh = (max(xs) - min(xs)) / 2 * margin, (max(ys) - min(ys)) / 2 * margin
    a = float(W) / H
    if hw / hh > a:
        hh = hw / a
    else:
        hw = hh * a
    vi = Rhino.DocObjects.ViewportInfo(VP)
    vi.SetFrustum(cx - hw, cx + hw, cy - hh, cy + hh, 1, 3000)
    VP.SetViewProjection(vi, False)


def shot(mode, path):
    VP.DisplayMode = MODES[mode]
    cap = Rhino.Display.ViewCapture()
    cap.Width, cap.Height = W, H
    cap.ScaleScreenItems = False
    cap.DrawAxes = cap.DrawGrid = cap.DrawGridAxes = False
    cap.TransparentBackground = True
    bmp = cap.CaptureToBitmap(VIEW)
    bmp.Save(path)
    bmp.Dispose()


def ease(t):
    return t * t * (3 - 2 * t)


N_MOVE = 105


def move_frame(i):
    t = ease(i / float(N_MOVE - 1))
    set_height(0.05 + (9 - 0.05) * ease(min(1.0, i / float(N_MOVE - 1) * 1.15)))
    set_cam(-90 + (-125 + 90) * t, 90 + (32 - 90) * t)


def wallcol(c):
    import System
    for o in TALL:
        at = o.Attributes
        at.ObjectColor = System.Drawing.Color.FromArgb(*c)
        at.ColorSource = Rhino.DocObjects.ObjectColorSource.ColorFromObject
        sc.doc.Objects.ModifyAttributes(o.Id, at, True)


def setup():
    """Materials from the object colours, a low east sun, shadow-only ground, 1080 × 1350 render."""
    import System
    for o in rs.ObjectsByLayer("3D-ROOMS") + [x.Id for x in TALL]:
        c = rs.ObjectColor(o) if rs.ObjectLayer(o) == "3D-ROOMS" else System.Drawing.Color.FromArgb(242, 238, 230)
        m = rs.AddMaterialToObject(o)
        rs.MaterialColor(m, (c.R, c.G, c.B))
        rs.MaterialShine(m, 0)
    s = sc.doc.RenderSettings
    s.Sun.Enabled = True; s.Sun.ManualControlOn = True
    s.Sun.Azimuth, s.Sun.Altitude, s.Sun.Intensity = 120, 35, 0.55
    s.Skylight.Enabled = True
    s.GroundPlane.Enabled = True; s.GroundPlane.ShadowOnly = True; s.GroundPlane.Altitude = 0
    s.UseViewportSize = False
    s.ImageSize = System.Drawing.Size(W, H)
    s.BackgroundStyle = Rhino.Display.BackgroundStyle.SolidColor
    s.BackgroundColorTop = System.Drawing.Color.FromArgb(246, 243, 237)
    sc.doc.RenderSettings = s


def main():
    import os
    setup()
    os.makedirs(FRAMES, exist_ok=True)
    for i in range(N_MOVE):
        move_frame(i)
        if i < 30:
            wallcol((25, 25, 25))
            shot("Technical", FRAMES + "pen_%03d.png" % i)
            wallcol((238, 234, 226))
        shot("Shaded", FRAMES + "sh_%03d.png" % i)
    VP.DisplayMode = MODES["Shaded"]
    rs.Command("_-Render", False)
    rs.Command('_-SaveRenderWindowAs "%s"' % os.path.join(os.path.abspath(FRAMES), "render.png"), False)
    rs.Command("_-CloseRenderWindow", False)
    set_height(9)


main()
