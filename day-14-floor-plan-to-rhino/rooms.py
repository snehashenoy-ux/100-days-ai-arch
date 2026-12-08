"""Rooms from Day 13's wall vectors + the scan.

Boundaries are the detected walls, the thin straight lines in the scan
(partitions Day 13 dropped) and the building outline (so windows don't leak).
Rooms are found with a watershed on the distance to the nearest boundary:
each room's middle is a "basin", and doorways are the narrow necks between them.
"""
import cv2
import numpy as np
from skimage.segmentation import watershed

# The bottom dimension line runs from x = 63 to x = 925.5 and is labelled 148'-11".
# Check: the top one predicts 298 px for 51'-6"; it measures 297 px.
DIM_PX = (63.0, 925.5)
DIM_FT = 148 + 11 / 12
FT_PER_PX = DIM_FT / (DIM_PX[1] - DIM_PX[0])


def rect(w, h):
    return cv2.getStructuringElement(cv2.MORPH_RECT, (w, h))


def wall_raster(walls, cols, size, thickness):
    w, h = size
    m = np.zeros((h, w), np.uint8)
    t = max(2, round(thickness))
    for x1, y1, x2, y2 in walls:
        cv2.line(m, (x1, y1), (x2, y2), 255, t)
    for x, y, cw, ch in cols:
        cv2.rectangle(m, (x, y), (x + cw, y + ch), 255, -1)
    return m


def footprint(binary, close_px=61, open_px=25):
    """Building outline: thick ink, closed across window gaps, holes filled,
    then opened to cut off the dimension and extension lines."""
    thick = cv2.morphologyEx(binary, cv2.MORPH_OPEN, rect(3, 3))
    c = cv2.morphologyEx(thick, cv2.MORPH_CLOSE, rect(close_px, close_px))
    cs, _ = cv2.findContours(c, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    f = np.zeros_like(binary)
    cv2.drawContours(f, [max(cs, key=cv2.contourArea)], -1, 255, -1)
    f = cv2.morphologyEx(f, cv2.MORPH_OPEN, rect(open_px, open_px))
    cs, _ = cv2.findContours(f, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros_like(binary)
    big = max(cs, key=cv2.contourArea)
    cv2.drawContours(out, [big], -1, 255, -1)
    return out, cv2.approxPolyDP(big, 3, True).reshape(-1, 2)


def find_rooms(walls, cols, binary, thickness, seed_px=9, line_px=14, min_ft2=15):
    h, w = binary.shape
    wm = wall_raster(walls, cols, (w, h), thickness)
    foot, outline = footprint(binary)
    thin = (cv2.morphologyEx(binary, cv2.MORPH_OPEN, rect(line_px, 1))
            | cv2.morphologyEx(binary, cv2.MORPH_OPEN, rect(1, line_px)))
    bound = wm | thin | (255 - foot)
    free = (bound == 0).astype(np.uint8)
    dist = cv2.distanceTransform(free, cv2.DIST_L2, 5)
    # A seed is any spot further than seed_px (≈1.5 ft) from a boundary.
    # Doorways are ~17 px wide, so their middle is < 9 px from the jambs and they don't seed.
    n, markers = cv2.connectedComponents((dist > seed_px).astype(np.uint8), connectivity=4)
    lab = watershed(-dist, markers, mask=free > 0)

    rooms = []
    for i in range(1, n):
        comp = (lab == i).astype(np.uint8) * 255
        area = float((comp > 0).sum()) * FT_PER_PX ** 2
        if area < min_ft2:
            continue
        cs, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        c = max(cs, key=cv2.contourArea)
        poly = cv2.approxPolyDP(c, 1.5, True).reshape(-1, 2)
        M = cv2.moments(comp, binaryImage=True)
        cx, cy = M["m10"] / M["m00"], M["m01"] / M["m00"]
        x, y, bw, bh = cv2.boundingRect(c)
        rooms.append({
            "id": len(rooms) + 1, "_lab": i,
            "poly_px": poly.tolist(),
            "centroid_px": [round(cx, 1), round(cy, 1)],
            "bbox_px": [int(x), int(y), int(bw), int(bh)],
            "area_ft2": round(area),
            "width_ft": round(min(bw, bh) * FT_PER_PX, 1),
            "length_ft": round(max(bw, bh) * FT_PER_PX, 1),
        })
    _facts(rooms, lab, foot)
    return rooms, lab, foot, outline, wm


def _facts(rooms, lab, foot):
    """Neighbours (rooms reachable through a doorway-sized gap) and whether the
    room sits on the façade. These are what the LLM gets instead of text."""
    by_lab = {r["_lab"]: r for r in rooms}
    edge = cv2.morphologyEx(foot, cv2.MORPH_GRADIENT, rect(3, 3)) > 0
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    for r in rooms:
        comp = (lab == r["_lab"]).astype(np.uint8)
        ring = cv2.dilate(comp, k) > 0
        touching = set(np.unique(lab[ring])) - {0, r["_lab"]}
        r["neighbours"] = sorted(by_lab[t]["id"] for t in touching if t in by_lab)
        facade = cv2.dilate(comp, rect(31, 31)) > 0
        r["facade_ft"] = round(float((facade & edge).sum()) * FT_PER_PX, 1)
    for r in rooms:
        del r["_lab"]


if __name__ == "__main__":
    # .venv/bin/python rooms.py ../day-13-floor-plan-vectoriser/out/walls.json --out out/
    import argparse
    import json
    from pathlib import Path

    ap = argparse.ArgumentParser()
    ap.add_argument("walls_json")
    ap.add_argument("--out", default="out")
    ap.add_argument("--seed", type=int, default=9, help="min distance from a wall (px) for a room seed")
    a = ap.parse_args()
    src = Path(a.walls_json)
    d = json.loads(src.read_text())
    plan = (src.parent / ".." / d["source"]).resolve()
    gray = cv2.imread(str(plan), cv2.IMREAD_GRAYSCALE)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    rooms, lab, foot, outline, _ = find_rooms(d["walls"], d["columns"], binary, d["wall_thickness"], seed_px=a.seed)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "rooms.json").write_text(json.dumps({
        "source": str(plan), "walls_json": str(src.resolve()), "ft_per_px": FT_PER_PX,
        "scale_from": {"dimension": "148'-11\"", "px": list(DIM_PX)},
        "outline_px": outline.tolist(), "rooms": rooms}, indent=1))
    print(f"{len(rooms)} rooms, {sum(r['area_ft2'] for r in rooms)} sq ft "
          f"(footprint {int((foot > 0).sum() * FT_PER_PX ** 2)} sq ft), {FT_PER_PX * 12:.2f} in/px")
