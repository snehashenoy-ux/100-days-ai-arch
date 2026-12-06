"""Day 11 · train a tiny neural network to predict courtyard sun from 4 wing heights.

    .venv/bin/python train.py                       # → model.pt, media/*.png, results.json

Inputs:  h_north, h_east, h_south, h_west (m)
Outputs: court_pct_2h (% of courtyard with ≥2 h direct sun on 21 March), court_mean_h (h)
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

HERE = Path(__file__).parent
INPUTS = ["h_north", "h_east", "h_south", "h_west"]
OUTPUTS = ["court_pct_2h", "court_mean_h"]
NAMES = {"court_pct_2h": ("Courtyard area with ≥2 h sun", "%"), "court_mean_h": ("Courtyard mean sun hours", "h")}
SEED = 42

# blueprint ink, same as the website
PAPER, INK, DIM, RULE, GRID = "#0A1626", "#CFE6FF", "#8FB4DB", "#3C6A99", "#142B47"


class Surrogate(nn.Module):
    def __init__(self, n_in=4, n_out=2, h=64):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(n_in, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, n_out))

    def forward(self, x):
        return self.net(x)


class Scaler:
    """Standardise with stats from the training set only."""
    def fit(self, a):
        self.mu, self.sd = a.mean(0), a.std(0) + 1e-8
        return self

    def __call__(self, a):
        return (a - self.mu) / self.sd

    def inv(self, a):
        return a * self.sd + self.mu


def train(Xtr, ytr, Xva, yva, device, epochs=3000, lr=1e-3, wd=1e-5):
    torch.manual_seed(SEED)
    f32 = lambda a: torch.tensor(a, dtype=torch.float32, device=device)   # MPS has no float64
    Xtr, ytr, Xva, yva = map(f32, (Xtr, ytr, Xva, yva))
    model = Surrogate().to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=wd)
    loss_fn = nn.MSELoss()
    best, best_state, hist = float("inf"), None, []
    t = time.time()
    for ep in range(1, epochs + 1):
        model.train()
        opt.zero_grad()
        loss = loss_fn(model(Xtr), ytr)
        loss.backward()
        opt.step()
        if ep % 25 == 0:
            model.eval()
            with torch.no_grad():
                v = loss_fn(model(Xva), yva).item()
            hist.append((ep, loss.item(), v))
            if v < best:                       # keep the weights with the best VALIDATION loss
                best, best_state = v, {k: x.detach().cpu().clone() for k, x in model.state_dict().items()}
    if device == "mps":
        torch.mps.synchronize()
    secs = time.time() - t
    model.load_state_dict(best_state)
    return model.cpu(), hist, secs


def predict(model, X):
    with torch.no_grad():
        return model(torch.tensor(X, dtype=torch.float32)).numpy()


def scores(y, p):
    return {o: {"r2": round(float(r2_score(y[:, i], p[:, i])), 4), "mae": round(float(mean_absolute_error(y[:, i], p[:, i])), 3)}
            for i, o in enumerate(OUTPUTS)}


def style(ax):
    ax.set_facecolor(PAPER)
    for s in ax.spines.values():
        s.set_color(RULE)
    ax.tick_params(colors=DIM, labelsize=9)
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "monospace", "text.color": INK, "axes.labelcolor": DIM})

    df = pd.read_csv(HERE / "data" / "samples.csv").dropna().sort_values("id")
    print(f"{len(df)} samples")
    print(df[INPUTS + OUTPUTS].describe().round(2).to_string())
    X, y = df[INPUTS].to_numpy(float), df[OUTPUTS].to_numpy(float)

    # 1. look at the data first: are the outputs saturated at 0 / 100 %?
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.2), facecolor=PAPER)
    for ax, o in zip(axes, OUTPUTS):
        style(ax)
        ax.hist(df[o], bins=30, color=INK, edgecolor=PAPER, linewidth=1)
        ax.set_title(f"{NAMES[o][0]} ({NAMES[o][1]})", fontsize=10, color=INK, loc="left")
        ax.set_ylabel("massings")
    fig.tight_layout()
    fig.savefig(HERE / "media" / "hist.png", dpi=160, facecolor=PAPER)

    # 2. split: 80 % train (of which 10 % is validation for early stopping), 20 % test, never touched in training
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=SEED)
    Xtr, Xva, ytr, yva = train_test_split(Xtr, ytr, test_size=0.1, random_state=SEED)
    print(f"train {len(Xtr)} · val {len(Xva)} · test {len(Xte)}")

    # 3. baseline: a straight line. The network has to beat this or it isn't worth it.
    lin = LinearRegression().fit(Xtr, ytr)
    base = scores(yte, lin.predict(Xte))
    print("linear baseline:", base)

    # 4. the MLP, on MPS and on CPU for comparison
    sx, sy = Scaler().fit(Xtr), Scaler().fit(ytr)
    runs = {}
    for dev in (["mps"] if torch.backends.mps.is_available() else []) + ["cpu"]:
        model, hist, secs = train(sx(Xtr), sy(ytr), sx(Xva), sy(yva), dev)
        runs[dev] = (model, hist, secs)
        print(f"{dev}: {secs:.1f} s for 3000 epochs")
    model, hist, _ = runs.get("mps", runs["cpu"])
    pte = sy.inv(predict(model, sx(Xte)))
    mlp = scores(yte, pte)
    print("MLP:", mlp)

    # 5. speed: how long would 10,000 massings take? (clean single-core timing, 3 massings each)
    import make_dataset as md
    bench = {}
    for name, fast in (("day09_engine", False), ("fast_engine", True)):
        t = time.time()
        for h in X[:3]:
            md.courtyard_sun(dict(zip(INPUTS, h)), fast=fast)
        bench[name] = (time.time() - t) / 3
    sim_s = bench["day09_engine"]
    Xbig = np.random.default_rng(0).uniform(6, 30, size=(10_000, 4))
    t = time.time()
    sy.inv(predict(model, sx(Xbig)))
    pred_s = time.time() - t
    print(f"Day 09 engine {bench['day09_engine']:.2f} s · fast engine {bench['fast_engine']:.2f} s per massing → "
          f"10,000 = {sim_s * 10_000 / 3600:.1f} h · network: 10,000 in {pred_s * 1000:.1f} ms")

    # 6. sanity check on Day 09's logged pairs (heights the LLM proposed, measured in Ladybug-style sim)
    day09 = []
    pairs = HERE.parent / "day-09-sun-hours-advisor" / "data" / "advisor_pairs.jsonl"
    for line in pairs.read_text().splitlines():
        r = json.loads(line)
        if r["input"]["courtyard"]["area_m2"] != 5452:      # first row was logged with an older geometry
            continue
        hb = [r["input"]["heights_m"][k] for k in INPUTS]
        cases = [(hb, r["before"]["courtyard_pct_2h"])]
        if r.get("applied") and r.get("after"):
            ha = list(hb)
            ha[INPUTS.index(r["applied"]["slider"])] = r["applied"]["to"]
            cases.append((ha, r["after"]["courtyard_pct_2h"]))
        for h, truth in cases:
            p = float(sy.inv(predict(model, sx(np.array([h], float))))[0, 0])
            day09.append({"heights": h, "sim_pct": truth, "pred_pct": round(p, 1), "error": round(p - truth, 1)})
    d9_mae = float(np.mean([abs(d["error"]) for d in day09])) if day09 else None
    print(f"Day 09 pairs: {len(day09)} massings, MAE {d9_mae:.2f} % points")

    # 7. the chart: predicted vs simulated, one panel per output
    fig, axes = plt.subplots(1, 2, figsize=(10, 5.2), facecolor=PAPER)
    for i, (ax, o) in enumerate(zip(axes, OUTPUTS)):
        style(ax)
        lo, hi = min(yte[:, i].min(), pte[:, i].min()), max(yte[:, i].max(), pte[:, i].max())
        pad = (hi - lo) * 0.04
        ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=DIM, lw=1.2, ls=(0, (5, 4)), zorder=1)
        ax.scatter(yte[:, i], pte[:, i], s=22, color=INK, edgecolor=PAPER, linewidth=0.8, zorder=2)
        ax.set_xlim(lo - pad, hi + pad); ax.set_ylim(lo - pad, hi + pad); ax.set_aspect("equal")
        unit = NAMES[o][1]
        ax.set_xlabel(f"simulated ({unit})"); ax.set_ylabel(f"predicted by the network ({unit})")
        ax.set_title(NAMES[o][0], fontsize=11, color=INK, loc="left", pad=26)
        ax.text(0, 1.02, f"R² {mlp[o]['r2']:.3f} · MAE {mlp[o]['mae']:.2f} {unit} · straight line R² {base[o]['r2']:.3f}",
                transform=ax.transAxes, fontsize=9, color=DIM)
        ax.text(0.97, 0.04, "y = x", transform=ax.transAxes, ha="right", fontsize=9, color=DIM)
    fig.suptitle(f"Daylight surrogate · {len(Xte)} test massings it never saw", x=0.02, y=0.98, ha="left", fontsize=13, color=INK, fontweight="bold")
    fig.text(0.02, 0.015, "Vertical stripes on the left: the 2 m analysis grid moves the 2 h shadow edge one row (≈2.7 % of the courtyard)\n"
             "at a time, so the simulated value is a staircase and the network draws a smooth line through it.", fontsize=8, color=DIM)
    fig.tight_layout(rect=(0, 0.08, 1, 0.93))
    fig.savefig(HERE / "media" / "pred_vs_sim.png", dpi=180, facecolor=PAPER)

    # portrait card for the website (4:5): the smooth output, big R²
    fig = plt.figure(figsize=(4.8, 6), facecolor=PAPER)
    fig.text(0.07, 0.93, "DAYLIGHT SURROGATE", fontsize=11, color=DIM)
    fig.text(0.07, 0.80, f"R² {mlp['court_mean_h']['r2']:.3f}", fontsize=34, color=INK, fontweight="bold")
    fig.text(0.07, 0.755, f"courtyard sun hours · {len(Xte)} unseen massings", fontsize=9, color=DIM)
    ax = fig.add_axes([0.16, 0.1, 0.78, 0.6])
    style(ax)
    i = OUTPUTS.index("court_mean_h")
    lo, hi = yte[:, i].min() - 0.1, yte[:, i].max() + 0.1
    ax.plot([lo, hi], [lo, hi], color=DIM, lw=1.2, ls=(0, (5, 4)))
    ax.scatter(yte[:, i], pte[:, i], s=20, color=INK, edgecolor=PAPER, linewidth=0.8)
    ax.set_xlim(lo, hi); ax.set_ylim(lo, hi)
    ax.set_xlabel("simulated (h)"); ax.set_ylabel("predicted (h)")
    fig.savefig(HERE / "media" / "d11.jpg", dpi=150, facecolor=PAPER, pil_kwargs={"quality": 88})

    # loss curve (for the reel)
    fig, ax = plt.subplots(figsize=(6, 3.2), facecolor=PAPER)
    style(ax)
    e, tr, va = zip(*hist)
    ax.plot(e, tr, color=INK, lw=2, label="train")
    ax.plot(e, va, color=DIM, lw=2, ls=(0, (5, 3)), label="validation")
    ax.set_yscale("log"); ax.set_xlabel("epoch"); ax.set_ylabel("MSE (scaled)")
    ax.legend(frameon=False, labelcolor=INK, fontsize=9)
    fig.tight_layout()
    fig.savefig(HERE / "media" / "loss.png", dpi=160, facecolor=PAPER)

    torch.save({"state_dict": model.state_dict(), "x_mu": sx.mu, "x_sd": sx.sd, "y_mu": sy.mu, "y_sd": sy.sd,
                "inputs": INPUTS, "outputs": OUTPUTS}, HERE / "model.pt")
    results = {
        "samples": len(df), "split": {"train": len(Xtr), "val": len(Xva), "test": len(Xte)},
        "linear_baseline": base, "mlp": mlp,
        "train_seconds": {d: round(r[2], 2) for d, r in runs.items()},
        "sim_seconds_per_massing": {k: round(v, 3) for k, v in bench.items()}, "predict_10k_ms": round(pred_s * 1000, 2),
        "day09_check": {"n": len(day09), "mae_pct_points": round(d9_mae, 2) if d9_mae is not None else None, "rows": day09},
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=2))
    print("wrote model.pt, results.json, media/pred_vs_sim.png, media/hist.png, media/loss.png")


if __name__ == "__main__":
    sys.exit(main())
