# Day 22 · Constraint-checked Floor Plans

A local LLM lays out a two-bedroom flat. Python checks the plan against the brief (areas, widths, doors,
windows, overlaps) and sends every problem back to the model to fix. This is the generate → check →
repair loop that most AI agents are built on. It runs on a laptop with Ollama (qwen2.5:7b), and nothing
leaves the machine.

![The plan that passes, round 4](media/final_plan.png)

Reel: [media/reel.mp4](media/reel.mp4) · GIF of the rounds: [media/plan_rounds.gif](media/plan_rounds.gif)

```
brief ─► LLM proposes a layout ─► Python sizes it ─► checker (shapely) ─┬─ 0 problems ─► done
              ▲                                                         │
              └──── the plan, an ASCII map of it, and the problems ◄────┘
```

## The brief

A 10 × 7 m flat (70 m²) with the street along one side:

| room | min area | min width | needs |
|---|---|---|---|
| living | 20 m² | 3.0 m | window |
| kitchen | 8 m² | 2.2 m | window, door to living |
| bed 1 | 12 m² | 2.8 m | window, door to hall |
| bed 2 | 9 m² | 2.6 m | window, door to hall |
| bath | 4 m² | 1.6 m | door to hall |
| hall | 4 m² | 1.1 m | door to living, front door on the street |

What the checker tests (`plan.py`):
- rooms stay inside the flat and don't overlap;
- rooms fill at least 95 % of the floor;
- each room meets its minimum area and minimum width;
- every required door has at least 0.9 m of shared wall;
- every room that needs a window has at least 1.2 m of outside wall;
- the hall touches the street for the front door.

Every problem comes back as a sentence with numbers and coordinates, for example: "bed2 is 2.5 m (x) ×
3.6 m (y) = 9.0 m², needs at least 12 m²: at this depth it needs 3.3 m along x." The problems are also
added up into a score, so rounds can be compared.

## Result

**One plan passes**: qwen2.5:7b, seed 0, round 4. The checker found 5 problems, then 3, then 2, then 0.
Round 3 was worse, so the next repair started again from round 2.

![The four rounds that improved](media/plan_rounds.gif)

The model's final layout put the living room and kitchen in the west column, the hall and bed 1 in the
middle, and bed 2 and the bath in the east. Its reasoning was "I will move the kitchen to share a column
with the living room, as they both need outside walls for windows." Python then set every width and depth
and swapped the bath and bed 2 within their column, so the bath sits on the street next to the hall.

Getting there took five versions. Every step that worked moved arithmetic from the model to Python:

| version | what the model writes | best result |
|---|---|---|
| 1. raw boxes | x, y, w, h per room | 7B: 15 problems; 14B: 13 (stopped, about 40 s a round) |
| 2. wall coordinates + zoning step | x0, x1, y0, y1 (shared walls reuse a number) | 7B: 12; 14B: 8 |
| 2b. one room per round, kept only if better | one room's walls | 7B: 10 after 30 rounds |
| 3. strips | columns with widths, rooms in each column with depths; Python scales them to fit | 7B: 3–7 across 4 seeds; 14B: 2 after 36 rounds |
| 4. strips + Python sizes them | the arrangement and rough sizes | 7B: 2–3; with 4 samples a round, 2 |
| 5. strips + Python sizes and orders rooms within columns | which rooms share a column | **7B seed 0: passes in round 4**; seed 1 stuck at 1 problem, seed 2 at 2 (15 rounds) |

So: **1 of 3 seeds passed in 15 rounds** with the final version. That's not reliable, and it's what a
7-billion-parameter model on a laptop can do with this brief.

`out/runs/` has every run, with JSON, SVG and PNG for each round. `out/trials/` has earlier prompt
versions and runs I stopped.

## What I learned

- **Same lesson as Day 21: the model decides, Python counts.** With raw coordinates, both models got the
  idea of the layout right (columns, the hall at the front door) and the arithmetic wrong. Rooms
  overlapped, left gaps, and had depths that didn't add up to the flat. Repairs made it worse, because
  fixing one number broke another.
- **Feedback has to be in the model's own terms.** "hall and bed2 share 0.0 m of wall" didn't help.
  "hall is in column 1, bed2 in column 3: not neighbours, so they can never share a wall" did. The same
  goes for "hall needs 4 doors but sits in column 1 of 5: put it in a middle column".
- **Say what was already tried.** Once Python sized the rooms, the model kept answering "increase the
  kitchen width". Telling it that a program had already tried every size, so it had to change the
  arrangement, changed its answers from "make it bigger" to "move the kitchen to the living room's column".
- **Start each repair from the best plan, not the last one.** Small models often make a plan worse. Going
  back to the best plan so far, and raising the temperature when the model repeats itself, stops the
  loop from drifting.
- **Picking the best of several answers didn't break the plateau.** With 4 samples a round, the 7B
  model still stopped at 2 problems, at four times the cost. What fixed it was taking room order off the model's plate.

## How it works

- `plan.py`: the brief, the checker (shapely), the score, and an ASCII map of a plan (one character per
  0.5 m) that goes into every repair prompt so the model can "see" its plan.
- `loop.py`: versions 1, 2 and 2b. Rooms come back as raw coordinates (`--format box|edges`), with
  `--mode focus` for one room per round.
- `strips.py`: versions 3 to 5. The model returns columns of rooms (Pydantic schema through Ollama's
  structured output).
  - `fit()` sizes a layout by coordinate descent on the checker's own score, with random jumps to get past
    trade-offs such as "a deeper hall reaches bed 1 but shrinks the living room".
  - `arrange()` also tries every order of rooms within each column.
  - The repair prompt explains each problem in terms of columns and positions.
- `render.py`: draws each round (PNG + SVG) and the GIF of the rounds that improved.
- `make_reel.py`: the reel.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt     # and Ollama with qwen2.5:7b
.venv/bin/python plan.py                                               # checker self-test
.venv/bin/python strips.py --sizing --order --seed 0 --rounds 15       # the run that passed
.venv/bin/python render.py out/runs/qwen2.5-7b_strips_sized_ordered_s0
.venv/bin/python make_reel.py                                          # media/reel.mp4 + cover
```

Ollama's seeds make a run repeatable on this machine, but not necessarily on another one.

## Reel

15 s, 1080 × 1920, in the style of a parametric floor-plan GIF:
- a white page with double-line walls;
- thin grey furniture, door swings and window lines;
- an x/y mark and a bold outlined caption.

Every room rectangle morphs from one round's plan to the next, with its furniture riding along:
1. all 11 raw-coordinate rounds, fast: rooms spill out of the flat, and overlaps are hatched;
2. then the strips run settling down;
3. then the passing plan.

Doors and windows are only drawn where the checker passes them, so they appear as the plan gets fixed.
Furniture is kept clear of every door swing: each room's set is tried against all four walls, and pieces
slide or mirror out of the way.

## Limits

- One seed out of three passed. The win is real but fragile; a bigger model or more rounds would help.
- Python now does a lot of the work. The model chooses which rooms share a column (and the number of
  columns); Python chooses sizes and the order within columns. Whether that still counts as "the AI
  designed it" is a fair question, and the honest answer is that it's a collaboration.
- Strips can't make every plan: no L-shaped rooms and no rooms that span two columns. The brief happens to
  have solutions of this kind (my hand-made test plan is one).
- The checker is a brief, not building regulations. There's no circulation width, daylight or furniture
  check. The furniture in the reel is decoration, placed by the reel script.
