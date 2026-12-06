"""Day 09 · direct sun hours, the same method as Ladybug's LB Direct Sun Hours:
for every sun position in the period, cast a ray from each analysis point toward
the sun. If nothing blocks it (and the surface faces the sun) the point gets
that timestep's worth of sun.

Sun positions come from ladybug-core (the library under the Ladybug plugin).
"""
import numpy as np
from ladybug.location import Location
from ladybug.sunpath import Sunpath

BARCELONA = Location("Barcelona", country="Spain", latitude=41.39, longitude=2.17,
                     time_zone=1, elevation=12)
PERIOD = dict(month=3, day=21, start=8, end=18, timestep=4)   # 21 March, 8:00–18:00, every 15 min


def sun_vectors(month=3, day=21, start=8, end=18, timestep=4, location=BARCELONA):
    """Unit vectors pointing TO the sun, one per timestep centre, sun above the horizon only."""
    sp = Sunpath.from_location(location)
    out = []
    for i in range(int((end - start) * timestep)):
        hour = start + (i + 0.5) / timestep
        sun = sp.calculate_sun(month, day, hour)
        if sun.altitude > 0:
            v = sun.sun_vector_reversed
            out.append((v.x, v.y, v.z))
    return np.array(out, float), (end - start)


def _blocked(origins, d, tris, eps=1e-4, chunk=400):
    """Möller–Trumbore: does the ray origin + t·d (t > 0) hit any triangle?"""
    v0 = tris[:, 0]
    e1, e2 = tris[:, 1] - v0, tris[:, 2] - v0
    p = np.cross(d, e2)
    det = e1 @ p.T if p.ndim == 1 else np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1), 0)
    out = np.zeros(len(origins), bool)
    for k in range(0, len(origins), chunk):
        s = origins[k:k + chunk, None, :] - v0[None]
        u = np.einsum("ntk,tk->nt", s, p) * inv
        q = np.cross(s, e1[None])
        v = (q @ d) * inv
        t = np.einsum("ntk,tk->nt", q, e2) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > eps)
        out[k:k + chunk] = hit.any(1)
    return out


def direct_sun_hours(points, scene, period=PERIOD):
    vecs, possible = sun_vectors(**period)
    step = 1.0 / period["timestep"]
    hours = np.zeros(len(points["pts"]))
    for d in vecs:
        facing = points["normals"] @ d > 1e-6
        idx = np.where(facing)[0]
        if len(idx):
            lit = ~_blocked(points["pts"][idx], d, scene.triangles)
            hours[idx[lit]] += step
    return hours, possible
