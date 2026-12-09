# Day 16 · Text → Massing (Hops)

Type a sentence like *"mid-rise, stepped terraces facing south, central courtyard"*. A Grasshopper component returns a massing.

A local LLM (Ollama, `qwen2.5:7b`) only **chooses numbers** from a small, bounded schema. Plain Python then **builds the geometry** from those numbers. The model never writes geometry.

| description | what came back |
|---|---|
| mid-rise, stepped terraces facing south, central courtyard | courtyard · 5 floors · 40 × 20 m · terraces of 2 m every floor on the south side · 2 056 m² |
| slender residential tower on a corner plot | tower · 20 floors · 20 × 18 m · 64 m tall · 7 200 m² |
| long low bar, three storeys, facing the sea to the west | bar · 3 floors · 60 × 14 m · faces W · 2 520 m² |

### One sentence, edited a word at a time

[![Reel: one sentence edited a word at a time; each edit morphs the building](media/reel_edits_cover.jpg)](media/reel_edits.mp4)

*[media/reel_edits.mp4](media/reel_edits.mp4): every step is a real call to the model (`export_edits.py`).*

| edit | sentence | what came back |
|---|---|---|
| – | a long bar, 3 storeys, facing south | bar · 3 floors · 60 × 14 m |
| south → west | a long bar, 3 storeys, facing **west** | the same bar, turned 90° |
| 3 → 9 | a long bar, **9** storeys, facing west | 9 floors |
| long bar → courtyard block | a **courtyard block**, 9 storeys, facing west | courtyard ring · 100 × 80 m |
| + stepped | a **stepped** courtyard block, 9 storeys, facing west | terraces stepping down to the west · 100 × 50 m |
| → slender tower | a **slender tower, 30 storeys** | first prompt (v1): 16 floors, 25 × 25 m ✗ · now: 30 floors, 20 × 18 m ✓ |

The last row is the one honest failure in the reel. With "facing west" still in the sentence, the current prompt got every edit right. Dropping the direction and asking the **first** system prompt (v1) for "a slender tower, 30 storeys" returns 16 floors at 25 × 25 m: it ignores both words that matter. The reel labels that answer as the first prompt's, not today's.

The edit chain turned up one more rule: the model set "steps on all sides" for plain *stepped*, which on a courtyard eats the ring from the outside until it disappears after 7 floors. `guard()` now has the matching other half of its ziggurat rule: *stepped* or *terraced* without ziggurat / wedding cake / pyramid means terraces on the facing side only. The ten-prompt score is unchanged at 10 / 10.

### Three descriptions side by side

[![Reel: three descriptions typed out, each massing grows floor by floor, then the line drawing turns into a render](media/reel_cover.jpg)](media/reel.mp4)

*[media/reel.mp4](media/reel.mp4): each description types out, the model answers with numbers, the massing grows floor by floor, and the camera pulls back as the line drawing turns into a render.*

![The Grasshopper definition: three description panels, three Hops components, Params and Notes panels, each massing moved along X and previewed in its colour](media/canvas.png)

[`text_to_massing.gh`](text_to_massing.gh): three description panels feed three copies of the same Hops component. Notes 2 shows the guard at work: *setbacks removed (not asked for)* and *slender: 30x18→20x18*.

## How it works

```
description ──► Ollama (format = JSON schema, temperature 0) ──► clamp() ──► guard() ──► floors() ──► Breps
               the LLM picks 11 values                      bounds      keyword checks  rules        Hops
```

### The schema

The model has to fill this in. `reason` comes first so the model writes its reasoning before the numbers.

| field | range | meaning |
|---|---|---|
| `reason` | text | under 25 words: how the words map to the numbers |
| `shape` | bar · L · U · courtyard · tower | built from axis-aligned rectangles |
| `floors` | 1–40 | floors are 3.2 m |
| `length_m`, `width_m` | 10–120, 8–120 | footprint size |
| `wing_depth_m` | 8–20 | wing thickness for L, U and courtyard |
| `courtyard_ratio` | 0–0.6 | open area as a share of the footprint; ring thickness is solved from `(L−2t)(W−2t) = r·L·W` |
| `facing` | N · S · E · W | main façade; U and L open towards it; terraces step down towards it |
| `setback_every`, `setback_m` | 0–10, 0–8 | every N floors the plate retreats by S metres |
| `setback_all_sides` | bool | true = ziggurat / wedding cake; false = terraces on the facing side |

### Finding 1: `format=` checks the shape of the answer, not its range

Ollama's structured output enforced the JSON keys and the `Literal` choices every time. It **ignored `ge` / `le` bounds**. For example, "small two-storey house" came back with `width_m: 5` and `wing_depth_m: 3`, which pydantic then rejected. `clamp()` pulls out-of-range numbers back inside the bounds and reports which ones it moved. The Hops **Notes** output shows those moves.

### Finding 2: each prompt fix traded one error for another

I wrote ten descriptions and, by hand, what a sensible answer looks like for each (`score.py`). Then I iterated on the system prompt:

| version | score | what went wrong |
|---|---|---|
| **v1**: anchors ("mid-rise 4–8", "slender ≈ 25 × 25") | 5 / 10 | ignored "7 floors" and "12 floors"; Barcelona block came back as a 60 × 60 *bar*; slender tower 35 × 28; ziggurat with no all-sides steps |
| **v2**: "use EXACTLY the stated floors", "perimeter block = courtyard", slender ≤ 20 × 18 | 5 / 10 | fixed every v1 error, then **added setbacks nobody asked for** (Barcelona block, school, 40-storey skyscraper); wedding cake became a bar |
| **v3**: v2 plus "Do NOT add features the description does not ask for" | 7 / 10 | slender tower still 30 × 18 with steps; Barcelona block a bar again; skyscraper still stepped |
| **v3 + guard()** | 10 / 10 | see below |

Each rule I added fixed its own case and loosened another one. A 7B model holds about this many rules at once.

### Finding 3: the last 30% is code, not prompt

`guard()` is a few lines of keyword checks that run after the LLM. They only override what the text contradicts:

- no step / terrace / ziggurat / wedding-cake / pyramid word → remove setbacks
- ziggurat / wedding cake / pyramid → steps on all sides; plain *stepped* / *terraces* → facing side only
- courtyard / perimeter block / cloister → shape `courtyard`
- "slender" with a side over 22 m → 20 × 18

**An honest caveat:** I wrote `guard()` after seeing the v3 failures, so its 10 / 10 is fitted to these ten prompts. It's a safety net for the failures I saw, not proof that the system generalises. New wording ("terraced", "set back", "tiered") would get past it until someone adds those words.

### All ten (v3 + guard)

| # | description | shape | floors | footprint | facing | setbacks | GFA m² | guard changed |
|---|---|---|---|---|---|---|---|---|
| 1 | mid-rise, stepped terraces facing south, central courtyard | courtyard 0.3 | 5 | 40 × 20 | S | 2 m every floor | 2 056 | – |
| 2 | slender residential tower on a corner plot | tower | 20 | 20 × 18 | N | – | 7 200 | removed setbacks, 30 × 18 → 20 × 18 |
| 3 | long low bar, three storeys, facing the sea to the west | bar | 3 | 60 × 14 | W | – | 2 520 | – |
| 4 | Barcelona perimeter block, 7 floors | courtyard 0.3 | 7 | 110 × 110 | S | – | 59 290 | bar → courtyard |
| 5 | U-shaped school around a playground that opens to the east | U | 5 | 60 × 30 | E | – | 5 760 | – |
| 6 | ziggurat office building, 12 floors | tower | 12* | 30 × 30 | S | 2 m all sides | 2 716 | – |
| 7 | small two-storey house | bar | 2 | 12 × 9 | S | – | 216 | – |
| 8 | L-shaped housing wrapping a garden to the north | L | 3 | 40 × 25 | N | – | 1 846 | – |
| 9 | 40-storey skyscraper | tower | 40 | 30 × 30 | S | – | 36 000 | removed setbacks |
| 10 | a building like a wedding cake | tower | 16* | 30 × 30 | S | 2 m all sides | 2 716 | – |

\* Asked for 12 and 16; the geometry stops at 7. See below.

Each answer takes 5–8 s on an M-series Mac. Raw outputs: `media/tests_v1.json`, `tests_v2.json`, `tests_v3.json`; scores in `media/scores.json`.

## What it gets wrong

- **Steps can run out of building.** 2 m on every side of a 30 m plate leaves less than 2 m after 7 floors, so the ziggurat and the wedding cake stop at 7 floors although the schema says 12 and 16. The model doesn't know the geometry; the geometry doesn't push back on the model.
- **Terraces step from the facing side only.** There are no stepped corners and no rotated or curved plans: everything is axis-aligned rectangles.
- **Thick courtyard wings.** A 110 × 110 block at ratio 0.3 gives 25 m deep wings, where Eixample housing is nearer 20 m.
- **Run-to-run variation.** At temperature 0 it is mostly stable, but small changes to the system prompt move numbers a lot (the slender tower went 35 × 28 → 30 × 20 → 30 × 18).

## Run it

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
ollama pull qwen2.5:7b
.venv/bin/python app.py                       # Hops server on http://127.0.0.1:6501/massing
```

In Grasshopper, add a **Hops** component and point it at `http://127.0.0.1:6501/massing`. Connect a panel to **Description**; the outputs are **Massing** (Breps), **Params**, **Reason**, **Notes**, **GFA** and **Height**. Set **Guard** to false to see the raw LLM answer.

```bash
.venv/bin/python massing.py "ziggurat office building, 12 floors"   # one description, no Rhino
.venv/bin/python run_prompts.py v3 && .venv/bin/python score.py      # the ten-prompt test
.venv/bin/python export_scene.py                                       # three massings → media/scene.json
```

`rhino_frames.py` runs inside Rhino 8 and turns `scene.json` into reel frames (line drawing while the massings grow, Rendered mode for the pull-back). `make_reel.py` types the descriptions over them and writes `media/reel.mp4`.

For the word-swap reel: `export_edits.py` → `media/edits.json`; `rhino_edits.py` (in Rhino: `start()`) renders the morphs from Rhino's Idle event, one frame per tick, so a long Rendered-mode run doesn't hit the MCP timeout; `make_edits_reel.py` adds the typing, the selection highlight and the badges.

## Learnings

- Give the LLM a **small, bounded schema** and keep geometry in code. Every number it picks is easy to inspect, clamp and test.
- **Structured output checks the format, not the values.** Validate ranges yourself.
- Write the expected answers down **before** tuning the prompt. Without `score.py`, v2 would have looked like progress.
- Prompt rules interfere with each other. When a rule is plain keyword logic, write it as code.
