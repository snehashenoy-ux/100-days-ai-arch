# Day 11 · Daylight Surrogate MLP

A tiny neural network that predicts **courtyard sun on a Barcelona Eixample block** from its four wing heights,
trained on 800 sun simulations. It replaces a 2.5 s simulation with a 0.2 µs prediction.

[▶ 19 s reel](media/reel.mp4)

![Predicted vs simulated](media/pred_vs_sim.png)

```
4 wing heights ──► Day 09 sun engine (800 random massings) ──► samples.csv ──► MLP 4→64→64→2 ──► sun in µs
```

## Results (160 test massings the network never saw)

| | Straight line (baseline) | Neural network |
|---|---|---|
| **Courtyard mean sun hours** | R² 0.991 · MAE 0.061 h | **R² 0.995 · MAE 0.048 h (≈3 min)** |
| **% of courtyard with ≥2 h sun** | R² 0.982 · MAE 0.81 % | **R² 0.987 · MAE 0.72 %** |

| Speed | |
|---|---|
| One massing, Day 09 engine (Ladybug method) | 2.5 s |
| One massing, Day 11 fast engine (same result) | 0.28 s |
| **10,000 massings, simulation** | **≈7 hours** |
| **10,000 massings, network** | **≈2 ms** |

**Sanity check on Day 09's logged pairs:** the 22 massings the LLM advisor tried (before and after each suggestion) are
predicted to within **0.78 % points** on average.

## Run

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python make_dataset.py --n 800 --workers 8   # → data/samples.csv (~30 s on 8 cores)
.venv/bin/python train.py                              # → model.pt, results.json, media/*
.venv/bin/python make_reel.py                          # → media/reel.mp4 (9:16, ~1 min)
```

`make_dataset.py` imports Day 09's `massing.py` and `sun.py` (no copy), so the geometry and sun positions are
the same: one Cerdà block with 8 neighbours at 21 m, 21 March, 08:00–18:00, 15-minute steps, 2 m grid.
Heights are sampled uniformly at random between 6 and 30 m with a fixed seed, and the script picks up where it
stopped if it crashes.

## How it works

- **Data.** 800 random massings. Inputs `h_north, h_east, h_south, h_west`. Outputs `court_pct_2h` (% of courtyard
  area with ≥2 h direct sun, a BRE-style rule of thumb, not a Spanish code) and `court_mean_h`.
- **Split.** 80 / 20 train / test with a fixed seed. 10 % of the training set is held back as validation to pick
  the best epoch. **The test set is never used during training.**
- **Baseline first.** `LinearRegression` on the same split. The network has to beat it.
- **Network.** `4 → 64 → 64 → 2`, ReLU, Adam (lr 1e-3, weight decay 1e-5), MSE, full batch, 3,000 epochs.
  Inputs and outputs are standardised with training-set statistics only. It keeps the weights with the best
  validation loss, which comes at around epoch 1,000 (see `media/loss.png`).

## What I learned / what broke

- **A straight line almost does it.** The linear baseline reaches R² 0.98–0.99. In this range (6–30 m),
  courtyard sun is close to linear in the four heights. The network only adds about 20 % less error. Honest
  takeaway: try the boring model first, and you need a harder problem (more inputs, the full sun map) for deep
  learning to really earn its place. That's Days 53–55.
- **The target is a staircase.** 82 % of the 800 massings land on just 12 values of `court_pct_2h`, 2.71 % apart.
  The 2 h shadow edge runs east–west across the courtyard, so on a 2 m grid it moves one row (2.73 % of the 73 m
  courtyard) at a time. Those are the vertical stripes on the left chart, and why that output scores lower than the
  smooth mean hours. That's a property of the simulation's resolution, not of the network.
- **MPS vs CPU.** For a network this small, the Mac GPU is no faster: 2.8 s on MPS vs 2.6 s on CPU for 3,000 epochs.
  In a first run, with 8 simulation workers hogging the machine, MPS took 870 s. The GPU only pays off for bigger
  models and batches. MPS also needs `float32`.
- **The simulation was the slow part, not the training.** Day 09's ray test used `np.einsum` over every
  point × triangle pair. On one core, with 8 workers running in parallel, that took up to 50 s per massing. Rewriting
  each dot product as `origins @ vector.T − v0·vector` turns it into three matrix products per sun position:
  **9× faster, identical hours on every point** (checked against Day 09). The last 408 massings took 33 seconds.

## Files

```plain text
make_dataset.py     # random massings → Day 09 sun engine → data/samples.csv (+ the fast ray test)
train.py            # baseline, MLP (MPS + CPU), charts, speed test, Day 09 check
make_reel.py        # 19 s 9:16 reel from the data, model and results
caption.md          # post caption for the reel
data/samples.csv    # 800 rows: 4 heights, 2 outputs, GFA, seconds (seconds are noisy: early rows ran under contention)
model.pt            # weights + scaler stats
results.json        # every number in this README
media/              # pred_vs_sim.png, hist.png, loss.png, d11.jpg, reel.mp4, reel_cover.jpg
```
