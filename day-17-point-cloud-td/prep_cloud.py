"""Day 5's cloud.ply → two float32 PLYs TouchDesigner's Point File In TOP reads directly.

    ../day-13-floor-plan-vectoriser/.venv/bin/python prep_cloud.py

  data/cloud_td.ply   the 3D points: Y-up (TD), centred, ~1 unit = 10 m, far outliers dropped
  data/flat_td.ply    the SAME points in the same order, slid along their camera rays onto one photo plane
Both carry the photo colour as r, g, b floats in 0..1. Because the order matches, TD can blend
one into the other per point: that is the "photo lifts into 3D" move.

Day 5 wrote metres, Z-up, Y into the scene (Rhino's convention). TD is Y-up with the camera
looking down -Z, so (x, y, z)_rhino → (x, z, -y)_td.
"""
import argparse
from pathlib import Path

import numpy as np

SRC = Path("../day-05-depth-point-cloud/cloud.ply")
OUT = Path("data")
SCALE = 0.1                   # 10 m → 1 TD unit
FAR_PCT = 100                 # keep every point: the farthest ones are the end of the street, not sky
PLANE_DIST = 1.2            # photo plane, in TD units in front of the original camera


def read_ply(path):
    f = path.open("rb")
    head = b""
    while not head.endswith(b"end_header\n"):
        head += f.read(1)
    dt = np.dtype([("x", "<f8"), ("y", "<f8"), ("z", "<f8"), ("r", "u1"), ("g", "u1"), ("b", "u1")])
    return np.frombuffer(f.read(), dt)


def write_ply(path, xyz, rgb):
    n = len(xyz)
    head = ("ply\nformat binary_little_endian 1.0\n"
            f"element vertex {n}\n"
            "property float x\nproperty float y\nproperty float z\n"
            "property float r\nproperty float g\nproperty float b\nend_header\n")
    data = np.hstack([xyz, rgb]).astype("<f4")
    path.write_bytes(head.encode() + data.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(SRC))
    ap.add_argument("--name", default="")          # "room" → data/room_cloud_td.ply, data/room_flat_td.ply
    ap.add_argument("--scale", type=float, default=SCALE)
    args = ap.parse_args()
    scale, pre = args.scale, (args.name + "_" if args.name else "")
    a = read_ply(Path(args.src))
    depth = a["y"]
    keep = depth <= np.percentile(depth, FAR_PCT)
    a = a[keep]
    x, y, z = a["x"], a["y"], a["z"]
    rgb = np.stack([a["r"], a["g"], a["b"]], 1) / 255.0

    td = np.stack([x, z, -y], 1)
    centre = np.array([np.median(td[:, 0]), np.percentile(td[:, 1], 30), np.median(td[:, 2])])
    td = (td - centre) * scale

    # back onto the photo: slide every point along its camera ray onto one plane in front of the
    # original camera. Seen from that camera, flat and cloud are pixel-identical, so the lift is seamless.
    cam = (np.zeros(3) - centre) * scale
    plane_z = cam[2] - PLANE_DIST
    t = (plane_z - cam[2]) / (td[:, 2] - cam[2])
    flat = cam + (td - cam) * t[:, None]
    print("original camera in TD units:", cam.round(3), " cloud median:", np.median(td, 0).round(2), " photo plane z:", round(plane_z, 3))

    OUT.mkdir(exist_ok=True)
    write_ply(OUT / f"{pre}cloud_td.ply", td, rgb)
    write_ply(OUT / f"{pre}flat_td.ply", flat, rgb)
    print(f"{len(td)} points kept of {len(keep)}")
    for name, p in (("cloud", td), ("flat", flat)):
        print(name, "min", p.min(0).round(2), "max", p.max(0).round(2))


if __name__ == "__main__":
    main()
