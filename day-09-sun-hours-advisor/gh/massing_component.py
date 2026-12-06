# -*- coding: utf-8 -*-
"""Day 09 · Eixample massing (GhPython, IronPython 2.7). Same geometry as massing.py.

Inputs:  h_north, h_east, h_south, h_west (m)
Outputs: analysis  5 breps in this order: courtyard, north, east, south, west inner facades
         tags      the 5 names, same order
         context   every wing of the block + 8 neighbours (blocks the sun)
"""
import math
import Rhino.Geometry as rg
import scriptcontext as sc

BLOCK, STREET, CHAMFER, DEPTH, CONTEXT_H = 113.3, 20.0, 15.0, 20.0, 21.0
SIDES = ["north", "east", "south", "west"]
TOL = sc.doc.ModelAbsoluteTolerance


def rot(p, k):
    x, y = p
    for _ in range(k):
        x, y = y, -x
    return (x, y)


h, c = BLOCK / 2, CHAMFER
hi, ci = h - DEPTH, CHAMFER - DEPTH * (2 - math.sqrt(2))
NORTH_OUT = [(h - c / 2, h - c / 2), (h - c, h), (-h + c, h), (-h + c / 2, h - c / 2)]
NORTH_IN = [(hi - ci / 2, hi - ci / 2), (hi - ci, hi), (-hi + ci, hi), (-hi + ci / 2, hi - ci / 2)]
CHAINS = dict((s, ([rot(p, k) for p in NORTH_OUT], [rot(p, k) for p in NORTH_IN])) for k, s in enumerate(SIDES))
H = {"north": h_north or 27, "east": h_east or 27, "south": h_south or 27, "west": h_west or 27}


def pl(pts, dx=0, dy=0, close=False):
    P = [rg.Point3d(x + dx, y + dy, 0) for x, y in pts]
    if close:
        P.append(P[0])
    return rg.PolylineCurve(P)


def wing(outer, inner, ht, dx, dy):
    srf = rg.Surface.CreateExtrusion(pl(outer + inner[::-1], dx, dy, True), rg.Vector3d(0, 0, ht))
    return srf.ToBrep().CapPlanarHoles(TOL)


context = []
pitch = BLOCK + STREET
for i in (-1, 0, 1):
    for j in (-1, 0, 1):
        for s in SIDES:
            ht = H[s] if (i, j) == (0, 0) else CONTEXT_H
            context.append(wing(CHAINS[s][0], CHAINS[s][1], ht, i * pitch, j * pitch))

# courtyard floor, normal up
court_pts = [(hi, -hi + ci), (hi, hi - ci), (hi - ci, hi), (-hi + ci, hi),
             (-hi, hi - ci), (-hi, -hi + ci), (-hi + ci, -hi), (hi - ci, -hi)]
court = rg.Brep.CreatePlanarBreps(pl(court_pts, close=True), TOL)[0]
if court.Faces[0].NormalAt(0.5, 0.5).Z < 0:
    court.Flip()
analysis, tags = [court], ["courtyard"]

# inner facades, normals pointing into the courtyard
for s in SIDES:
    inner = CHAINS[s][1]
    b = rg.Surface.CreateExtrusion(pl(inner), rg.Vector3d(0, 0, H[s])).ToBrep()
    f = b.Faces[0]
    u, v = f.Domain(0).Mid, f.Domain(1).Mid
    pt, n = f.PointAt(u, v), f.NormalAt(u, v)
    if f.OrientationIsReversed:
        n = -n
    if n.X * -pt.X + n.Y * -pt.Y < 0:
        b.Flip()
    analysis.append(b)
    tags.append(s)
