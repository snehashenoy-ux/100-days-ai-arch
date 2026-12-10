"""One photo → coloured point cloud (Day 5's method), written in Day 5's cloud.ply format.

    ../day-05-depth-point-cloud/.venv/bin/python make_cloud.py source/room.png data/room_cloud.ply

Depth Anything V2 (the metric outdoor model Day 5 already downloaded) guesses a depth per pixel.
Indoors its metres are off, so the depth is remapped to NEAR..FAR metres.
The photo is upscaled first so one pixel = one point gives a dense cloud.
"""
import sys

import numpy as np
import torch
from PIL import Image
from transformers import pipeline

MODEL = "depth-anything/Depth-Anything-V2-Metric-Outdoor-Small-hf"
UPSCALE = 1.5            # 387 × 516 → 580 × 774 ≈ 450k points
FOV = 60.0               # horizontal field of view of the photo, degrees
NEAR, FAR = 1.2, 5.0     # metres: nearest and farthest surface after rescaling (a small attic bedroom)


def main(src, dst):
    img = Image.open(src).convert("RGB")
    img = img.resize((round(img.width * UPSCALE), round(img.height * UPSCALE)), Image.LANCZOS)
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    d = pipeline("depth-estimation", model=MODEL, device=dev)(img)["predicted_depth"]
    d = torch.nn.functional.interpolate(d.reshape(1, 1, *d.shape[-2:]).float(), size=img.size[::-1],
                                        mode="bicubic", align_corners=False).squeeze().cpu().numpy()
    lo, hi = np.percentile(d, [0.5, 99.5])
    d = NEAR + np.clip((d - lo) / (hi - lo), 0, 1.05) * (FAR - NEAR)
    H, W = d.shape
    f = (W / 2) / np.tan(np.radians(FOV) / 2)
    v, u = np.mgrid[0:H, 0:W]
    z = d[v, u].ravel()
    x = (u.ravel() - W / 2) * z / f
    up = -(v.ravel() - H / 2) * z / f
    rgb = np.asarray(img).reshape(-1, 3)
    dt = np.dtype([("x", "<f8"), ("y", "<f8"), ("z", "<f8"), ("r", "u1"), ("g", "u1"), ("b", "u1")])
    a = np.empty(len(z), dt)
    a["x"], a["y"], a["z"] = x, z, up                       # Z-up, Y forward: Day 5's convention
    a["r"], a["g"], a["b"] = rgb[:, 0], rgb[:, 1], rgb[:, 2]
    head = ("ply\nformat binary_little_endian 1.0\n"
            f"element vertex {len(a)}\n"
            "property double x\nproperty double y\nproperty double z\n"
            "property uchar red\nproperty uchar green\nproperty uchar blue\nend_header\n")
    with open(dst, "wb") as fh:
        fh.write(head.encode() + a.tobytes())
    print(f"{src}: {W}×{H} → {len(a):,} points, depth {d.min():.2f}–{d.max():.2f} m → {dst}")
    Image.fromarray((255 * (1 - d / d.max())).astype(np.uint8)).save(dst.replace(".ply", "_depth.png"))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
