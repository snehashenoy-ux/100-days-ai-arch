# Day 06 · Prompt-to-Pavilion

Type a sentence and get a pavilion. A local LLM (Ollama, `qwen2.5:14b`) turns a description into
numbers, and Grasshopper turns those numbers into a Voronoi gridshell.

![Reading pavilion](media/reading_pavilion.jpg)

[▶ Build video](media/build_steps.mp4): footprint → Voronoi → arches → shell → wrap → frame, then the two other prompts.

| porous canopy | heavy shelter |
|---|---|
| ![](media/porous_canopy.png) | ![](media/heavy_shelter.png) |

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
| a light, porous canopy for a plaza | 30×20 | 6 | 150 | 0.9 | 0.0 | 0.05 |
| a heavy, sheltering pavilion for a rainy climate | 15×12 | 6 | 40 | 0.3 | 0.2 | 0.2 |
| a playful, tall reading pavilion for a children's park | 15×12 | 7 | 90 | 0.6 | 0.3 | 0.1 |

**What broke:** Ollama's structured output enforces the JSON *shape* but not min/max limits.
The first run returned `opening: 80` (meaning 80%) and `member: 2`. The fix has three parts:
write the ranges into the prompt, send validation errors back to the model for a retry, and clamp
the values into range as a last resort.

## Grasshopper wiring (Rhino 8)

Open [`grasshopper/prompt_to_pavilion.gh`](grasshopper/prompt_to_pavilion.gh). The File Path component
must point at this folder's `params.json`, with Synchronise on.

1. **Read**: File Path → Python 3 Script ([`read_params.py`](grasshopper/read_params.py)) → one output per parameter
2. **Flat pattern**: Rectangle (`span` × `depth`) → Populate 2D (`cells`, `seed`) → Voronoi
3. **Holes**: Area (centroids) → Scale each cell by `opening`
4. **Shell**:
   - x positions `0, span/2, span`
   - arc heights `end, height, end`, where `end = height·(1 − 0.9·curvature)`
   - 3 × Construct Point → Arc 3Pt → **Rebuild Curve** (degree 3) → Loft
5. **Flat source**: Line from point A to point C (same 3 x positions) → Loft. Its U/V directions match the shell.
6. **Wrap**: Map to Surface (S = flat source, T = shell), once for the cells and once for the holes
7. **Physical**: Pipe the cells (radius `member/2`); Merge(grafted cells, grafted holes) → Loft → ring panels

Fixes that were needed:
- The **Rebuild Curve** step. Without it, the loft makes a 2-face polysurface, and Map to Surface only accepts a single surface.
- The **lofted flat source** instead of Boundary Surfaces. With Boundary Surfaces, the source and target U/V directions can disagree, which rotates the pattern.
