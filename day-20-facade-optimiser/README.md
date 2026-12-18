# Day 20 · Facade Optimiser (part 1 of 2)

Twelve window openings on a Barcelona south facade, set by a genetic algorithm (Galapagos) to get
the most daylight into the room for the least summer heat on the glass. Everything is Grasshopper +
Ladybug in Rhino 8, scored live on each design.

![Reel cover: the evolved facade in a Rhino-style viewport above the Galapagos editor](media/reel_cover.jpg)

Reel: [media/reel.mp4](media/reel.mp4)

```
12 aperture sliders ─┬─► Facade ──glazing, shading──► Summer solar gain ──heat kWh──┐
                     │          ──floor, room──────► LB View Percent (sky view) ────┤
                     └──────────────────────────────────────────────► Score + log ◄─┘
                                                                        │ fitness
                     Galapagos (genome = 12 sliders, maximise) ◄────────┘
```

## Result

Galapagos ran **10 generations, 361 facades** (population 30, initial boost ×2, ~0.3 s per design).
Compared with the starting facade (every window 45 % open):

| | start | evolved | |
|---|---|---|---|
| daylight: mean sky view on the floor | 2.14 % | 2.11 % | −1.2 % |
| summer heat on the glass (Jun–Sep, clear sky) | 5,449 kWh | 5,070 kWh | **−7.0 %** |
| fitness | 0.0102 | 0.0251 | |
| glass area (window-to-wall) | 45 % | 45 % | same |

Same amount of glass, but **moved up, under the balcony**: top row 54 % open on average, bottom row 36 %.
The 0.8 m balcony shades the top row from the high summer sun, so glass there costs about half the heat
for most of the daylight.

**The winner was in generation 0.** It was design #55 of 361, one of the 60 random starting facades,
and 9 more generations never beat it. Evolution still did its job on the population: the mean fitness
of each generation rose **+52 %** (0.0092 → 0.0140), so the population converged towards the region
the lucky guess had already found. With only 12 genes and a smooth problem, a wide random start is
already a decent search.

![Galapagos after the run](media/captures/galapagos_solvers.jpg)

The editor's own Species Record ([capture](media/captures/galapagos_record.jpg)) agrees: the winner is
`Genome[0]` of its first generation, genes `[11% · 81% · 55% …]` (= 0.14, 0.70, 0.49 … as a share of each slider's range).

`out/evaluations.csv` has every design (12 apertures, daylight, heat, fitness). 48 of the 361 are on the
daylight/heat Pareto front, which is Day 21's material.

## Sanity check (before optimising)

| case | daylight (sky view) | summer heat |
|---|---|---|
| all windows 5 % | 0.19 % | 624 kWh |
| all 45 % | 2.14 % | 5,449 kWh |
| all 85 % | 3.95 % | 10,462 kWh |
| bottom row 85 %, top 5 % | 2.54 % | 7,391 kWh |
| top row 85 %, bottom 5 % | 1.60 % | 3,695 kWh |

Both objectives rise with glass area, so the trade-off is real. And position matters: the same glass
on the top row takes half the heat. Without that, the "optimum" would just be a window-to-wall ratio.
The all-85 % values are the normalisation in the fitness.

## How it works

- **Facade** (`gh/facade_component.py`): a 12 × 3.5 m first-floor south facade, 6 × 2 panels. Each
  panel's opening is a centred rectangle covering `aperture` × the panel (0.05–0.85): those 12 numbers
  are the genes. Context: a 0.8 m balcony over the facade and a 21 m building across a 20 m street
  (Eixample section). Room 6 m deep.
- **Daylight** (`LB View Percent`, sky view): from a 0.5 m grid on the floor, offset 0.8 m (work plane),
  the cosine-weighted share of the sky visible through the openings, past the room, balcony and the
  building opposite. Mean over the floor. A fast stand-in for daylight factor, **not** a Radiance daylight
  simulation.
- **Heat** (`gh/solar_gain_component.py`): summer (June–September) solar energy falling on the glass,
  in kWh. Ladybug sun positions for Barcelona (21st of each month, hourly, weighted by days in the month),
  Ladybug's ASHRAE clear sky for direct and diffuse radiation, and ray casting against the balcony and
  the building opposite, the same method as `LB Incident Radiation`: direct = DNI × cos θ if the sun is
  visible, diffuse = DHI × visible share of the 145 Tregenza patches, ground = 0.2 × GHI × 0.5.
- **Score + log** (`gh/score_component.py`): `fitness = w·daylight/3.949 − (1−w)·heat/10462`, with
  w = 0.5. Galapagos maximises it. Every evaluation is appended to `out/evaluations.csv`.
- **Build**: open Grasshopper and run `execfile("gh/build_definition.py")` in Rhino's Python. It places
  and wires everything, including Galapagos, and saves `facade_optimiser.gh`. `facade.gh` is the copy
  the run was done in.

## What broke (and the fix)

- **No Radiance.** `LB Cumulative Sky Matrix` needs Radiance (`gendaymtx`), which isn't installed on this
  Mac. Instead of installing it, the heat score does what `LB Incident Radiation` does with a sky matrix,
  directly from ladybug-core (sun path + clear sky + ray casting). That also removed the need for an EPW.
- **Galapagos isn't a component.** It has no input parameters to wire from code. Its genome is a list of
  slider ids (`Inputs`) and its fitness is one output-parameter id (`Output`), so the build script sets those.
- **Geometry arrived as ids.** GhPython inputs without a type hint come in as Grasshopper document ids,
  not Breps (the same thing happened on Day 9). The heat component coerces them in `ghdoc`.
- **The first "run" logged nothing.** The log held only the starting design, so the run was restarted
  from the Galapagos editor and watched until the log stopped growing.
- **IronPython truncated the JSON.** `json.dump(..., open(path, "w"))` left `frames.json` cut at 1 MB:
  IronPython doesn't close the file when it goes out of scope. Mesh vertices also come back as
  `System.Single`, which its `json` can't write. Fixed with a `with` block and `float()`.

## Reel

```bash
../day-09-sun-hours-advisor/.venv/bin/python make_reel.py             # media/reel.mp4 + reel_cover.jpg
../day-09-sun-hours-advisor/.venv/bin/python make_reel_blueprint.py   # the Day 09-style version
```

20 s, 1080 × 1920, styled after the Galapagos editor itself: an old-Mac desktop with three windows.

- **Notes** (sage panel, Georgia Italic, underlined Times links, like the editor's blog pane): the hook and each beat.
- **Front viewport** (Rhino-style): the facade, glass coloured by summer kWh/m², a command line and a status
  bar with the live numbers.
- **Galapagos Editor**, redrawn from `out/evaluations.csv`: fitness bands per generation (yellow = range,
  orange = middle half, red = mean), the generation's genomes as parallel coordinates (black = its best), a
  daylight/heat map, and the top-8 list with one stripe per gene.
- **Real screenshots** from `media/captures/` drop in for the settings, the Species Record behind the
  plot-twist alert, and the actual run at the end.

`gh/dump_designs.py` replays the designs in `out/replay.json` through the live definition (logging off) and
writes per-cell results to `out/frames.json`, so every facade and number in the reel is a real result.
"Generations" in the redrawn editor are the log split into the initial 60 + 9 chunks of ~33, matching
Galapagos' 10 generations (the log doesn't record generation numbers).

The format follows what does well on Instagram's `#computationaldesign` and `parametric facade` reels: the
hook on screen with the facade already moving in the first second, a "Day N" label, live numbers, one
statement per beat, and an open loop to part 2. Key content stays above the bottom ~20 %, where the
caption overlay sits.

## Limits

- Sky view is a proxy for daylight, and clear-sky summer gain is a proxy for cooling load. No
  reflections between surfaces, no glazing properties, no thermal model.
- One weighted fitness: w = 0.5 picks one point on the trade-off. Part 2 looks at the whole Pareto front.
- 10 generations, one run, one random seed. The fact that gen 0 won says this problem is easy at this
  scale, not that genetic algorithms don't help.
- Simplified Eixample section: one storey, one balcony depth, opposite building as a box.
