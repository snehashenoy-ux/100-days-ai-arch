# Day 14 · Floor Plan → Rhino (part 2 of 2)

Day 13 turned a 1924 scan into 152 wall vectors. Today those go into a **DXF in real feet** that opens in Rhino, with **76 rooms** found and labelled.

The plan was to OCR the room names and have an LLM tidy them up. The OCR couldn't read them, so the LLM had to guess the room types from geometry alone. It lost to a five-line size rule.

![rhino](out/rhino.png)

*In Rhino 8: walls and piers extruded to 9 ft, each room's floor coloured by the LLM's label (living = pink, bed = blue, hall = yellow, closet/corridor = grey). The big grey rooms on the east side are living rooms the LLM called "corridor".*

**Reel:** [`media/reel.mp4`](media/reel.mp4) (8.8 s). Plan → walls rise as the camera tilts into a shaded axonometric → Cycles render.

## Pipeline

```
walls.json (Day 13) ─► scale to feet ─► rooms (watershed) ─► LLM labels ─► gaylord.dxf ─► Rhino
                                              ▲
                          OCR ✗ (text is ~4 px tall)
```

1. **Scale.** The bottom dimension line runs from x = 63 to 925.5 px and is labelled 148'-11", which gives **0.173 ft/px** (2.07 in per pixel). As a check, the 51'-6" dimension at the top should then be 298 px; it measures 297 px. A wall comes out at about 8 in thick and a door at about 3 ft.
2. **OCR** ([`ocr.py`](ocr.py)). I ran easyocr on the plan upscaled 5× and sharpened. It reads the title block ("TFPICAL FLOOR PLAN, GAYLORD", "Walker and Eizen") and nothing else. The room names are about 4 px tall, and even upscaled they're a blur.
3. **Rooms** ([`rooms.py`](rooms.py)). Room boundaries are the Day 13 walls, plus the thin straight lines in the scan (the partitions Day 13 dropped), plus the building outline. The outline stops rooms leaking out through windows. Then a **watershed on the distance to the nearest boundary**: any spot more than 9 px (1.5 ft) from a boundary seeds a room. A doorway is about 17 px wide, so its middle is less than 9 px from the jambs and it never seeds. That's how the rooms get split at the doors. Each room records its area, width × length, façade length and the rooms it opens into.
4. **Labels** ([`label_rooms.py`](label_rooms.py)). qwen2.5:14b runs on Ollama with a pydantic schema at temperature 0. It gets one call per room, with that room's facts and its neighbours' facts. I hand-labelled all 76 rooms from the scan ([`truth.json`](truth.json)) to score it.
5. **DXF** ([`export_dxf.py`](export_dxf.py)). ezdxf, units set to feet, origin at the building's bottom-left corner.
6. **Rhino.** I imported it through the Rhino MCP, extruded the walls and piers to 9 ft, and made a coloured floor surface for each room. Saved as [`out/gaylord.3dm`](out/gaylord.3dm).

![dxf](out/dxf_preview.png)

| Layer | What's on it |
|---|---|
| `A-WALL` | Walls as closed outlines, true thickness (≈ 8 in) |
| `A-WALL-CNTR` | Wall centrelines from Day 13 |
| `A-COLS` | 102 piers |
| `A-OUTLINE` | Building footprint |
| `A-AREA` | 76 room boundaries |
| `A-AREA-IDEN` | Room type (from the LLM) and area in sq ft |

## Labelling result

![labels](out/labels.png)

Of the 73 scored rooms (shafts and terraces excluded), the **LLM got 25 right (34%)**. A **size-only rule got 36 (49%)**: CORRIDOR over 800 sq ft, LIVING over 150, KITCHEN over 80 if narrow, BATH over 30, otherwise CLOSET.

| | Living | Bed | Kitchen | Dining | Bath | Closet | Hall | Stair | Corridor |
|---|---|---|---|---|---|---|---|---|---|
| LLM | 9/14 | 1/6 | 0/8 | 0/4 | 0/9 | 12/13 | 2/14 | 0/3 | 1/1 |
| Size rule | 14/14 | 0/6 | 5/8 | 0/4 | 8/9 | 8/13 | 0/14 | 0/3 | 1/1 |

The first version sent all 76 rooms in one prompt and scored 14%. The model stopped looking up ids and gave the same three reasons over and over ("Small size with a facade" for a 324 sq ft room). One call per room fixed that and brought it to 34%.

## Run

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python rooms.py ../day-13-floor-plan-vectoriser/out/walls.json --out out/
.venv/bin/python label_rooms.py out/rooms.json --model qwen2.5:14b    # ~4.5 min on an M-series Mac
.venv/bin/python export_dxf.py out/rooms.json --out out/gaylord.dxf
.venv/bin/python ocr.py ../day-13-floor-plan-vectoriser/plans/gaylord_apartments.png   # optional, shows the OCR failing
.venv/bin/python figures.py
```

In Rhino: set the document to **feet**, then `Import` → `out/gaylord.dxf`. Rhino 8's DXF importer ignores the file's `$INSUNITS` and reads it as millimetres, so the model arrives 304.8× too small. Either choose feet in the import options or `Scale` by 304.8 about the origin. After that, the outline measures 149.18 × 135.71 ft.

Reel (Rhino 8 open with `out/gaylord.3dm`): run [`rhino_frames.py`](rhino_frames.py) inside Rhino to capture `frames/`, then

```bash
../day-13-floor-plan-vectoriser/.venv/bin/python make_reel.py frames/ --out media/reel.mp4
```

## What it gets wrong

- **Room names aren't read at all.** The text needed to separate a hall from a closet, or a bed room from a living room, is in the scan, just too small. A better scan, or a vision model on crops, is the real fix.
- **The LLM over-thinks the neighbours.** Five living rooms became "CORRIDOR" because they open off the corridor. Baths and kitchens became closets or living rooms. It does pick out closets (12 of 13).
- **The size rule wins only because it encodes what I already knew** about 1920s apartment sizes. It can't tell a bed room from a living room (both about 180–300 sq ft on the façade) or a hall from a closet. Nothing in the geometry can.
- **Some rooms are merged.** Open-plan living room + dining alcove + kitchen comes out as one room in a few apartments, so its label covers all three.
- **Rhino read the DXF as millimetres** even though it says feet (see Run).
- **The scale rests on one dimension string.** It cross-checks to 0.3% against the second one, but the scan itself could be slightly stretched.

## Files

| File | What it is |
|---|---|
| `rooms.py` | Scale + watershed rooms → `out/rooms.json` |
| `label_rooms.py` | LLM and size-rule labels, scored against `truth.json` |
| `export_dxf.py` | → `out/gaylord.dxf` |
| `ocr.py` | The OCR attempt → `out/ocr.json`, `out/ocr.png` |
| `figures.py` | `out/dxf_preview.png`, `out/labels.png`, `out/ocr.png` |
| `truth.json` | My hand labels for all 76 rooms |
| `out/gaylord.3dm` | The Rhino model (walls, piers, coloured rooms, 2D layers) |
| `rhino_frames.py` | Runs inside Rhino: axonometric camera path, wall growth, Shaded/Technical captures, Cycles render |
| `make_reel.py` | `frames/` → `media/reel.mp4` |

## Learnings

- **An LLM can't label rooms from geometry it was never trained to read.** When the signal (the text) is missing, a well-chosen rule beats it.
- **Batching a big table into one prompt makes a 14B model lazy.** One room per call, with only its local context, more than doubled accuracy.
- **Watershed beats connected components for rooms.** Components leak through every missing wall. Watershed splits at the narrow necks, which are the doors.
- **Ground truth is the work.** Hand-labelling 76 rooms took longer than writing the labeller, and it's the only reason I know the LLM was wrong.
