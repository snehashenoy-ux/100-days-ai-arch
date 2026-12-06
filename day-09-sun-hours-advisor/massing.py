"""Day 09 · one Eixample block (Barcelona) and its 8 neighbours.

Units are metres. +X is east, +Y is north. The block is a chamfered square ring
split into four wings (north / east / south / west), each with its own height.
These four heights are the sliders the AI is allowed to change.
"""
import math
from dataclasses import dataclass, field

import numpy as np

BLOCK = 113.3     # Cerdà block side
STREET = 20.0     # street width
CHAMFER = 15.0    # leg of the 45° corner cut (approximate)
DEPTH = 20.0      # depth of the built ring (approximate)
FLOOR = 3.0       # floor-to-floor height, for floor-area estimates
SIDES = ["north", "east", "south", "west"]
SLIDERS = {f"h_{s}": s for s in SIDES}
H_MIN, H_MAX = 6.0, 30.0


def octagon(half, leg):
    """Chamfered square, counter-clockwise."""
    h, c = half, leg
    return [(h, -h + c), (h, h - c), (h - c, h), (-h + c, h),
            (-h, h - c), (-h, -h + c), (-h + c, -h), (h - c, -h)]


def _rot(p, k):
    """Rotate a point by k × -90° (north → east → south → west)."""
    x, y = p
    for _ in range(k):
        x, y = y, -x
    return (x, y)


def wing_chains(half=BLOCK / 2, leg=CHAMFER, depth=DEPTH):
    """Outer and inner boundary of each wing, from one diagonal to the other.
    Wings meet on the diagonals, halfway along each chamfer."""
    h, c = half, leg
    hi, ci = h - depth, leg - depth * (2 - math.sqrt(2))   # inner octagon (offset inward)
    north_out = [(h - c / 2, h - c / 2), (h - c, h), (-h + c, h), (-h + c / 2, h - c / 2)]
    north_in = [(hi - ci / 2, hi - ci / 2), (hi - ci, hi), (-hi + ci, hi), (-hi + ci / 2, hi - ci / 2)]
    return {s: ([_rot(p, k) for p in north_out], [_rot(p, k) for p in north_in])
            for k, s in enumerate(SIDES)}


def courtyard_polygon(half=BLOCK / 2, leg=CHAMFER, depth=DEPTH):
    return octagon(half - depth, leg - depth * (2 - math.sqrt(2)))


def polygon_area(pts):
    return 0.5 * abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1])))


def wing_footprint(outer, inner):
    return polygon_area(outer + inner[::-1])


def gfa(heights):
    """Rough gross floor area: footprint × whole floors."""
    chains = wing_chains()
    return sum(wing_footprint(*chains[s]) * int(heights[f"h_{s}"] // FLOOR) for s in SIDES)


# ------------------------------------------------------------------ meshes
def _quad(a, b, c, d):
    return [(a, b, c), (a, c, d)]


def wing_faces(outer, inner, h, dx=0.0, dy=0.0):
    """Quads of one wing prism: roof, outer wall, inner wall, two end walls.
    Returned as lists of 3D corner tuples, tagged by kind."""
    O = [(x + dx, y + dy) for x, y in outer]
    I = [(x + dx, y + dy) for x, y in inner]
    up = lambda p, z: (p[0], p[1], z)
    faces = []
    for i in range(len(O) - 1):
        faces.append(("roof", [up(O[i], h), up(O[i + 1], h), up(I[i + 1], h), up(I[i], h)]))
        faces.append(("outer", [up(O[i], 0), up(O[i + 1], 0), up(O[i + 1], h), up(O[i], h)]))
        faces.append(("inner", [up(I[i], 0), up(I[i + 1], 0), up(I[i + 1], h), up(I[i], h)]))
    for a, b in ((O[0], I[0]), (O[-1], I[-1])):
        faces.append(("end", [up(a, 0), up(b, 0), up(b, h), up(a, h)]))
    return faces


@dataclass
class Scene:
    heights: dict
    faces: list = field(default_factory=list)      # (owner, kind, corners)
    triangles: np.ndarray = None                   # (T, 3, 3) for ray casting


def build_scene(heights, context_h=21.0):
    chains = wing_chains()
    pitch = BLOCK + STREET
    scene = Scene(heights=dict(heights))
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for s in SIDES:
                h = heights[f"h_{s}"] if (i, j) == (0, 0) else context_h
                owner = s if (i, j) == (0, 0) else "context"
                for kind, quad in wing_faces(*chains[s], h, i * pitch, j * pitch):
                    scene.faces.append((owner, kind, quad))
    tris = [t for _, _, q in scene.faces for t in _quad(*q)]
    scene.triangles = np.array(tris, dtype=float)
    return scene


# ------------------------------------------------------------------ analysis points
def _inside(pt, poly):
    """Point in convex CCW polygon."""
    x, y = pt
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1) < 0:
            return False
    return True


def sample_points(heights, grid=2.0, offset=0.1):
    """Analysis cells on the courtyard ground and on each wing's inner facade.
    Returns dict of arrays: pts (N,3), normals (N,3), group (N,) str, z (N,),
    area (N,), quads (N,4,3) for drawing."""
    pts, nrm, grp, area, quads = [], [], [], [], []
    court = courtyard_polygon()
    half = max(abs(x) for x, _ in court)
    n = int(math.ceil(2 * half / grid))
    for i in range(n):
        for j in range(n):
            x, y = -half + (i + 0.5) * grid, -half + (j + 0.5) * grid
            if _inside((x, y), court):
                pts.append((x, y, offset)); nrm.append((0, 0, 1)); grp.append("courtyard")
                area.append(grid * grid)
                g = grid / 2
                quads.append([(x - g, y - g, 0.02), (x + g, y - g, 0.02), (x + g, y + g, 0.02), (x - g, y + g, 0.02)])
    for s, (_, inner) in wing_chains().items():
        h = heights[f"h_{s}"]
        rows = max(1, round(h / grid))
        dz = h / rows
        for a, b in zip(inner, inner[1:]):
            a, b = np.array(a), np.array(b)
            length = np.linalg.norm(b - a)
            if length < 1e-6:
                continue
            t = (b - a) / length
            nx, ny = t[1], -t[0]                     # perpendicular
            mid = (a + b) / 2
            if nx * -mid[0] + ny * -mid[1] < 0:      # point toward the courtyard centre
                nx, ny = -nx, -ny
            cols = max(1, round(length / grid))
            dl = length / cols
            for c in range(cols):
                for r in range(rows):
                    p = a + t * (c + 0.5) * dl
                    z = (r + 0.5) * dz
                    pts.append((p[0] + nx * offset, p[1] + ny * offset, z))
                    nrm.append((nx, ny, 0)); grp.append(s); area.append(dl * dz)
                    p0, p1 = a + t * c * dl, a + t * (c + 1) * dl
                    e = 0.05
                    quads.append([(p0[0] + nx * e, p0[1] + ny * e, r * dz), (p1[0] + nx * e, p1[1] + ny * e, r * dz),
                                  (p1[0] + nx * e, p1[1] + ny * e, (r + 1) * dz), (p0[0] + nx * e, p0[1] + ny * e, (r + 1) * dz)])
    pts = np.array(pts, float)
    return {"pts": pts, "normals": np.array(nrm, float), "group": np.array(grp),
            "z": pts[:, 2], "area": np.array(area, float), "quads": np.array(quads, float)}


def export_3dm(scene, path, cells=None, colors=None):
    """Write the massing (and optionally coloured analysis cells) to a Rhino file."""
    import rhino3dm as r3
    model = r3.File3dm()
    model.Settings.ModelUnitSystem = r3.UnitSystem.Meters
    layers = {}
    for name, col in (("block", (220, 220, 220, 255)), ("context", (150, 150, 150, 255)), ("sun_hours", (255, 200, 0, 255))):
        lay = r3.Layer(); lay.Name = name; lay.Color = col
        layers[name] = model.Layers.Add(lay)

    def add_mesh(quads, layer, vcols=None):
        m = r3.Mesh()
        for k, q in enumerate(quads):
            idx = [m.Vertices.Add(*map(float, p)) for p in q]
            m.Faces.AddFace(*idx)
            if vcols is not None:
                for _ in range(4):
                    m.VertexColors.Add(*vcols[k][:3])
        m.Normals.ComputeNormals()
        attr = r3.ObjectAttributes(); attr.LayerIndex = layers[layer]
        model.Objects.AddMesh(m, attr)

    add_mesh([q for o, _, q in scene.faces if o != "context"], "block")
    add_mesh([q for o, _, q in scene.faces if o == "context"], "context")
    if cells is not None:
        add_mesh(cells, "sun_hours", colors)
    model.Write(str(path), 8)
