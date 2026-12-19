"""Day 21 · 9:16 reel in the Day 20 look: the same old-Mac desktop, notes pane and Rhino viewport,
with a trade-off chart window and a Hops/LLM window.

    ../day-09-sun-hours-advisor/.venv/bin/python make_reel.py            # media/reel.mp4 + reel_cover.jpg
    ../day-09-sun-hours-advisor/.venv/bin/python make_reel.py --stills 1 5 9 13 17 20

Window chrome, the notes pane and the facade viewport are imported from Day 20's make_reel.py.
Every facade, number and sentence is real:
  out/pareto.json         361 designs from the Day 20 log, the 48 on the front, the 3 picks (pareto.py)
  out/frames.json         the 3 picks + start replayed through Grasshopper (Day 20's gh/dump_designs.py)
  out/explanation_gh.md   what the Hops component returned in Grasshopper (qwen2.5:7b, checked)
  the "wrong maths" lines are from an earlier run that the checker now rejects (see README)
  media/canvas.png        the Grasshopper canvas, rendered by Grasshopper itself

Beats: 361 facades, which one? → plot both scores, 48 survive → A, B, C → a local AI explains them →
it got the maths wrong, so it isn't allowed numbers → pick one.
"""
import argparse
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).parent
D20 = HERE.parent / "day-20-facade-optimiser"
spec = importlib.util.spec_from_file_location("d20reel", D20 / "make_reel.py")
R = importlib.util.module_from_spec(spec)
spec.loader.exec_module(R)
W, H, FPS = R.W, R.H, R.FPS
geneva, monaco, georgia_i, times = R.geneva, R.monaco, R.georgia_i, R.times
ease, lerp, INK, RED, LINK = R.ease, R.lerp, R.INK, R.RED, R.LINK
NOTES, VIEW, LOW = R.NOTES, R.VIEW, R.GAL           # same three window slots as Day 20

PICK_COL = {"A": (70, 120, 200), "B": (40, 140, 60), "C": (226, 120, 20)}
T_HOOK, T_FRONT, T_PICKS, T_AI, T_WRONG, T_OUT, T_END = 0.0, 2.6, 6.2, 11.2, 15.6, 18.6, 21.0
PICK_T = [T_PICKS + k * (T_AI - T_PICKS) / 3 for k in range(3)]


# ------------------------------------------------------------------ data
def load():
    par = json.load(open(HERE / "out" / "pareto.json"))
    frames = {f["id"]: f for f in json.load(open(HERE / "out" / "frames.json"))}
    d20 = {f["id"]: f for f in json.load(open(D20 / "out" / "frames.json"))}
    rand = [d20[i] for i in json.load(open(D20 / "out" / "replay_meta.json"))["random_ids"]]
    txt = open(HERE / "out" / "explanation_gh.md", encoding="utf-8").read()
    sec = {m.group(1): m.group(2).strip().splitlines()
           for m in re.finditer(r"## (\w+)\n(.*?)(?=\n## |\Z)", txt, re.S)}
    return par, frames, rand, sec


# ------------------------------------------------------------------ desktop
def desktop():
    im = R.desktop()                                         # Day 20's desktop, then re-label it
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 39], fill=(246, 246, 246))
    d.text((28, 20), "Rhino   File   Edit   View   Hops", font=geneva(21), fill=INK, anchor="lm")
    d.text((W - 28, 20), "Day 21 / 100", font=geneva(21), fill=INK, anchor="rm")
    d.rectangle([0, 1560, W, 1720], fill=R.DESK)              # repaint the icon strip
    for y in range(1560, 1720, 4):
        for x in range((y // 4) % 2 * 4, W, 8):
            d.rectangle([x, y, x + 3, y + 3], fill=R.DESK2)
    for k, name in enumerate(("facade_tradeoffs.gh", "pareto.json", "app.py", "reel.mp4")):
        ix, iy = 130 + k * 250, 1640
        d.polygon([(ix - 30, iy - 40), (ix + 14, iy - 40), (ix + 30, iy - 24), (ix + 30, iy + 40), (ix - 30, iy + 40)],
                  fill=(252, 252, 252), outline=(70, 70, 80))
        d.polygon([(ix + 14, iy - 40), (ix + 14, iy - 24), (ix + 30, iy - 24)], fill=(210, 210, 216), outline=(70, 70, 80))
        for j in range(4):
            d.line([(ix - 20, iy - 10 + j * 11), (ix + 20, iy - 10 + j * 11)], fill=(160, 160, 170), width=2)
        tw = d.textlength(name, font=geneva(20))
        d.rectangle([ix - tw / 2 - 6, iy + 50, ix + tw / 2 + 6, iy + 76], fill=(250, 250, 250))
        d.text((ix, iy + 63), name, font=geneva(20), fill=INK, anchor="mm")
    retitle(im, NOTES, "Notes — day 21")
    return im


def retitle(im, box, title):
    d = ImageDraw.Draw(im)
    x0, y0, x1, _ = box
    d.rectangle([x0 + 80, y0 + 4, x1 - 20, y0 + 34], fill=R.TITLE)
    d.text(((x0 + x1) / 2, y0 + 19), title, font=geneva(19), fill=(110, 110, 110), anchor="mm")


def status(d, fr, ref, ref_name):
    x0, _, x1, y1 = VIEW
    d.rectangle([x0 + 10, y1 - 40, x1 - 10, y1 - 10], fill=(246, 246, 246), outline=(170, 170, 170))
    d.text((x0 + 18, y1 - 25), "Daylight %.2f %%   Heat %s kWh" % (fr["daylight"], "{:,.0f}".format(fr["heat"])),
           font=monaco(20), fill=INK, anchor="lm")
    if ref:
        dd, dh = 100 * (fr["daylight"] / ref["daylight"] - 1), 100 * (fr["heat"] / ref["heat"] - 1)
        d.text((x1 - 18, y1 - 25), "vs %s  %+.0f %% light  %+.0f %% heat" % (ref_name, dd, dh), font=monaco(20),
               fill=(30, 120, 40) if dh < 0 else RED, anchor="rm")


def pick_badge(d, letter, label, a=1.0):
    """Big letter tag in the viewport's top-left corner."""
    if a <= 0:
        return
    x, y = VIEW[0] + 26, VIEW[1] + 92
    c = lerp((198, 201, 205), PICK_COL[letter], a)
    d.ellipse([x, y, x + 64, y + 64], fill=c, outline=(40, 40, 40))
    d.text((x + 32, y + 33), letter, font=geneva(40), fill=(255, 255, 255), anchor="mm")
    d.text((x + 78, y + 33), label, font=geneva(24), fill=lerp((198, 201, 205), INK, a), anchor="lm")


# ------------------------------------------------------------------ the trade-off chart window
H0, H1, D0, D1 = 3400, 8500, 1.3, 3.3


def chart(im, par, t_dots, t_front, pick_on=(), focus=None):
    """t_dots: 0-1 how many dots are in; t_front: 0-1 dim the rest + draw the front; focus: 'A'/'B'/'C'."""
    retitle(im, LOW, "Trade-offs — pareto.json")
    d = ImageDraw.Draw(im, "RGBA")
    gx0, gy0, gx1, gy1 = LOW
    cx0, cy0, cx1, cy1 = gx0 + 100, gy0 + 90, gx1 - 30, gy1 - 90
    d.rectangle([gx0 + 10, gy0 + 46, gx1 - 10, gy1 - 10], fill=R.PANEL, outline=(170, 170, 170))
    d.rectangle([cx0, cy0, cx1, cy1], fill=(250, 250, 250), outline=(120, 120, 120))
    X = lambda h: cx0 + (cx1 - cx0) * (h - H0) / (H1 - H0)
    Y = lambda v: cy1 - (cy1 - cy0) * (v - D0) / (D1 - D0)
    for h in range(4000, 8501, 1000):
        d.line([(X(h), cy0), (X(h), cy1)], fill=R.GRIDC)
        d.text((X(h), cy1 + 16), "{:,}".format(h), font=geneva(17), fill=(70, 70, 70), anchor="mm")
    for v in (1.5, 2.0, 2.5, 3.0):
        d.line([(cx0, Y(v)), (cx1, Y(v))], fill=R.GRIDC)
        d.text((cx0 - 12, Y(v)), "%.1f" % v, font=geneva(17), fill=(70, 70, 70), anchor="rm")
    d.text(((cx0 + cx1) / 2, cy1 + 46), "summer heat on the glass, kWh   (less is better  <)", font=geneva(19),
           fill=INK, anchor="mm")
    d.text((cx0 - 80, cy0 - 30), "daylight %   (more is better  ^)", font=geneva(19), fill=INK, anchor="lm")
    front = set(par["front"])
    ds = par["designs"]
    n = int(len(ds) * min(1, t_dots))
    for x in ds[:n]:
        on = x["n"] in front
        col = (30, 30, 30, 220) if (on or t_front <= 0) else (150, 150, 150, int(220 - 140 * min(1, t_front)))
        r = 4 if not on or t_front <= 0 else 5
        d.ellipse([X(x["heat"]) - r, Y(x["daylight"]) - r, X(x["heat"]) + r, Y(x["daylight"]) + r], fill=col)
    if t_front > 0:
        pts = sorted([x for x in ds if x["n"] in front], key=lambda x: x["heat"])
        k = max(2, int(len(pts) * min(1, t_front * 1.3)))
        d.line([(X(x["heat"]), Y(x["daylight"])) for x in pts[:k]], fill=(150, 40, 20), width=4, joint="curve")
    by_n = {x["n"]: x for x in ds}
    for letter, key in zip("ABC", ("cool", "balanced", "bright")):
        if letter not in pick_on:
            continue
        x = by_n[par["picks"][key]]
        px, py = X(x["heat"]), Y(x["daylight"])
        big = focus == letter
        r = 26 if big else 18
        d.ellipse([px - r, py - r, px + r, py + r], outline=PICK_COL[letter] + (255,), width=5 if big else 3)
        tx, ty = (px + r + 10, py + 6) if letter != "C" else (px - r - 10, py + 6)
        d.text((tx, ty), "%s  #%d" % (letter, x["n"]), font=geneva(26 if big else 22), fill=PICK_COL[letter],
               anchor="lm" if letter != "C" else "rm")


# ------------------------------------------------------------------ the Hops / LLM window
def wrap(d, text, font, width):
    out, line = [], ""
    for w in text.split():
        t = (line + " " + w).strip()
        if d.textlength(t, font=font) > width and line:
            out.append(line)
            line = w
        else:
            line = t
    return out + ([line] if line else [])


def hops_window(im, sec, t_type, show_check):
    retitle(im, LOW, "Explain — Hops · qwen2.5:7b (local)")
    d = ImageDraw.Draw(im)
    gx0, gy0, gx1, gy1 = LOW
    d.rectangle([gx0 + 10, gy0 + 46, gx1 - 10, gy1 - 10], fill=(252, 247, 160), outline=(170, 160, 80))   # GH panel yellow
    d.rectangle([gx0 + 10, gy0 + 46, gx1 - 10, gy0 + 78], fill=(222, 214, 110))
    d.text((gx0 + 24, gy0 + 62), "Grasshopper → Hops → local LLM → back into the panel", font=monaco(17),
           fill=(60, 55, 20), anchor="lm")
    blocks = []
    for letter, head, body in zip("ABC", sec["Headlines"], sec["Explanations"]):
        blocks.append((letter, head, body))
    total = sum(len(h) + len(b) for _, h, b in blocks) + len(sec["Recommendation"][0])
    budget = int(total * min(1, t_type))
    y = gy0 + 96
    fb, fh = monaco(18), geneva(23)
    for letter, head, body in blocks:
        if budget <= 0:
            break
        d.ellipse([gx0 + 24, y, gx0 + 56, y + 32], fill=PICK_COL[letter])
        d.text((gx0 + 40, y + 16), letter, font=geneva(20), fill=(255, 255, 255), anchor="mm")
        d.text((gx0 + 70, y + 16), head[:budget], font=fh, fill=INK, anchor="lm")
        budget -= len(head)
        y += 40
        shown = body[:max(0, budget)]
        for ln in wrap(d, shown, fb, gx1 - gx0 - 100):
            d.text((gx0 + 70, y), ln, font=fb, fill=(40, 40, 40))
            y += 25
        budget -= len(body)
        y += 14
    if budget > 0:
        rec = sec["Recommendation"][0][:budget]
        for ln in wrap(d, rec, monaco(18), gx1 - gx0 - 60):
            d.text((gx0 + 28, y), ln, font=monaco(18), fill=(150, 40, 20))
            y += 25
    if show_check:
        cy = gy1 - 52
        d.rectangle([gx0 + 10, cy - 10, gx1 - 10, gy1 - 10], fill=(222, 214, 110))
        d.line([(gx0 + 28, cy + 10), (gx0 + 38, cy + 20), (gx0 + 56, cy - 2)], fill=(30, 120, 40), width=5)
        d.text((gx0 + 70, cy + 10), sec["Check"][0], font=monaco(19), fill=(30, 90, 30), anchor="lm")


def wrong_window(im, t):
    """The checker at work: real sentences from an earlier run, and what the fact sheet says."""
    retitle(im, LOW, "Check — what the model wrote vs the facts")
    d = ImageDraw.Draw(im)
    gx0, gy0, gx1, gy1 = LOW
    d.rectangle([gx0 + 10, gy0 + 46, gx1 - 10, gy1 - 10], fill=(250, 250, 250), outline=(170, 170, 170))
    rows = [("Option C", "“twice as much daylight as Option B”", "about half as much again  (+49 %)"),
            ("Option B", "“shading the bottom row under the balcony”", "glass in the TOP row, under the balcony"),
            ("Option A", "“summer heat down by 3,680 kWh”", "3,680 kWh is its total, not a saving")]
    y = gy0 + 76
    for k, (who, said, fact) in enumerate(rows):
        a = ease((t - 0.3 - k * 0.55) / 0.3)
        if a <= 0:
            break
        d.text((gx0 + 30, y), who, font=geneva(22), fill=(110, 110, 110))
        y += 34
        d.text((gx0 + 30, y), said, font=monaco(21), fill=lerp((250, 250, 250), INK, a))
        sw = d.textlength(said, font=monaco(21))
        if a > 0.6:
            d.line([(gx0 + 28, y + 13), (gx0 + 32 + sw, y + 13)], fill=RED, width=4)
            d.text((gx1 - 34, y + 12), "x", font=geneva(30), fill=RED, anchor="rm")
        y += 36
        d.text((gx0 + 30, y), "fact sheet: " + fact, font=monaco(20), fill=lerp((250, 250, 250), (30, 110, 40), a))
        y += 58
    a = ease((t - 2.0) / 0.4)
    if a > 0:
        d.rectangle([gx0 + 24, gy1 - 150, gx1 - 24, gy1 - 26], fill=lerp((250, 250, 250), (232, 241, 222), a),
                    outline=lerp((250, 250, 250), (150, 165, 135), a))
        d.text((gx0 + 44, gy1 - 122), "Fix: the model writes words only.", font=geneva(26), fill=lerp((250, 250, 250), INK, a))
        d.text((gx0 + 44, gy1 - 84), "Python writes every number. A checker rejects", font=geneva(22), fill=lerp((250, 250, 250), (60, 60, 60), a))
        d.text((gx0 + 44, gy1 - 56), "wrong sizes or rows, and retries with a new seed.", font=geneva(22), fill=lerp((250, 250, 250), (60, 60, 60), a))


def canvas_over(im, t_in):
    cap = Image.open(HERE / "media" / "canvas.png").convert("RGB")
    gx0, gy0, gx1, gy1 = LOW
    w = gx1 - gx0 - 20
    h = int(cap.height * w / cap.width)
    cap = cap.resize((w, h), Image.LANCZOS)
    a = ease(t_in / 0.35)
    if a <= 0:
        return
    x, y = gx0 + 10, int(gy0 + (gy1 - gy0 - h) / 2 + (1 - a) * 60)
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rectangle([x + 8, y + 12, x + w + 8, y + h + 12], fill=int(120 * a))
    im.paste((30, 30, 40), mask=sh.filter(ImageFilter.GaussianBlur(12)))
    im.paste(Image.blend(im.crop((x, y, x + w, y + h)), cap, a), (x, y))
    d = ImageDraw.Draw(im)
    label = "the real Grasshopper canvas"
    tw = d.textlength(label, font=geneva(19)) + 24
    d.rounded_rectangle([x + w - tw - 10, y + h - 44, x + w - 10, y + h - 12], 6, fill=(255, 250, 205), outline=(120, 110, 60))
    d.text((x + w - tw / 2 - 10, y + h - 28), label, font=geneva(19), fill=INK, anchor="mm")


# ------------------------------------------------------------------ timeline
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", type=float, nargs="*")
    args = ap.parse_args()
    par, frames, rand, sec = load()
    by_n = {x["n"]: x for x in par["designs"]}
    n_all, n_front = len(par["designs"]), len(par["front"])
    picks = [("A", "cool", "Shaded"), ("B", "balanced", "Balanced"), ("C", "bright", "Bright")]
    BG = desktop()

    def render(t):
        im = BG.copy()
        d = ImageDraw.Draw(im)
        a2 = lambda t0: ease((t - t0 - 0.3) / 0.3)
        if t < T_FRONT:
            fr = rand[int(t * 7) % len(rand)]
            R.notes(d, "%d facades." % n_all, "Which one would you build?", "every design from Day 20's optimiser run · part 2 of 2",
                    a2(T_HOOK))
            R.viewport(im, fr)
            R.command_line(d, "Command: _Open  evaluations.csv")
            status(d, fr, None, "")
            chart(im, par, t / T_FRONT, 0)
        elif t < T_PICKS:
            tf = (t - T_FRONT - 0.6) / 2.2
            R.notes(d, "Plot both scores.", "%d survive." % n_front,
                    "no other facade has more light AND less heat", a2(T_FRONT + 0.6))
            R.viewport(im, frames["start"])
            R.command_line(d, "Command: _ParetoFront  daylight up, heat down")
            status(d, frames["start"], None, "")
            chart(im, par, 1, max(0, tf))
        elif t < T_AI:
            k = min(2, int((t - T_PICKS) / ((T_AI - T_PICKS) / 3)))
            letter, key, word = picks[k]
            fr = frames[key]
            x = by_n[par["picks"][key]]
            line2 = sec["Headlines"][k].rstrip(".") + "."
            subs = ["#%d · %d %% glass · the least heat on the curve" % (x["n"], round(x["wwr"] * 100)),
                    "#%d · %d %% glass · Day 20's winner, the knee of the curve" % (x["n"], round(x["wwr"] * 100)),
                    "#%d · %d %% glass · the most light on the curve" % (x["n"], round(x["wwr"] * 100))]
            R.notes(d, "Option %s." % letter, line2, subs[k], a2(PICK_T[k]))
            R.viewport(im, fr)
            R.command_line(d, "Command: _Reinstate  option %s  (#%d)" % (letter, x["n"]))
            status(d, fr, frames["balanced"] if letter != "B" else frames["start"], "B" if letter != "B" else "start")
            chart(im, par, 1, 1, pick_on="ABC"[:k + 1], focus=letter)
        elif t < T_WRONG:
            R.notes(d, "Then a local AI", "explains it to a client.", "Grasshopper → Hops → qwen2.5:7b, on my laptop",
                    a2(T_AI))
            R.viewport(im, frames["balanced"])
            R.command_line(d, "Command: _Hops  /explain  3 options")
            status(d, frames["balanced"], frames["start"], "start")
            hops_window(im, sec, (t - T_AI - 0.5) / 3.2, t > T_AI + 3.7)
        elif t < T_OUT:
            R.notes(d, "It got the maths wrong.", "So no numbers allowed.", "words from the model · numbers from Python",
                    a2(T_WRONG))
            R.viewport(im, frames["bright"])
            R.command_line(d, "Command: _Check  explanation vs fact sheet")
            status(d, frames["bright"], frames["balanced"], "B")
            wrong_window(im, t - T_WRONG)
        else:
            R.notes(d, "A, B or C?", "Which would you build?", "comment a letter · Day 21 of 100", a2(T_OUT))
            R.viewport(im, frames["balanced"])
            R.command_line(d, "Command: _Save  facade_tradeoffs.gh")
            status(d, frames["balanced"], frames["start"], "start")
            chart(im, par, 1, 1, pick_on="ABC")
            canvas_over(im, t - T_OUT - 0.4)
        return im

    out = HERE / "media"
    out.mkdir(exist_ok=True)
    if args.stills:
        for s in args.stills:
            render(s).save(out / ("still_%04.1f.jpg" % s), quality=90)
        return
    n = int(T_END * FPS)
    ff = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.Popen([ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
                          "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart",
                          str(out / "reel.mp4")], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for i in range(n):
        p.stdin.write(render(i / FPS).tobytes())
    p.stdin.close()
    p.wait()
    render(PICK_T[1] + 1.0).save(out / "reel_cover.jpg", quality=92)
    print("wrote media/reel.mp4 (%d frames) and media/reel_cover.jpg" % n)


if __name__ == "__main__":
    main()
