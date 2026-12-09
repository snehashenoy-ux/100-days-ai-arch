# Day 15 · A local LLM inside Grasshopper (Hops)

A small Python server that puts a local LLM on the Grasshopper canvas. Type into a panel and the answer comes back into the definition: as text, as a room programme, or as a laid-out plan with walls.

**Reel:** [`media/reel.mp4`](media/reel.mp4) (14.5 s). Brief typed → the model writes the programme → the rooms slide into a plan → the walls rise in Rhino → render.

It runs entirely on the laptop (Ollama + `qwen2.5:7b`), so there are no API keys and nothing leaves the machine. Later days can reuse it: any Grasshopper definition can now ask a model something.

![canvas](media/canvas.png)

![boxes](media/boxes.png)

*"A 2-bed flat with a home studio and a small balcony" → 9 rooms, 85 m², one area-true box per room.*

## How it works

```
Grasshopper  ──Hops──►  Flask + ghhops-server (127.0.0.1:6500)  ──►  Ollama (qwen2.5:7b)
   panel     ◄─────────  text / numbers / rhino3dm curves      ◄──   JSON (pydantic schema)
```

Three components, all in [`app.py`](app.py):

| Path | In | Out |
|---|---|---|
| `/ask` | Prompt, System, Model, Temperature | Answer (text) |
| `/programme` | Brief, Width (m), Model | Names, Areas, Boxes (curves), Centres, Total |
| `/plan` | Brief, Model | Names, Kinds, Floors (curves), Centres, Walls (Breps), Total |

`/plan` hands the LLM's programme to [`layout.py`](layout.py), plain Python with no AI:
- a 1.2 m corridor runs the length of the flat and *is* the hall, with the front door at its west end;
- bedrooms and a stacked bath/WC/storage column go on one side, living/kitchen/garage on the other, a balcony hangs off the living room;
- each side is one depth, so a room's width is its area ÷ depth; the living side's depth flexes (3.4–4.6 m) and the shorter side is widened evenly so both end flush;
- shared edges become one wall; doors are cut wherever a room meets the corridor; balconies get a 1 m parapet.

The LLM decides *what* rooms and how big. The geometry is rules.

`/programme` asks for structured output by passing the pydantic schema to Ollama's `format=` (same trick as Days 8 and 14). It then packs the rooms into rows in Python and returns real `rhino3dm` curves, so Grasshopper gets geometry it can preview or loft rather than text to parse.

## Run

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
ollama pull qwen2.5:7b
.venv/bin/python app.py                 # leave this running
python3 test_solve.py                   # optional: calls it the way Hops does, no Rhino needed
```

Reel: `.venv/bin/python export_scene.py "your brief"`, run `rhino_frames.py` inside Rhino (`main()`), then `../day-13-floor-plan-vectoriser/.venv/bin/python make_reel.py`.

Then open [`llm_hops.gh`](llm_hops.gh) in Grasshopper, or drop a fresh **Hops** component and set its path to `http://127.0.0.1:6500/ask`.

Hops settings (right-click the component):
- **Asynchronous: on.** A call takes 1–6 s; without this Grasshopper freezes while it waits.
- **Cache in memory: off.** Otherwise editing the prompt back to an earlier one returns the old answer.

## What it gets wrong

- **Port 5000 is taken on macOS.** AirPlay Receiver listens there, so the default Hops/Flask port gives a confusing error. The server uses 6500.
- **Hops sends every input, even optional ones.** Testing the server with only the Prompt fails with a `KeyError`, even though Grasshopper itself works fine.
- **The answers are confident and sometimes wrong.** Asked what a double-loaded corridor is, the 7B model said rooms on both sides give "light and ventilation from two directions". It's the opposite: every room is single-aspect. A text box in Grasshopper doesn't make an LLM any more of an architect.
- **The first programme had no kitchen.** Nor the balcony the brief asked for. Listing the spaces a home always has, and area ranges, in the system prompt fixed it. Without that, the model writes a programme for a flat nobody could cook in.
- **The plan is one type: a corridor flat.** Every brief becomes two bands either side of a corridor. A house with stairs, an L-shaped plot or a courtyard is out of reach.
- **Some rooms only open off another room.** A bath/storage stack has one door to the corridor; the storage behind it is reached through the bath.
- **Areas drift.** Widening the shorter side to end flush adds 5–20% to its rooms, and the corridor (12 m²) is usually twice the hall the LLM asked for. `layout.summary()` prints asked vs got.
- **Same brief, different flat.** At temperature 0 the model still varies run to run: 8 rooms / 84 m² in the reel, 9 rooms / 94 m² in the Grasshopper file a minute later (it added storage).

## Files

| File | What it is |
|---|---|
| `app.py` | The Hops server: `/ask`, `/programme`, `/plan` |
| `layout.py` | Programme → corridor plan, walls and doors (no Rhino needed; `python layout.py` runs a demo) |
| `llm_hops.gh` | Grasshopper definition with all three components wired to panels, preview and labels |
| `export_scene.py` | One real LLM run → `media/scene.json` for the reel |
| `rhino_frames.py` | Runs inside Rhino: rooms pop in, morph into the plan, walls rise, Cycles render → `frames/` |
| `make_reel.py` | Typing card + `frames/` → `media/reel.mp4` |
| `test_solve.py` | Calls `/solve` with the same JSON Hops sends |
| `media/` | Canvas and Rhino screenshots |

## Learnings

- **Hops is only HTTP.** `GET /ask` returns the component's inputs and outputs; `POST /solve` sends data trees. Once you've seen the JSON, testing without Rhino is easy.
- **Send geometry back, not strings.** `rhino3dm` curves come out of the server as native Grasshopper curves, ready to use.
- **Let the LLM do words, let code do geometry.** The model only has to name rooms and sizes, which it does well; a couple of hundred lines of rules turn that into walls and doors that line up.
- **A function's default wins over the Hops default.** ghhops-server reads the Python signature, so `system=""` silently replaced the default system prompt I'd declared on the input.
