"""Day 09 · 9:16 reel (same template as the Day 08 reel).

    .venv/bin/python make_reel.py            # 1 m grid, ~4 min
    .venv/bin/python make_reel.py --grid 2   # quick draft

1. The sun sweeps 08:00 → 18:00 and the hours pile up on the block.
2. The AI's three suggestions appear, each with the checks' verdict.
3. The top passing one is applied: the south wing drops 27 → 6 m, the study re-runs.
4. Courtyard with ≥2 h of sun, before → after.

Numbers come from the engine and the logged advisor run (data/advisor_pairs.jsonl).
Writes media/reel.mp4 (1080×1920, 30 fps) and media/reel_cover.jpg.
"""
import argparse
import json
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import advisor
import massing
import render
import run
import sun

HERE = Path(__file__).parent
W, H, FPS = 1080, 1920, 30
PAPER, INK, DIM, RULE, GRID, ACC = render.PAPER, render.INK, render.DIM, render.RULE, render.GRID, render.ACCENT
M = 60
VIEW = (M, 500, W - M, 1460)                     # 960 × 960 render panel
VW = VIEW[2] - VIEW[0]

f_disp = ImageFont.truetype(render.DISPLAY, 104)
f_big = ImageFont.truetype(render.DISPLAY, 120)
f_mid = ImageFont.truetype(render.DISPLAY, 64)
f_hud = ImageFont.truetype(render.MONO, 30)
f_lab = ImageFont.truetype(render.MONO, 27)
f_small = ImageFont.truetype(render.MONO, 22)

# timeline (s)
T_SWEEP0, T_SWEEP1 = 1.2, 6.0
T_ASK, T_APPLY0, T_APPLY1 = 6.4, 10.4, 12.6
T_RESULT, T_END = 12.9, 17.0
DROP = [27, 24, 21, 18, 15, 12, 9, 6]


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def text(d, xy, s, font, fill=INK, anchor="la", alpha=1.0):
    if alpha <= 0:
        return
    c = tuple(int(PAPER[i] + (fill[i] - PAPER[i]) * min(alpha, 1)) for i in range(3))
    d.text(xy, s, font=font, fill=c, anchor=anchor)


def arrow(d, x, y, w, color):
    d.line([(x, y), (x + w, y)], fill=color, width=10)
    d.polygon([(x + w + 4, y), (x + w - 26, y - 22), (x + w - 26, y + 22)], fill=color)


def background():
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=GRID)
    d.rectangle([24, 24, W - 25, H - 25], outline=RULE, width=2)
    return im


def sweep(heights, grid):
    """Per-timestep sun hours for the baseline, so the study can build up on screen."""
    res = run.analyse(heights, grid)
    vecs, _ = sun.sun_vectors(**sun.PERIOD)
    step = 1.0 / sun.PERIOD["timestep"]
    pts, scene = res["pts"], res["scene"]
    lit = np.zeros((len(vecs), len(pts["pts"])))
    for k, d in enumerate(vecs):
        idx = np.where(pts["normals"] @ d > 1e-6)[0]
        if len(idx):
            lit[k, idx[~sun._blocked(pts["pts"][idx], d, scene.triangles)]] = step
    return res, np.cumsum(lit, 0)


def court_pct(res, hours):
    g = res["pts"]["group"] == "courtyard"
    a = res["pts"]["area"][g]
    return 100 * a[hours[g] >= 2].sum() / a.sum()


def logged_advice():
    rows = [json.loads(l) for l in open(HERE / "data" / "advisor_pairs.jsonl")]
    base = next(r for r in rows if len(set(r["input"]["heights_m"].values())) == 1)
    flagged = next((s, c) for r in rows for s, c in zip(r["advice"]["suggestions"], r["checks"])
                   if any("raises" in n for n in c["notes"]))
    helped = sum(r.get("rating") == "helped" for r in rows)
    hurt = [r for r in rows if r.get("rating") == "hurt"]
    return base, flagged, len(rows), helped, len(hurt)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grid", type=float, default=1.0)
    ap.add_argument("--stills", type=float, nargs="*", help="save frames at these seconds instead of the video")
    args = ap.parse_args()
    out = HERE / "media"
    out.mkdir(exist_ok=True)

    base_h = run.heights_from([27] * 4)
    print("sun sweep…")
    before, cum = sweep(base_h, args.grid)
    n_steps = len(cum)
    states = {}
    for hs in DROP:
        print(f"south wing {hs} m…")
        h = dict(base_h, h_south=float(hs))
        states[hs] = before if hs == 27 else run.analyse(h, args.grid)
    after = states[DROP[-1]]
    pct_b = before["summary"]["courtyard"]["pct_area_with_2h_or_more"]
    pct_a = after["summary"]["courtyard"]["pct_area_with_2h_or_more"]
    kb, ka = advisor.key_numbers(before["summary"]), advisor.key_numbers(after["summary"])
    lost = before["gfa_m2"] - after["gfa_m2"]
    base, (fs, fc), n_pairs, helped, hurt = logged_advice()
    suggestions = list(zip(base["advice"]["suggestions"], base["checks"]))

    bg = background()
    ff = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo",
                           "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                           "-pix_fmt", "yuv420p", "-crf", "18", "-movflags", "+faststart", str(out / "reel.mp4")],
                          stdin=subprocess.PIPE)
    total = int(T_END * FPS)
    frames = [int(s * FPS) for s in args.stills] if args.stills else range(total)
    last = None
    for f in frames:
        t = f / FPS
        az = 98 + 26 * (t / T_END)                         # slow orbit
        # which state of the block to show
        if t < T_APPLY0:
            k = int(np.clip((t - T_SWEEP0) / (T_SWEEP1 - T_SWEEP0) * n_steps, 0, n_steps))
            res = dict(before, hours=cum[k - 1] if k else np.zeros(len(before["hours"])))
            clock = 8 + 10 * k / n_steps
            live = court_pct(before, res["hours"])
        else:
            i = int(np.clip((t - T_APPLY0) / (T_APPLY1 - T_APPLY0) * len(DROP), 0, len(DROP) - 1))
            res, clock, live = states[DROP[i]], 18, None
        view = render.render_view(res, (VW, VW), az=az, el=62, scale=6.4)

        im = bg.copy()
        im.paste(view, VIEW[:2])
        d = ImageDraw.Draw(im, "RGBA")
        d.rectangle(VIEW, outline=INK, width=2)

        # header
        text(d, (M, 70), "DAY 09 / 100", f_hud)
        text(d, (W - M, 70), "AI × ARCHITECTURE", f_hud, DIM, anchor="ra")
        a = ease(t / 0.6)
        text(d, (M, 150), "SUN HOURS", f_disp, alpha=a)
        arrow(d, M + 4, 315, int(110 * a), INK)
        text(d, (M + 150, 262), "AI ADVISOR", f_disp, alpha=ease((t - 0.25) / 0.6))
        text(d, (M, 410), "a local LLM reads the sun study and edits the massing", f_small, DIM,
             alpha=ease((t - 0.5) / 0.6))

        # panel captions + legend
        text(d, (M, VIEW[1] - 44), "Eixample block · Barcelona · 21 March", f_small, DIM)
        text(d, (W - M, VIEW[1] - 44), "Ladybug method", f_small, DIM, anchor="ra")
        lx, ly, lw = VIEW[0] + 24, VIEW[3] - 52, 300
        d.rectangle([lx - 12, ly - 14, lx + lw + 12, ly + 40], fill=PAPER + (200,))
        for x in range(lw):
            c = tuple(int(v) for v in render.colour(np.array([x / lw * render.H_MAX]))[0])
            d.line([(lx + x, ly), (lx + x, ly + 12)], fill=c)
        text(d, (lx, ly + 16), "0 h", f_small, DIM)
        text(d, (lx + lw, ly + 16), "10 h sun", f_small, DIM, anchor="ra")

        y0 = 1496
        if t < T_ASK:                                      # 1 · sun sweep
            al = ease((t - T_SWEEP0 + 0.3) / 0.5)
            hh, mm = int(clock), int(round((clock % 1) * 60)) % 60
            text(d, (M, y0), "1 · SUN STUDY", f_small, DIM, alpha=al)
            text(d, (M, y0 + 30), f"{hh:02d}:{mm:02d}", f_big, alpha=al)
            text(d, (M + 380, y0 + 52), "courtyard with ≥2 h of sun", f_small, DIM, alpha=al)
            text(d, (M + 380, y0 + 82), f"{live:.0f}%", f_mid, alpha=al)
        elif t < T_APPLY0:                                 # 2 · ask
            text(d, (M, y0), "2 · ASK THE AI  (qwen2.5, offline)", f_small, DIM)
            for i, (s, c) in enumerate(suggestions):
                ai = ease((t - T_ASK - 0.3 - i * 0.45) / 0.4)
                frm = base["input"]["heights_m"][s["slider"]]
                line = f"{i + 1}. lower {s['slider']} {frm:g} → {s['new_value_m']:g} m"
                text(d, (M, y0 + 40 + i * 44), line, f_lab, ACC if i == 0 else INK, alpha=ai)
                text(d, (W - M, y0 + 40 + i * 44), "✓ checks" if c["ok"] else "✗", f_lab, INK, "ra", alpha=ai)
            ai = ease((t - T_ASK - 1.9) / 0.4)
            text(d, (M, y0 + 190), f"other runs: \"raise {fs['slider']}\" → ✗ more height only adds shade",
                 f_small, ACC, alpha=ai)
            text(d, (M, y0 + 224), f"{n_pairs} test runs: {helped} helped · {hurt} hurt · the checks catch all {hurt}",
                 f_small, DIM, alpha=ease((t - T_ASK - 2.4) / 0.4))
        elif t < T_RESULT:                                 # 3 · apply
            hs = DROP[int(np.clip((t - T_APPLY0) / (T_APPLY1 - T_APPLY0) * len(DROP), 0, len(DROP) - 1))]
            text(d, (M, y0), "3 · APPLY #1 · re-run the sun study", f_small, DIM)
            text(d, (M, y0 + 30), f"h_south {hs} m", f_big, ACC)
        else:                                              # 4 · result
            ar = ease((t - T_RESULT) / 0.5)
            text(d, (M, y0), "COURTYARD WITH ≥2 H OF SUN · 21 MARCH", f_small, DIM, alpha=ar)
            text(d, (M, y0 + 30), f"{pct_b:.0f}% → {pct_a:.0f}%", f_big, alpha=ar)
            a2 = ease((t - T_RESULT - 0.6) / 0.5)
            text(d, (M, y0 + 184), f"inner facades {kb['facades_mean_h']:.1f} → {ka['facades_mean_h']:.1f} h",
                 f_lab, INK, alpha=a2)
            text(d, (M, y0 + 226), f"cost: {lost:,} m² of floor area", f_lab, ACC, alpha=a2)
            text(d, (W - M, y0 + 226), "your call, not the AI's", f_small, DIM, "ra",
                 alpha=ease((t - T_RESULT - 1.2) / 0.5))

        text(d, (M, 1820), "@sneha.computes", f_small, DIM)
        text(d, (W - M, 1820), "100 days · 1 tool a day", f_small, DIM, anchor="ra")
        if args.stills:
            im.save(out.parent / "out" / f"still_{f / FPS:04.1f}.png")
            continue
        ff.stdin.write(im.tobytes())
        last = im
        if f % 60 == 0:
            print(f"  frame {f}/{total}")
    ff.stdin.close()
    ff.wait()
    if args.stills:
        return
    last.save(out / "reel_cover.jpg", quality=92)
    print(f"{pct_b:.1f}% → {pct_a:.1f}% · {T_END:.0f}s → {out / 'reel.mp4'}")


if __name__ == "__main__":
    main()
