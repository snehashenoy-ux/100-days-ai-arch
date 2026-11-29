# Day 06 · Prompt-to-Pavilion

Type a sentence and get a pavilion. A local LLM (Ollama, `qwen2.5:14b`) turns a description into
numbers, and Grasshopper turns those numbers into a Voronoi gridshell.

```
prompt ──► prompt_to_params.py (Ollama + pydantic) ──► params.json ──► Grasshopper ──► gridshell
```

## Run

```bash
.venv/bin/python prompt_to_params.py "a light, porous canopy for a plaza" --name porous_canopy
.venv/bin/python prompt_to_params.py --use heavy_shelter     # switch Grasshopper to a saved one
.venv/bin/python prompt_to_params.py --list
```

Each run saves `params/<name>.json` and copies it to `params.json`, the file Grasshopper watches.

## The parameters

| | range | |
|---|---|---|
| `span` × `depth` | 8–30 × 6–20 m | footprint |
| `height` | 3–9 m | peak |
| `cells` | 15–150 | Voronoi density |
| `opening` | 0.3–0.9 | hole size in each cell (light vs sheltering) |
| `curvature` | 0–1 | barrel vault → dome |
| `member` | 0.05–0.3 m | frame thickness |
| `seed` | int | cell pattern |

| prompt | span×depth | h | cells | opening | curv | member |
|---|---|---|---|---|---|---|
| a light, porous canopy for a plaza | 30×20 | 6 | 150 | 0.9 | 0.1 | 0.05 |
| a heavy, sheltering pavilion for a rainy climate | 15×12 | 6 | 40 | 0.3 | 0.2 | 0.2 |
| a playful, tall reading pavilion for a children's park | 15×12 | 7 | 90 | 0.6 | 0.3 | 0.1 |

**What broke:** Ollama's structured output enforces the JSON *shape* but not min/max limits.
The first run returned `opening: 80` (meaning 80%) and `member: 2`. The fix has three parts:
write the ranges into the prompt, send validation errors back to the model for a retry, and clamp
the values into range as a last resort.

## Grasshopper wiring (Rhino 8)

**1. Read the JSON**
- **File Path** → right-click → *Set one file* → `params.json` → right-click → **Synchronise**
- → **Python 3 Script**, with the code from [`grasshopper/read_params.py`](grasshopper/read_params.py)
  (input `path`; outputs `span depth height cells opening curvature member seed rationale`)
- `rationale` → **Panel**, so you can see why the LLM chose these numbers

**2. Flat Voronoi pattern**
- **Rectangle** (XY plane, X = `span`, Y = `depth`) → **Boundary Surfaces** → the *base surface*
- **Populate 2D** (region = rectangle, count = `cells`, seed = `seed`) → **Voronoi** (boundary = rectangle)
- **Area** of each cell → centroid → **Scale** (factor = `opening`) → the *holes*

**3. Curved surface**
- Three **Arc 3Pt** curves across the depth at x = 0, span/2 and span. The middle arc's peak is
  `height`; the end arcs' peak is `height × (1 − curvature)`, so curvature 0 gives a barrel and 1 gives a dome.
- **Loft** the three arcs → the *shell surface*

**4. Wrap the pattern onto the shell**
- **Map to Surface**: curves = cells and holes, source = base surface, target = shell surface
- Frame: **Pipe** the mapped cell edges (radius = `member` / 2)
- Optional panels: **Boundary Surfaces** with each mapped cell plus its hole, so the hole is cut out

**5. Three pavilions.** Run the script with `--use` for each saved pavilion and screenshot each one
from the same named view.
