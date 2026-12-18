# -*- coding: utf-8 -*-
"""Day 20 · Summer solar gain on the glass (GhPython, IronPython 2.7). Needs no Radiance.

LB Cumulative Sky Matrix needs Radiance (gendaymtx), which isn't installed here, so this does
the same job directly with ladybug-core:

  sun      ladybug Sunpath for Barcelona, the 21st of June, July, August and September,
           every hour the sun is up, each day weighted by the days in its month
  weather  ladybug's ASHRAE clear sky (Wea.from_ashrae_clear_sky): DNI and DHI per hour.
           Clear sky is the worst case for summer gain. No EPW needed.
  direct   DNI x cos(angle to the glass), only if the ray to the sun misses the balcony and
           the building opposite (Rhino MeshRay, as in LB Incident Radiation)
  diffuse  DHI x the cosine-weighted fraction of the 145 Tregenza sky patches that the point
           sees (isotropic sky). Vertical unshaded glass sees 0.5.
  ground   0.2 x GHI x 0.5 for vertical glass (crude, like Ladybug's ground hemisphere)

Inputs   glazing (list of Breps), sun_ctx (list), grid (cell size, m)
Outputs  heat_kwh (total on all glass, Jun–Sep), kwh_m2 (per cell), mesh (coloured), legend
"""
import math
import Rhino.Geometry as rg
from Rhino.Geometry.Intersect import Intersection
import scriptcontext as sc
import System.Drawing as sd

from ladybug.location import Location
from ladybug.wea import Wea
from ladybug.sunpath import Sunpath
from ladybug.dt import DateTime
from ladybug.viewsphere import view_sphere

KEY = "day20_sun"
if KEY not in sc.sticky:                     # weather + sun once per session, not per evaluation
    loc = Location("Barcelona", country="ESP", latitude=41.39, longitude=2.17, time_zone=1, elevation=12)
    wea = Wea.from_ashrae_clear_sky(loc)
    dni, dhi, ghi = (wea.direct_normal_irradiance.values, wea.diffuse_horizontal_irradiance.values,
                     wea.global_horizontal_irradiance.values)
    sp = Sunpath.from_location(loc)
    suns, dif_wh, gnd_wh = [], 0.0, 0.0
    for month, days in ((6, 30), (7, 31), (8, 31), (9, 30)):
        for hour in range(24):
            hoy = int(DateTime(month, 21, hour).hoy)
            sun = sp.calculate_sun(month, 21, hour)
            dif_wh += dhi[hoy] * days
            gnd_wh += 0.2 * ghi[hoy] * 0.5 * days
            if sun.altitude > 0 and dni[hoy] > 0:
                v = sun.sun_vector.reverse()          # towards the sun
                suns.append((rg.Vector3d(v.x, v.y, v.z), dni[hoy] * days))
    dome = [rg.Vector3d(v.x, v.y, v.z) for v in view_sphere.tregenza_dome_vectors]
    sc.sticky[KEY] = (suns, dif_wh, gnd_wh, dome)
suns, dif_wh, gnd_wh, dome = sc.sticky[KEY]

import Rhino
import rhinoscriptsyntax as rs

# GhPython hands geometry over as GH document ids: coerce them in the Grasshopper document
sc.doc = ghdoc
glazing = [rs.coercebrep(g) for g in (glazing or [])]
sun_ctx = [rs.coercebrep(g) for g in (sun_ctx or [])]
sc.doc = Rhino.RhinoDoc.ActiveDoc

cell = float(grid) if grid else 0.25
ctx = rg.Mesh()
for b in sun_ctx:
    for m in rg.Mesh.CreateFromBrep(b, rg.MeshingParameters.Coarse) or []:
        ctx.Append(m)


def blocked(p, v):
    return ctx.Faces.Count > 0 and Intersection.MeshRay(ctx, rg.Ray3d(p, v)) >= 0


total_wh, kwh_m2, cells = 0.0, [], []
for b in (glazing or []):
    face = b.Faces[0]
    srf = face.UnderlyingSurface()
    u0, u1 = srf.Domain(0).T0, srf.Domain(0).T1
    v0, v1 = srf.Domain(1).T0, srf.Domain(1).T1
    lu = srf.PointAt(u0, v0).DistanceTo(srf.PointAt(u1, v0))
    lv = srf.PointAt(u0, v0).DistanceTo(srf.PointAt(u0, v1))
    nu, nv = max(1, int(math.ceil(lu / cell))), max(1, int(math.ceil(lv / cell)))
    area = lu * lv / (nu * nv)
    for i in range(nu):
        for j in range(nv):
            ua, ub = u0 + (u1 - u0) * i / nu, u0 + (u1 - u0) * (i + 1) / nu
            va, vb = v0 + (v1 - v0) * j / nv, v0 + (v1 - v0) * (j + 1) / nv
            uc, vc = (ua + ub) / 2.0, (va + vb) / 2.0
            n = face.NormalAt(uc, vc)
            p = srf.PointAt(uc, vc) + n * 0.02
            wh = 0.0
            for v, w in suns:
                c = v * n
                if c > 0 and not blocked(p, v):
                    wh += w * c
            seen = tot = 0.0
            for v in dome:
                c = v * n
                if c > 0:
                    tot += c
                    if not blocked(p, v):
                        seen += c
            wh += dif_wh * (seen / tot if tot else 0) + gnd_wh
            kwh_m2.append(wh / 1000.0)
            total_wh += wh * area
            cells.append([srf.PointAt(a, b2) for a, b2 in ((ua, va), (ub, va), (ub, vb), (ua, vb))])

heat_kwh = round(total_wh / 1000.0, 1)

# coloured mesh for the viewport / GIF: blue (low) → yellow → red (high), fixed scale
LO, HI = 0.0, 600.0
ramp = [(75, 107, 169), (115, 147, 202), (170, 200, 247), (193, 213, 208), (245, 239, 103),
        (252, 230, 74), (239, 156, 21), (234, 123, 0), (234, 74, 0), (234, 38, 0)]


def colour(x):
    t = min(0.999, max(0.0, (x - LO) / (HI - LO))) * (len(ramp) - 1)
    k = int(t)
    f = t - k
    a, b2 = ramp[k], ramp[min(k + 1, len(ramp) - 1)]
    return sd.Color.FromArgb(*[int(a[q] + (b2[q] - a[q]) * f) for q in range(3)])


mesh = rg.Mesh()
for pts, val in zip(cells, kwh_m2):
    k = mesh.Vertices.Count
    for p in pts:
        mesh.Vertices.Add(p)
        mesh.VertexColors.Add(colour(val))
    mesh.Faces.AddFace(k, k + 1, k + 2, k + 3)
legend = "kWh/m2 Jun-Sep, clear sky: %d (blue) to %d (red)" % (LO, HI)
