"""Floor plan → wall segments, one function per stage.

gray → binary → wall mask → skeleton → Hough segments → snapped + merged walls
Columns (the thick square piers) are found separately as rectangles.
"""
import cv2
import numpy as np
from skimage.morphology import skeletonize


def rect(w, h):
    return cv2.getStructuringElement(cv2.MORPH_RECT, (w, h))


def load_gray(path, long_side=None):
    g = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if g is None:
        raise FileNotFoundError(path)
    if long_side:
        s = long_side / max(g.shape)
        g = cv2.resize(g, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return g


def binarize(gray):
    """Ink = 255. Otsu works on a clean scan; uneven photos need adaptiveThreshold instead."""
    _, b = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return b


def wall_mask(binary, min_thick=3, min_len=25, column=6):
    """Keep ink that is at least `min_thick` px thick AND part of a straight
    horizontal/vertical run at least `min_len` px long. That removes text,
    hatching, door swings, the crossed boxes and thin dimension lines.
    Thick square columns are added back from a larger opening.
    Returns (walls, horizontal, vertical, columns)."""
    thick = cv2.morphologyEx(binary, cv2.MORPH_OPEN, rect(min_thick, min_thick))
    h = cv2.morphologyEx(thick, cv2.MORPH_OPEN, rect(min_len, 1))
    v = cv2.morphologyEx(thick, cv2.MORPH_OPEN, rect(1, min_len))
    cols = cv2.morphologyEx(binary, cv2.MORPH_OPEN, rect(column, column))
    return h | v | cols, h, v, cols


def wall_thickness(mask):
    """Typical wall thickness in px: 2 × median distance-to-background along the skeleton."""
    d = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
    s = skeletonize(mask > 0)
    return float(2 * np.median(d[s])) if s.any() else 0.0


def skeleton(mask):
    return (skeletonize(mask > 0) * 255).astype(np.uint8)


def hough(skel, min_len=12, max_gap=4):
    lines = cv2.HoughLinesP(skel, 1, np.pi / 180, threshold=12, minLineLength=min_len, maxLineGap=max_gap)
    # OpenCV 4 returns (N, 1, 4), OpenCV 5 returns (N, 4)
    return [] if lines is None else [tuple(map(int, l)) for l in np.asarray(lines).reshape(-1, 4)]


def snap(segments, tol_deg=5):
    """Snap near-horizontal/vertical segments to exact H/V. Others are kept as they are."""
    out = []
    for x1, y1, x2, y2 in segments:
        a = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180
        if min(a, 180 - a) <= tol_deg:
            y = round((y1 + y2) / 2)
            out.append(("h", min(x1, x2), y, max(x1, x2), y))
        elif abs(a - 90) <= tol_deg:
            x = round((x1 + x2) / 2)
            out.append(("v", x, min(y1, y2), x, max(y1, y2)))
        else:
            out.append(("d", x1, y1, x2, y2))
    return out


def _merge_axis(segs, axis, line_tol, gap):
    # axis "h": key = y, span = x.  axis "v": key = x, span = y.
    items = []
    for _, x1, y1, x2, y2 in segs:
        items.append((y1, x1, x2) if axis == "h" else (x1, y1, y2))
    items.sort()
    # 1) cluster parallel lines that sit within one wall thickness of each other
    clusters, cur = [], []
    for it in items:
        if cur and it[0] - cur[-1][0] > line_tol:
            clusters.append(cur)
            cur = []
        cur.append(it)
    if cur:
        clusters.append(cur)
    merged = []
    for cl in clusters:
        w = np.array([b - a + 1 for _, a, b in cl], float)
        key = round(float(np.average([k for k, _, _ in cl], weights=w)))
        # 2) join overlapping / nearly touching spans (gap smaller than a door)
        spans = sorted((a, b) for _, a, b in cl)
        s0, s1 = spans[0]
        for a, b in spans[1:]:
            if a <= s1 + gap:
                s1 = max(s1, b)
            else:
                merged.append((s0, s1, key))
                s0, s1 = a, b
        merged.append((s0, s1, key))
    if axis == "h":
        return [(a, k, b, k) for a, b, k in merged]
    return [(k, a, k, b) for a, b, k in merged]


def merge(snapped, line_tol=4, gap=6, min_len=10):
    h = _merge_axis([s for s in snapped if s[0] == "h"], "h", line_tol, gap)
    v = _merge_axis([s for s in snapped if s[0] == "v"], "v", line_tol, gap)
    d = [s[1:] for s in snapped if s[0] == "d"]
    keep = lambda s: np.hypot(s[2] - s[0], s[3] - s[1]) >= min_len
    return [s for s in h + v + d if keep(s)]


def columns(col_mask, min_side=6, max_side=22, min_fill=0.6):
    """Square piers as (x, y, w, h) rectangles.
    Only compact, mostly solid blobs count: piers merged into a thick wall form
    long or hollow components, and those are left to the wall vectors."""
    n, _, stats, _ = cv2.connectedComponentsWithStats(col_mask)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if min_side <= w <= max_side and min_side <= h <= max_side and area / (w * h) >= min_fill:
            out.append((int(x), int(y), int(w), int(h)))
    return out
