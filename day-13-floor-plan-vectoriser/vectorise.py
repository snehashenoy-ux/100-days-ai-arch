"""Day 13 · Floor plan vectoriser (part 1 of 2).

    .venv/bin/python vectorise.py plans/gaylord_apartments.png --out out/

Writes to --out:
  walls.svg         original plan underneath, detected walls (red) and columns on top
  walls_only.svg    just the vectors
  walls.json        segments + columns + wall thickness (Day 14 turns this into DXF)
  overlay.png       raster version of walls.svg
  steps.png         gray → binary → wall mask → skeleton → Hough → merged
  before_after.png  scan next to the clean vector drawing
"""
import argparse
import base64
import json
from pathlib import Path

import cv2
import numpy as np
import svgwrite

import steps

RED = (40, 40, 230)      # BGR
COL = (230, 120, 40)


def draw_segments(img, segs, color, t=2):
    for x1, y1, x2, y2 in segs:
        cv2.line(img, (x1, y1), (x2, y2), color, t, cv2.LINE_AA)
    return img


def draw_columns(img, cols, color):
    for x, y, w, h in cols:
        cv2.rectangle(img, (x, y), (x + w, y + h), color, -1)
    return img


def labelled(img, text):
    im = img if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    im = im.copy()
    cv2.rectangle(im, (0, 0), (len(text) * 15 + 24, 40), (255, 255, 255), -1)
    cv2.putText(im, text, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (20, 20, 20), 2, cv2.LINE_AA)
    return im


def write_svg(path, size, segs, cols, thickness, image_path=None):
    w, h = size
    dwg = svgwrite.Drawing(str(path), size=(w, h), viewBox=f"0 0 {w} {h}")
    if image_path:
        data = base64.b64encode(Path(image_path).read_bytes()).decode()
        dwg.add(dwg.image(f"data:image/png;base64,{data}", insert=(0, 0), size=(w, h), opacity=0.55))
    else:
        dwg.add(dwg.rect((0, 0), (w, h), fill="white"))
    walls = dwg.add(dwg.g(id="walls", stroke="#e0282a" if image_path else "#111",
                          stroke_width=max(1.5, thickness), stroke_linecap="square", fill="none"))
    for x1, y1, x2, y2 in segs:
        walls.add(dwg.line((x1, y1), (x2, y2)))
    piers = dwg.add(dwg.g(id="columns", fill="#2878e6" if image_path else "#111"))
    for x, y, cw, ch in cols:
        piers.add(dwg.rect((x, y), (cw, ch)))
    dwg.save()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--out", default="out")
    ap.add_argument("--min-thick", type=int, default=3, help="thinnest wall to keep (px)")
    ap.add_argument("--min-len", type=int, default=25, help="shortest straight wall run to keep (px)")
    ap.add_argument("--gap", type=int, default=12, help="join collinear pieces closer than this; keep it below a door width")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    gray = steps.load_gray(a.plan)
    binary = steps.binarize(gray)
    mask, _, _, col_mask = steps.wall_mask(binary, a.min_thick, a.min_len)
    thick = steps.wall_thickness(mask)
    skel = steps.skeleton(mask)
    raw = steps.hough(skel)
    snapped = steps.snap(raw)
    walls = steps.merge(snapped, line_tol=max(3, round(thick)), gap=a.gap)
    cols = steps.columns(col_mask)

    h, w = gray.shape
    n_h = sum(1 for s in walls if s[1] == s[3])
    n_v = sum(1 for s in walls if s[0] == s[2])
    total_len = sum(np.hypot(x2 - x1, y2 - y1) for x1, y1, x2, y2 in walls)
    print(f"{a.plan}: {w}×{h}px, wall ≈ {thick:.1f}px thick")
    print(f"hough {len(raw)} raw → {len(walls)} walls ({n_h} H, {n_v} V, {len(walls) - n_h - n_v} other), "
          f"{total_len:.0f}px of wall, {len(cols)} columns")

    (out / "walls.json").write_text(json.dumps({
        "source": str(a.plan), "width": w, "height": h, "units": "px",
        "wall_thickness": round(thick, 2),
        "params": {"min_thick": a.min_thick, "min_len": a.min_len, "gap": a.gap},
        "walls": [list(s) for s in walls],
        "columns": [list(c) for c in cols],
    }, indent=1))
    write_svg(out / "walls.svg", (w, h), walls, cols, thick, image_path=a.plan)
    write_svg(out / "walls_only.svg", (w, h), walls, cols, thick)

    base = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    faded = cv2.addWeighted(base, 0.45, np.full_like(base, 255), 0.55, 0)
    overlay = draw_columns(draw_segments(faded.copy(), walls, RED, max(2, round(thick))), cols, COL)
    cv2.imwrite(str(out / "overlay.png"), overlay)

    white = np.full_like(base, 255)
    hough_img = draw_segments(faded.copy(), raw, (0, 150, 0), 1)
    clean = draw_columns(draw_segments(white.copy(), walls, (20, 20, 20), max(2, round(thick))), cols, (20, 20, 20))
    tiles = [labelled(gray, "1 gray"), labelled(255 - binary, "2 binary (Otsu)"),
             labelled(255 - mask, "3 wall mask"), labelled(255 - skel, "4 skeleton"),
             labelled(hough_img, f"5 Hough: {len(raw)} lines"), labelled(overlay, f"6 merged: {len(walls)} walls")]
    grid = np.vstack([np.hstack(tiles[:3]), np.hstack(tiles[3:])])
    cv2.imwrite(str(out / "steps.png"), cv2.resize(grid, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA))
    cv2.imwrite(str(out / "before_after.png"), np.hstack([labelled(base, "scan"), labelled(clean, "vectors")]))


if __name__ == "__main__":
    main()
