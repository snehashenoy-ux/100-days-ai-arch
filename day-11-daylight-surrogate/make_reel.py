"""Day 11 · 9:16 reel (same template as the Day 08 / 09 reels).

    .venv/bin/python make_reel.py                  # → media/reel.mp4, media/reel_cover.jpg
    .venv/bin/python make_reel.py --stills 3 7 12 17

1. 800 random massings flicker through the Day 09 sun engine (2.5 s each).
2. The tiny network's test-set predictions land on the diagonal.
3. Slide the south wing: the network answers every frame, the simulation lags 2.5 s behind.
4. 10,000 massings: ≈7 hours vs ≈4 ms. And the honest bit: a straight line almost does it.

Every number comes from data/samples.csv, model.pt and results.json.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pandas as pd
import torch
from PIL import Image, ImageDraw, ImageFont
from sklearn.model_selection import train_test_split

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "day-09-sun-hours-advisor"))
import massing  # noqa: E402
import render   # noqa: E402
from make_dataset import INPUTS, OUTPUTS, sun_hours_fast  # noqa: E402
from train import SEED, Surrogate  # noqa: E402

W, H, FPS = 1080, 1920, 30
PAPER, INK, DIM, RULE, GRID, ACC = render.PAPER, render.INK, render.DIM, render.RULE, render.GRID, render.ACCENT
M = 60
VIEW = (M, 500, W - M, 1460)
VW = VIEW[2] - VIEW[0]

f_disp = ImageFont.truetype(render.DISPLAY, 104)
f_big = ImageFont.truetype(render.DISPLAY, 120)
f_mid = ImageFont.truetype(render.DISPLAY, 64)
f_hud = ImageFont.truetype(render.MONO, 30)
f_lab = ImageFont.truetype(render.MONO, 27)
f_small = ImageFont.truetype(render.MONO, 22)

# timeline (s)
T_SIM0, T_SIM1 = 0.9, 5.0
T_FIT0, T_FIT1 = 5.0, 9.6
T_ASK0, T_ASK1 = 9.6, 14.6
T_END = 19.0
N_FLICKER = 14
SLIDE = [30, 27, 24, 21, 18, 15, 12, 9, 6]          # h_south during part 3; others stay at 21 m
SIM_LAG = 2.5


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def text(d, xy, s, font, fill=INK, anchor="la", alpha=1.0):
    if alpha <= 0:
        return
    c = tuple(int(PAPER[i] + (fill[i] - PAPER[i]) * min(alpha, 1)) for i in range(3))
    d.text(xy, s, font=font, fill=c, anchor=anchor)


def background():
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=GRID)
    d.rectangle([24, 24, W - 25, H - 25], outline=RULE, width=2)
    return im


def simulate(heights, grid=2.0):
    """Whole block through the fast engine (same hours as Day 09), for the render and the courtyard number."""
    pts = massing.sample_points(heights, grid)
    scene = massing.build_scene(heights)
    hours = sun_hours_fast(pts, scene)
    g = pts["group"] == "courtyard"
    a = pts["area"][g]
    pct = 100 * a[hours[g] >= 2].sum() / a.sum()
    return {"scene": scene, "pts": pts, "hours": hours}, pct


def load_net():
    ck = torch.load(HERE / "model.pt", weights_only=False)
    net = Surrogate()
    net.load_state_dict(ck["state_dict"])
    net.eval()

    def predict(X):
        X = (np.atleast_2d(np.asarray(X, float)) - ck["x_mu"]) / ck["x_sd"]
        with torch.no_grad():
            y = net(torch.tensor(X, dtype=torch.float32)).numpy()
        return y * ck["y_sd"] + ck["y_mu"]
    return predict


def scatter_panel(sim, pred, n_shown, r2, mae_min):
    """Predicted vs simulated mean sun hours on the 160 test massings, drawn straight in PIL."""
    im = Image.new("RGB", (VW, VW), PAPER)
    d = ImageDraw.Draw(im)
    lo, hi = 3.4, 7.8
    pad = 110
    sx = lambda v: pad + (v - lo) / (hi - lo) * (VW - pad - 50)
    sy = lambda v: VW - pad - (v - lo) / (hi - lo) * (VW - pad - 50)
    for v in np.arange(4, 8, 1.0):
        d.line([(sx(v), sy(lo)), (sx(v), sy(hi))], fill=GRID, width=2)
        d.line([(sx(lo), sy(v)), (sx(hi), sy(v))], fill=GRID, width=2)
        d.text((sx(v), sy(lo) + 14), f"{v:.0f} h", font=f_small, fill=DIM, anchor="ma")
        d.text((sx(lo) - 14, sy(v)), f"{v:.0f} h", font=f_small, fill=DIM, anchor="rm")
    d.rectangle([sx(lo), sy(hi), sx(hi), sy(lo)], outline=RULE, width=2)
    # perfect-prediction diagonal, dashed
    for k in range(0, 40, 2):
        a, b = lo + (hi - lo) * k / 40, lo + (hi - lo) * (k + 1) / 40
        d.line([(sx(a), sy(a)), (sx(b), sy(b))], fill=ACC, width=4)
    for s, p in zip(sim[:n_shown], pred[:n_shown]):
        x, y = sx(s), sy(p)
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=INK, outline=PAPER, width=2)
    d.text((sx((lo + hi) / 2), VW - 40), "simulated (Day 09 engine)", font=f_small, fill=DIM, anchor="ms")
    lab = Image.new("RGBA", (420, 40), PAPER + (0,))
    ImageDraw.Draw(lab).text((210, 20), "predicted (network)", font=f_small, fill=DIM, anchor="mm")
    im.paste(lab.rotate(90, expand=True), (8, int(sy((lo + hi) / 2)) - 210), lab.rotate(90, expand=True))
    d.text((sx(lo) + 24, sy(hi) + 22), "courtyard mean sun hours", font=f_lab, fill=INK)
    d.text((sx(lo) + 24, sy(hi) + 62), f"{n_shown}/{len(sim)} test massings it never saw", font=f_small, fill=DIM)
    if n_shown == len(sim):
        d.text((sx(hi) - 24, sy(lo) - 90), f"R² {r2:.3f}", font=f_mid, fill=INK, anchor="rs")
        d.text((sx(hi) - 24, sy(lo) - 40), f"off by ≈{mae_min:.0f} min on average", font=f_small, fill=DIM, anchor="rs")
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stills", type=float, nargs="*", help="save frames at these seconds instead of the video")
    args = ap.parse_args()
    out = HERE / "media"
    res = json.loads((HERE / "results.json").read_text())
    predict = load_net()

    # test split, exactly as in train.py
    df = pd.read_csv(HERE / "data" / "samples.csv").dropna().sort_values("id")
    X, y = df[INPUTS].to_numpy(float), df[OUTPUTS].to_numpy(float)
    _, Xte, _, yte = train_test_split(X, y, test_size=0.2, random_state=SEED)
    sim_mean, pred_mean = yte[:, 1], predict(Xte)[:, 1]
    order = np.random.default_rng(0).permutation(len(sim_mean))
    sim_mean, pred_mean = sim_mean[order], pred_mean[order]

    az, el, sc = 112, 60, 6.4
    print("part 1 renders…")
    flick = []
    for _, r in df.head(N_FLICKER).iterrows():
        h = {k: float(r[k]) for k in INPUTS}
        state, _ = simulate(h)
        flick.append((render.render_view(state, (VW, VW), az=az, el=el, scale=sc), h, r["court_pct_2h"]))
    print("part 3 renders…")
    slide = {}
    for hs in SLIDE:
        h = {"h_north": 21.0, "h_east": 21.0, "h_south": float(hs), "h_west": 21.0}
        state, pct = simulate(h)
        slide[hs] = (render.render_view(state, (VW, VW), az=az, el=el, scale=sc), pct)
        print(f"  h_south {hs} m → {pct:.1f}%")

    sim_s = res["sim_seconds_per_massing"]["day09_engine"]
    net_us = res["predict_10k_ms"] / 10_000 * 1000
    hours_10k = 10_000 * sim_s / 3600
    r2, mae_min = res["mlp"]["court_mean_h"]["r2"], res["mlp"]["court_mean_h"]["mae"] * 60

    bg = background()
    ff = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
                           "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(out / "reel.mp4")],
                          stdin=subprocess.PIPE) if not args.stills else None
    total = int(T_END * FPS)
    frames = [int(s * FPS) for s in args.stills] if args.stills else range(total)
    last = None
    for f in frames:
        t = f / FPS
        # ---- panel
        if t < T_FIT0:
            k = int(np.clip((t - T_SIM0) / (T_SIM1 - T_SIM0) * N_FLICKER, 0, N_FLICKER - 1))
            panel, cur_h, cur_pct = flick[k]
        elif t < T_ASK0:
            n = int(np.clip((t - T_FIT0 - 0.4) / 2.6, 0, 1) * len(sim_mean))
            panel = scatter_panel(sim_mean, pred_mean, n, r2, mae_min)
        elif t < T_ASK1:
            p = np.clip((t - T_ASK0) / (T_ASK1 - T_ASK0), 0, 1)
            hs_live = SLIDE[0] + (SLIDE[-1] - SLIDE[0]) * p
            panel = slide[min(SLIDE, key=lambda v: abs(v - hs_live))][0]
        else:
            panel = slide[SLIDE[-1]][0]

        im = bg.copy()
        im.paste(panel, VIEW[:2])
        d = ImageDraw.Draw(im, "RGBA")
        d.rectangle(VIEW, outline=INK, width=2)

        # ---- header
        text(d, (M, 70), "DAY 11 / 100", f_hud)
        text(d, (W - M, 70), "AI × ARCHITECTURE", f_hud, DIM, anchor="ra")
        text(d, (M, 150), "2.5 SECONDS", f_disp, alpha=ease(t / 0.6))
        d.line([(M + 4, 315), (M + 4 + int(110 * ease((t - 0.2) / 0.6)), 315)], fill=INK, width=10)
        if t > 0.3:
            d.polygon([(M + 118, 315), (M + 88, 293), (M + 88, 337)], fill=INK)
        text(d, (M + 150, 262), f"{net_us:.1f} µs", f_disp, ACC, alpha=ease((t - 0.25) / 0.6))
        text(d, (M, 410), "a tiny neural network learns the sun study of a Barcelona block", f_small, DIM,
             alpha=ease((t - 0.5) / 0.6))

        # ---- panel captions
        if t < T_FIT0 or t >= T_ASK0:
            text(d, (M, VIEW[1] - 44), "Eixample block · Barcelona · 21 March", f_small, DIM)
            text(d, (W - M, VIEW[1] - 44), "Ladybug method", f_small, DIM, anchor="ra")
            lx, ly, lw = VIEW[0] + 24, VIEW[3] - 52, 300
            d.rectangle([lx - 12, ly - 14, lx + lw + 12, ly + 40], fill=PAPER + (200,))
            for x in range(lw):
                c = tuple(int(v) for v in render.colour(np.array([x / lw * render.H_MAX]))[0])
                d.line([(lx + x, ly), (lx + x, ly + 12)], fill=c)
            text(d, (lx, ly + 16), "0 h", f_small, DIM)
            text(d, (lx + lw, ly + 16), "10 h sun", f_small, DIM, anchor="ra")
        else:
            text(d, (M, VIEW[1] - 44), "test set · 20 % held back", f_small, DIM)
            text(d, (W - M, VIEW[1] - 44), "on the line = perfect", f_small, ACC, anchor="ra")

        # ---- bottom block
        y0 = 1496
        if t < T_FIT0:                                         # 1 · dataset
            al = ease((t - T_SIM0 + 0.3) / 0.5)
            n = int(np.clip((t - T_SIM0) / (T_SIM1 - T_SIM0 - 0.3), 0, 1) * 800)
            text(d, (M, y0), "1 · SIMULATE RANDOM MASSINGS", f_small, DIM, alpha=al)
            text(d, (M, y0 + 30), f"{n:03d}", f_big, alpha=al)
            text(d, (M + 225, y0 + 108), "/ 800", f_mid, DIM, alpha=al)
            hs = "  ".join(f"{k[2].upper()} {v:.0f}" for k, v in cur_h.items())
            text(d, (M + 520, y0 + 44), "wing heights (m)", f_small, DIM, alpha=al)
            text(d, (M + 520, y0 + 76), hs, f_lab, alpha=al)
            text(d, (M + 520, y0 + 124), f"courtyard ≥2 h sun  {cur_pct:.0f}%", f_lab, alpha=al)
            text(d, (M, y0 + 214), f"{sim_s:.1f} s per massing on the Day 09 engine", f_small, DIM, alpha=al)
        elif t < T_ASK0:                                       # 2 · train
            text(d, (M, y0), "2 · TRAIN A TINY NETWORK", f_small, DIM)
            text(d, (M, y0 + 30), "4 → 64 → 64 → 2", f_big)
            a2 = ease((t - T_FIT0 - 1.0) / 0.5)
            text(d, (M, y0 + 180), "4 heights in · courtyard sun out", f_lab, alpha=a2)
            text(d, (M, y0 + 222), f"trained in {res['train_seconds']['cpu']:.1f} s on a laptop", f_small, DIM,
                 alpha=a2)
        elif t < T_ASK1:                                       # 3 · live
            tt = t - T_ASK0
            p = np.clip(tt / (T_ASK1 - T_ASK0), 0, 1)
            hs_live = SLIDE[0] + (SLIDE[-1] - SLIDE[0]) * p
            net_pct = float(predict([[21, 21, hs_live, 21]])[0, 0])
            text(d, (M, y0), "3 · SLIDE THE SOUTH WING", f_small, DIM)
            text(d, (M, y0 + 30), f"h_south {hs_live:4.1f} m", f_mid)
            # network row
            text(d, (M, y0 + 124), "network", f_lab, DIM)
            text(d, (M + 220, y0 + 124), f"{net_pct:4.1f}%", f_lab, ACC)
            text(d, (W - M, y0 + 124), f"every frame · {net_us:.1f} µs", f_small, DIM, anchor="ra")
            # simulation row: starts at 0, 2.5, … and shows its answer 2.5 s later, for the height it started on
            k = int(tt // SIM_LAG)
            text(d, (M, y0 + 172), "simulation", f_lab, DIM)
            if k == 0:
                text(d, (M + 220, y0 + 172), "  …", f_lab)
            else:
                h_done = SLIDE[0] + (SLIDE[-1] - SLIDE[0]) * ((k - 1) * SIM_LAG / (T_ASK1 - T_ASK0))
                hk = min(SLIDE, key=lambda v: abs(v - h_done))
                text(d, (M + 220, y0 + 172), f"{slide[hk][1]:4.1f}%", f_lab)
                text(d, (M + 380, y0 + 176), f"(still on {hk} m)", f_small, DIM)
            bx0, bx1, by = W - M - 260, W - M, y0 + 186
            d.rectangle([bx0, by - 8, bx1, by + 8], outline=RULE, width=2)
            d.rectangle([bx0, by - 8, bx0 + (bx1 - bx0) * ((tt % SIM_LAG) / SIM_LAG), by + 8], fill=DIM)
            text(d, (M, y0 + 226), "the network answers while you drag", f_small, DIM)
        else:                                                  # 4 · result
            ar = ease((t - T_ASK1) / 0.5)
            text(d, (M, y0), "10,000 MASSINGS", f_small, DIM, alpha=ar)
            text(d, (M, y0 + 30), f"{hours_10k:.0f} h", f_big, alpha=ar)
            d.line([(M + 230, y0 + 100), (M + 230 + int(90 * ar), y0 + 100)], fill=INK, width=10)
            if ar > 0.9:
                d.polygon([(M + 334, y0 + 100), (M + 304, y0 + 78), (M + 304, y0 + 122)], fill=INK)
            text(d, (M + 380, y0 + 30), f"{res['predict_10k_ms']:.0f} ms", f_big, ACC, alpha=ease((t - T_ASK1 - 0.4) / 0.5))
            text(d, (M, y0 + 170), "simulation", f_small, DIM, alpha=ar)
            text(d, (M + 380, y0 + 170), "network", f_small, DIM, alpha=ar)
            a3 = ease((t - T_ASK1 - 1.4) / 0.5)
            lin = res["linear_baseline"]["court_mean_h"]["r2"]
            text(d, (M, y0 + 214), f"honest bit: a straight line scores R² {lin:.3f}", f_lab, ACC, alpha=a3)
            text(d, (M, y0 + 252), "try the boring model first", f_small, DIM, alpha=ease((t - T_ASK1 - 2.0) / 0.5))

        text(d, (M, 1820), "@sneha.computes", f_small, DIM)
        text(d, (W - M, 1820), "100 days · 1 tool a day", f_small, DIM, anchor="ra")
        if args.stills:
            (HERE / "out").mkdir(exist_ok=True)
            im.save(HERE / "out" / f"still_{t:04.1f}.png")
            continue
        ff.stdin.write(im.tobytes())
        last = im
        if f % 90 == 0:
            print(f"  frame {f}/{total}")
    if args.stills:
        return
    ff.stdin.close()
    ff.wait()
    last.save(out / "reel_cover.jpg", quality=92)
    print(f"{T_END:.0f}s → {out / 'reel.mp4'}")


if __name__ == "__main__":
    main()
