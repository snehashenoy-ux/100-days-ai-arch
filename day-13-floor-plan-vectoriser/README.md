# Day 13 · Floor Plan Vectoriser (part 1 of 2)

A 1920s scanned floor plan in, wall vectors out. OpenCV keeps only the walls, Hough finds the lines, and Python snaps and merges them into **152 wall segments and 102 columns**, saved as SVG and JSON. Part 2 (Day 14) turns `walls.json` into a DXF for Rhino and labels the rooms with an LLM.

![overlay](out/overlay.png)

▶ **Reel:** [`media/reel.mp4`](media/reel.mp4) (9:16, 17 s). The six stages morph into each other, printed like a risograph poster.

## Pipeline

![steps](out/steps.png)

1. **Gray → binary.** Otsu threshold, ink = white.
2. **Wall mask.** In this plan the partitions are only 3–4 px thick, about the same as the text strokes, so a plain morphological opening can't separate them. Instead, the mask keeps ink that is **at least 3 px thick _and_ part of a straight horizontal or vertical run of at least 25 px** (openings with 25×1 and 1×25 kernels). Text, hatching, door swings, the crossed boxes and the thin dimension lines all fail one of the two tests. The square piers come back from a separate 6×6 opening.
3. **Skeleton.** The mask is thinned to 1 px centrelines (`skimage.morphology.skeletonize`).
4. **Hough.** `cv2.HoughLinesP` on the skeleton finds 247 raw segments.
5. **Snap + merge.** Segments within 5° of horizontal or vertical are snapped. Parallel segments within one wall thickness (≈3.8 px) are clustered, and collinear pieces with a gap under 12 px are joined. 12 px is below a door width at this scale (3 ft ≈ 19 px), so doors stay open.
6. **Columns.** Compact, mostly solid blobs between 6 and 22 px.

![before / after](out/before_after.png)

## Run

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python vectorise.py plans/gaylord_apartments.png --out out/
```

Options: `--min-thick` (thinnest wall, px), `--min-len` (shortest straight run, px), `--gap` (largest gap to join, px).

## Files

| File | What it is |
|---|---|
| `vectorise.py` | CLI: runs the pipeline and writes everything in `out/` |
| `steps.py` | One function per stage |
| `make_reel.py` | Renders the reel: each transition is the real operation (threshold sweep, growing kernel, erosion, Hough lines drawing in) |
| `media/reel.mp4`, `media/reel_cover.jpg` | The reel and its cover |
| `plans/gaylord_apartments.png` | Input: typical floor plan, Gaylord Apartments, Los Angeles. Walker and Eisen, architects (built 1924). Source: [Wikimedia Commons](https://commons.wikimedia.org/w/index.php?search=floor+plans&title=Special%3AMediaSearch&type=image) |
| `out/walls.svg` | Plan underneath, walls (red) and columns (blue) on top |
| `out/walls_only.svg` | Just the vectors |
| `out/walls.json` | Segments `[x1, y1, x2, y2]`, columns `[x, y, w, h]`, wall thickness, parameters (input for Day 14) |
| `out/overlay.png`, `out/steps.png`, `out/before_after.png` | Images |

## What it gets wrong

- **Windows split the exterior wall into dashes.** That's technically correct (they are openings), but the vectors don't know the difference between a window and a missing wall.
- **Piers merged into the thick exterior wall are missed.** They fail the "compact blob" test, so corners and some façade piers only appear as wall lines.
- **Thin walls are lost.** Closets and bathroom partitions drawn with 1–2 px lines fall under the 3 px threshold, in the same class as dimension lines. Lowering `--min-thick` to 2 brings them back, but brings the dimension lines with them.
- **7 diagonal fragments** are noise from the skeleton around piers, not real walls.
- Coordinates are in **pixels**. Scaling to feet or metres needs the dimension string (148'-11" along the bottom), which is a Day 14 job.

## Learnings

- Wall thickness alone wasn't enough: these 1920s partitions are as thin as the lettering. **Thick + long + straight** together separates them.
- Hough on a skeleton returns several short pieces per wall. The cleanup (snap, cluster, join) is where most of the work is.
- OpenCV 5 changed `HoughLinesP` to return `(N, 4)` instead of `(N, 1, 4)`.
