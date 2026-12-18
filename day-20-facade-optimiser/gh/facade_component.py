# -*- coding: utf-8 -*-
"""Day 20 · Facade (GhPython, IronPython 2.7).

A 12 x 3.5 m south facade of a first-floor room in an Eixample street, split into
6 x 2 panels. Each panel's opening is a centred rectangle whose glazed area is
`aperture` x panel area (0.05 to 0.85), so the 12 apertures are the genes.

Inputs
    apertures  list of 12 floats, panel order: bottom row left→right, then top row
    overhang   balcony depth over the facade in m (default 0.8)
Outputs
    glazing    12 window surfaces, normals facing out (south, -Y)  → heat score
    floor      room floor, normal up                              → daylight score
    view_ctx   everything that blocks the view from inside: wall with holes,
               ceiling, side and back walls, balcony, building opposite
    sun_ctx    what shades the glass from outside: balcony, building opposite
    wwr        window-to-wall ratio
North is +Y. The facade is the plane y = 0 and the room runs to y = +6.
"""
import math
import Rhino.Geometry as rg
import scriptcontext as sc

W, H, D = 12.0, 3.5, 6.0          # facade width, storey height, room depth (m)
Z0 = 3.5                          # first floor: the room's floor level
COLS, ROWS = 6, 2
PW, PH = W / COLS, H / ROWS       # panel 2.0 x 1.75 m
STREET, OPP_H, OPP_D = 20.0, 21.0, 15.0   # Eixample: 20 m street, 21 m cornice
A_MIN, A_MAX = 0.05, 0.85
TOL = sc.doc.ModelAbsoluteTolerance if sc.doc else 0.001


def P(x, y, z):
    return rg.Point3d(x, y, z)


def quad(a, b, c, d):
    """Planar surface through 4 corners; normal = (b-a) x (d-a)."""
    return rg.Brep.CreateFromCornerPoints(a, b, c, d, TOL)


def rect_xz(x0, x1, z0, z1):
    return rg.Polyline([P(x0, 0, z0), P(x1, 0, z0), P(x1, 0, z1), P(x0, 0, z1), P(x0, 0, z0)]).ToNurbsCurve()


vals = [float(a) for a in (apertures or [])]
if len(vals) != COLS * ROWS:
    vals = (vals + [0.45] * (COLS * ROWS))[:COLS * ROWS]
vals = [min(A_MAX, max(A_MIN, a)) for a in vals]
depth = 0.8 if overhang is None else float(overhang)

glazing, holes = [], []
for i, a in enumerate(vals):
    c, r = i % COLS, i // COLS
    s = math.sqrt(a)
    cx, cz = c * PW + PW / 2.0, Z0 + r * PH + PH / 2.0
    w, h = PW * s, PH * s
    x0, x1, z0, z1 = cx - w / 2.0, cx + w / 2.0, cz - h / 2.0, cz + h / 2.0
    # +X then +Z → normal -Y (out of the facade, towards the street)
    glazing.append(quad(P(x0, 0, z0), P(x1, 0, z0), P(x1, 0, z1), P(x0, 0, z1)))
    holes.append(rect_xz(x0, x1, z0, z1))

wall = rg.Brep.CreatePlanarBreps([rect_xz(0, W, Z0, Z0 + H)] + holes, TOL)[0]
floor = quad(P(0, 0, Z0), P(W, 0, Z0), P(W, D, Z0), P(0, D, Z0))          # normal +Z
ceiling = quad(P(0, 0, Z0 + H), P(0, D, Z0 + H), P(W, D, Z0 + H), P(W, 0, Z0 + H))
side_l = quad(P(0, 0, Z0), P(0, 0, Z0 + H), P(0, D, Z0 + H), P(0, D, Z0))
side_r = quad(P(W, 0, Z0), P(W, D, Z0), P(W, D, Z0 + H), P(W, 0, Z0 + H))
back = quad(P(0, D, Z0), P(0, D, Z0 + H), P(W, D, Z0 + H), P(W, D, Z0))

shading = []
if depth > 0:
    shading.append(quad(P(0, 0, Z0 + H), P(W, 0, Z0 + H), P(W, -depth, Z0 + H), P(0, -depth, Z0 + H)))
opp = rg.Box(rg.Plane.WorldXY, rg.Interval(-30, W + 30),
             rg.Interval(-STREET - OPP_D, -STREET), rg.Interval(0, OPP_H)).ToBrep()
shading.append(opp)

view_ctx = [wall, ceiling, side_l, side_r, back] + shading
sun_ctx = shading
wwr = round(sum(PW * PH * a for a in vals) / (W * H), 3)
