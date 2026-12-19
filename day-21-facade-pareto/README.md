# Day 21 · Facade Optimiser (part 2 of 2)

Day 20's Galapagos run scored 361 facades on two things that pull against each other: daylight in the
room and summer heat on the glass. Today: plot the trade-off, keep only the designs that aren't beaten
on both, pick three for a client, and have a local LLM explain them in plain words, from inside
Grasshopper through Hops.

![Reel cover: Option B on the Pareto front, retro Rhino desktop](media/reel_cover.jpg)

Reel: [media/reel.mp4](media/reel.mp4)

```
Day 20 log (361 designs) ─► pareto.py ─► 48 on the front ─► 3 picks ─┐
                                                                     ▼
Grasshopper: Pareto reader (GhPython) ──lists──► Hops "Explain" ──► app.py (Flask)
                                                                     │ fact sheet in words (Python)
                                                                     ▼
                                             Ollama qwen2.5:7b ─► headlines, explanations,
                                                                  recommendation + checker
```

## Result

**48 of the 360 unique facades are on the Pareto front**: no other design has both more daylight
and less heat. The other 312 can be thrown away whatever the client prefers.

| | # | daylight (sky view) | summer heat | glass (WWR) | top / bottom row open |
|---|---|---|---|---|---|
| **A · shaded** (least heat on the front) | 42 | 1.44 % | 3,684 kWh | 28 % | 24 % / 33 % |
| **B · balanced** (Day 20's winner) | 55 | 2.11 % | 5,070 kWh | 45 % | 54 % / 36 % |
| **C · bright** (most daylight on the front) | 41 | 3.14 % | 8,181 kWh | 64 % | 59 % / 70 % |

Compared with B, A gives up 32 % of the light to save 27 % of the heat, and C gains 49 % light for
61 % more heat. **B is also the knee of the front** (the point furthest from the straight line between
the two ends), so the weighted-sum winner from Day 20 is the same design a "best compromise" reading of
the front picks. That isn't guaranteed: a weighted-sum optimum is always on the front, but it is the knee
only when the front bends where the weights point.

The three picks were replayed through the live Grasshopper definition (`out/frames.json`) and give the
same numbers as the log.

What the model said, from Grasshopper (`out/explanation_gh.md`):

> **Balanced light and cooling.** This facade covers nearly half of the wall, with more glass in the top
> row tucked under the balcony. It shades from high summer sun, offering nearly half as much daylight
> again compared to Option A but just over a third less summer heat than Option C.

The Check output reads `ok: no digits, sizes and rows match the fact sheet`.

![The Day 21 group on the Grasshopper canvas](media/canvas.png)

## How it works

- **`pareto.py`** reads `../day-20-facade-optimiser/out/evaluations.csv` (only the run's 361 rows),
  removes the one duplicate genome, finds the non-dominated set on (daylight ↑, heat ↓) and picks
  A = least heat, C = most daylight, B = best Day 20 fitness (asserted to be on the front) and the knee.
  Writes `out/pareto.json` and `out/replay.json`.
- **`gh/pareto_component.py`** (GhPython) reads `pareto.json` and draws the chart in the Rhino
  viewport next to the facade (dots, front polyline, circles on the picks). It also outputs the three
  picks as lists: names, daylight, heat, glass, top, bottom.
- **`app.py`** is a Hops server (Flask, port 6501) with one component, `/explain`. Inputs: the six lists.
  Outputs: Headlines, Explanations, Figures, Recommendation, Facts, Check.
- **`gh/add_to_canvas.py`** places the group "Day 21 · trade-offs" on the Day 20 canvas (note, Pareto
  reader, Hops component pointed at `/explain`, answer panels). `facade_tradeoffs.gh` is the saved result.

```bash
../day-09-sun-hours-advisor/.venv/bin/python pareto.py     # the front + picks
../day-15-llm-hops/.venv/bin/python app.py                  # Hops server on :6501 (needs Ollama + qwen2.5:7b)
../day-15-llm-hops/.venv/bin/python test_solve.py           # posts to /solve the way Hops does
../day-09-sun-hours-advisor/.venv/bin/python make_reel.py   # media/reel.mp4 + reel_cover.jpg
```

Then open `facade_tradeoffs.gh` in Grasshopper. Everything runs on the laptop; nothing is sent anywhere.

## Making a 7B model get the numbers right

The first version handed the model the numbers and asked for an explanation. It invented percentages
that appear nowhere in the data (−36 %, +82 %), called 49 % more daylight "twice as much", put B's glass
in the bottom row, and sold A's 3,680 kWh total as a saving. A client would believe all of it. So the
model doesn't get to do any maths:

1. **Python writes the fact sheet.** Every comparison is computed and turned into words before the
   model sees it: "about a third less daylight", "nearly two thirds more summer heat", "half as much
   daylight again". A and C are compared with B; B gets its own "middle option" line comparing it with both.
2. **No digits in the prose.** Structured output (Pydantic schema via Ollama `format=`) asks for one
   headline and 2–3 sentences per option, in words only. The exact figures come out of a separate
   **Figures** output, computed in Python, so they can't be wrong.
3. **A checker reads the answer.** Any digit, any size word ("a third", "half", "double") that isn't on
   that option's own fact line, or glass placed in the wrong row fails the check. A failed answer is
   retried with the next seed at temperature 0, up to 4 times. The result of the check is an output,
   so it's visible on the canvas.

The model still chooses the words and the recommendation. It just can't state a fact that isn't on the sheet.

## What broke (and the fix)

- **Hops 500, `KeyError: '{0}'`.** Grasshopper sends a script component's list on branch `{0;0}`, and
  `ghhops_server` only looks at `{0}`. Flattening on the canvas didn't help. Fixed server-side: a small
  patch merges whatever branches arrive into `{0}` for list inputs.
- **Hops answered from its cache.** After the prompt changed, the component kept returning the old
  answer. Hops caches in memory and on the server; both switches are private fields, so
  `add_to_canvas.py` turns them off by reflection.
- **B copied A's sentence.** With one shared comparison line, the middle option borrowed A's wording.
  Fixed by giving B its own line.
- **Rhino text curves** for the chart labels came out huge and mirrored in the XZ plane, so the labels
  output is hidden. The reel and `media/canvas.png` carry the labels instead.
- **No window screenshot** of Grasshopper on macOS, so `media/canvas.png` is rendered by Grasshopper
  itself (`GH_Canvas.GenerateHiResImageTile`).
- **The Day 20 log kept growing.** Re-solving the canvas with logging on appended copies of the bright
  design to `evaluations.csv`. They were removed, and `pareto.py` now reads only the run's time window.

`../day-20-facade-optimiser/gh/dump_designs.py` now takes `DESIGNS_IN` / `DUMP_OUT` from the caller, so
Day 21 could replay its picks through it; its default behaviour is unchanged.

## Reel

21 s, 1080 × 1920, the same retro desktop as Day 20 (the script imports Day 20's `make_reel.py` for
the windows, Notes pane and viewport):

1. "361 facades. Which one would you build?" The facade flicks through the log while the dots appear.
2. "Plot both scores. 48 survive." The rest turn grey and the front draws in.
3. Options A, B and C, each with the model's headline, its facade and its circle on the curve.
4. "Then a local AI explains it to a client." The Grasshopper answer types out with the green check.
5. "It got the maths wrong. So no numbers allowed." Real wrong sentences from earlier runs, struck
   through next to the fact sheet.
6. "A, B or C? Which would you build?" over the Grasshopper canvas.

## Limits

- The front is only as good as the search: 361 designs from one 10-generation run aimed at one weighted
  fitness, so the ends of the front (A and C) are less explored than the middle. A dedicated
  multi-objective run (Wallacei, NSGA-II) would fill it in.
- Same proxies as Day 20: sky view for daylight, clear-sky summer gain on the glass for heat.
- The checker catches wrong numbers, sizes and rows. It doesn't catch a vague or unhelpful sentence,
  and the recommendation is the model's opinion.
- One model (qwen2.5:7b) at temperature 0; a different model needs the checker more, not less.
