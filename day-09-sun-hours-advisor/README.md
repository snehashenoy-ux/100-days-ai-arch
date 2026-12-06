# Day 09 · Sun Hours + AI Advisor

Direct sun hours on a Barcelona Eixample block, read by a local LLM (Ollama, `qwen2.5:14b`), which
suggests 3 height changes. Python checks each suggestion, applies the best one that passes, runs the
analysis again and logs the before/after. The logged pairs become training data on Day 11.

![Before / after](media/before_after.png)

Reel: [media/reel.mp4](media/reel.mp4)

```
4 height sliders ──► block + 8 neighbours ──► sun hours (21 March) ──► summary JSON ──► LLM ──► checks ──► apply #1 ──► rerun ──► log
```

## Run

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python run.py                                   # analysis only, all wings 27 m
.venv/bin/python run.py --h 27 27 27 27 --ask             # + advice (heights are N E S W)
.venv/bin/python run.py --ask --apply                     # + apply the top passing suggestion, rerun, log
.venv/bin/python run.py --ask --apply --grid 1 --image    # final card → media/before_after.png
.venv/bin/python run.py --pairs 12                        # 12 random massings → data/advisor_pairs.jsonl
.venv/bin/python run.py --3dm                             # out/massing.3dm with coloured sun-hours mesh
```

Needs Ollama running with `qwen2.5:14b`. One round takes about a minute (most of it is the LLM).

## How it works

- **Massing** (`massing.py`): one Cerdà block, 113.3 m with chamfered corners, a 20 m deep ring and an open
  courtyard, plus the 8 neighbouring blocks across 20 m streets at 21 m. The ring is split into 4 wings, and each
  wing's height (`h_north`, `h_east`, `h_south`, `h_west`, 6–30 m) is a slider. Chamfer and depth are approximate.
- **Sun hours** (`sun.py`): the same method as Ladybug's *LB Direct Sun Hours*. Sun positions come from
  `ladybug-core` for Barcelona on 21 March, 08:00–18:00, every 15 min. From each analysis cell (courtyard
  ground and the 4 inner facades, 2 m grid or 1 m for the final image) a ray is cast to the sun. If no
  triangle blocks it, the cell gets 15 min of sun. No EPW is needed: direct sun hours only use the sun's
  position, not the weather.
- **Summary** (`advisor.py`): thousands of cells become a small JSON: % of courtyard with ≥2 h, mean hours,
  and per wing the mean, min and ground/middle/top floor means. The 2 h on 21 March figure is a common rule
  of thumb (BRE-style), **not a Spanish code requirement**. The JSON says so too.
- **LLM**: plain `urllib` to Ollama with a JSON schema, temperature 0. The schema only allows the 4 sliders.
- **Checks**: each suggestion must
  - name a real slider and stay within 6–30 m,
  - actually change the height,
  - quote at least one number that's really in the data, and use no invented numbers,
  - suggest nothing except a height change (no trees, green roofs, rotation),
  - **not raise a wing.** A taller wing only adds shade, so it can never add direct sun.
- **Test**: the top passing suggestion is applied, the analysis reruns, and the pair is logged with
  `helped` / `no effect` / `hurt`, plus the floor area it costs (footprint × whole 3 m floors).

## Results

At all wings 27 m, 69% of the courtyard gets ≥2 h. The AI's #1: drop the south wing to 6 m. Tested:
**69% → 93%**, but it costs **12,312 m²**, a quarter of the block's floor area. The AI was told to remove
as little as possible and still reached for the biggest cut.

12 logged pairs (`data/advisor_pairs.jsonl`, 1 at 27 m + 11 random massings):

| | |
|---|---|
| suggestions that pass the checks | 31 / 36 |
| applied suggestion helped | 8 / 12 |
| no effect | 1 (lowering an already low east wing) |
| **hurt** | **3** |

## What broke

Three times the #1 suggestion was to **raise** the south wing, for example "Increase h_south to 24 m:
the south inner facade receives 0.0 mean sun hours". The model read "this wing gets no sun" as "this wing needs
to be taller". But that facade faces north, so on 21 March it gets no direct sun at any height. Making the
wing taller only throws more shadow into the courtyard. Tested, each one made things worse (e.g. 87% → 73%).

All 3 passed my first checks: the numbers it quoted were real. **Checking that a number is real
doesn't check the reasoning.** The fix is a physics rule in Python (a taller wing can't add direct sun).
With it, all 3 are caught, and the checks now pass 31 of 36 suggestions. Each row in
`advisor_pairs.jsonl` keeps both `checks_v1` (what the run saw) and `checks` (with the physics rule),
which makes the bad pairs useful on Day 11.

Other things to know:
- It almost always picks `h_south`, which is right for the courtyard, but it never trades sun against floor area.
- The courtyard % moves in steps (73.0, 78.4, 86.6…) because at 2 m grid the courtyard is mostly shaded by
  the south wing alone.

### Reel

```bash
.venv/bin/python make_reel.py            # 1 m grid, ~5 min
.venv/bin/python make_reel.py --grid 2   # quick draft
```

Makes `media/reel.mp4` (1080×1920, 17 s) and `reel_cover.jpg`, in the same template as the Day 08 reel.
It shows the sun sweeping 08:00 → 18:00, the AI's suggestions with each check result, the south wing
dropping 27 → 6 m while the sun study re-runs, and the courtyard result.

## Grasshopper

`sun_advisor.gh` is the same pipeline in Rhino 8 with Ladybug 1.10. To rebuild it, open Grasshopper and run
`execfile("gh/build_definition.py")` in Rhino's Python. It wires:

```
4 height sliders → Eixample massing (gh/massing_component.py) ─┐
LB Construct Location + LB Analysis Period → LB SunPath ───────┴→ LB Direct Sun Hours → AI advisor
```

- **AI advisor** (`gh/advisor_component.py`, IronPython) groups the flat LB points by position
  (ground = courtyard, otherwise the wing's 45° wedge). It sends them to `gh_bridge.py`, which runs `advisor.py`
  in the project's `.venv`, so Grasshopper and `run.py` give the same answers.
- **ask** calls the LLM. Grasshopper waits about a minute. **apply** moves the slider of the top suggestion that
  passed the checks. **log** appends each answer to `data/advisor_pairs.jsonl`.
- **Checked:** with all wings at 27 m and a 2 m grid, Grasshopper gives 67.6% courtyard ≥ 2 h, the same as the
  Python engine. On the same data the advisor's top passing suggestion is again h_south → 6 m.
- **Broke on the way:** LB returns one flat list, not a tree per surface. Points arrive as GH document ids,
  so they have to be coerced with `ghdoc`. The subprocess inherited Rhino's `PYTHONHOME` and crashed,
  so the component clears it.

`out/massing.3dm` (from `--3dm`) has the block, the context and the coloured sun-hours mesh on separate layers.

## Limits

- Direct sun only, on one day. No diffuse light, no reflections, no daylight factor.
- Simplified Eixample geometry: flat roofs, no balconies or interior patios, all neighbours at 21 m.
- The 2 h threshold is a rule of thumb, not Barcelona's regulations.
