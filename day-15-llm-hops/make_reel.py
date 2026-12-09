"""frames/ (from rhino_frames.py) + media/scene.json → media/reel.mp4 (1080 × 1350, 30 fps).

    ../day-13-floor-plan-vectoriser/.venv/bin/python make_reel.py --web ../../snehashenoy-ux.github.io/media/d15.mp4

Brief typed → the model thinks → rooms pop in → slide into a plan → walls rise → render.
"""
import argparse
import json
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1350, 30
BG = np.array([246, 243, 237], np.float32)
INK, GREY, LIGHT = (28, 28, 28), (120, 116, 110), (205, 200, 192)
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
MONO = "/System/Library/Fonts/Menlo.ttc"
f_title = ImageFont.truetype(FONT, 40)
f_tiny = ImageFont.truetype(FONT, 22)
f_cap = ImageFont.truetype(FONT, 28)
f_brief_big = ImageFont.truetype(FONT, 58)
f_brief = ImageFont.truetype(FONT, 27)
f_mono = ImageFont.truetype(MONO, 26)

S = json.loads(Path("media/scene.json").read_text())
N_ROOMS = len(S["programme"])
CAPS = ["BRIEF  ·  typed into a Grasshopper panel",
        f"PROGRAMME  ·  {N_ROOMS} rooms + areas from {S['model']} in {S['seconds']} s",
        "PLAN  ·  Python lays them out either side of a corridor",
        f"MODEL  ·  {len(S['walls'])} walls, {len(S['doors'])} doors, back in Rhino through Hops",
        f"RENDERED  ·  {S['total']} m², all running locally"]


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def wrap(text, font, width):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if font.getlength(t) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + [cur]


def load(F, name):
    im = np.asarray(Image.open(F / name).convert("RGBA"), np.float32)
    a = im[..., 3:4] / 255
    return im[..., :3] * a + BG * (1 - a)


def push(img, z):
    cw, ch = W / z, H / z
    x0, y0 = (W - cw) / 2, min((H - ch) / 2 + 30, H - ch)   # a little below centre, where the model sits
    return np.asarray(Image.fromarray(img.astype(np.uint8)).resize((W, H), Image.LANCZOS,
                                                                   box=(x0, y0, x0 + cw, y0 + ch)), np.float32)


def card(typed, think=None, done=False):
    """The opening: the brief typed out big, then the model 'thinking'."""
    im = Image.new("RGB", (W, H), tuple(int(v) for v in BG))
    d = ImageDraw.Draw(im)
    lines = wrap("“" + typed, f_brief_big, W - 160)
    y = 470
    for ln in lines:
        d.text((80, y), ln, font=f_brief_big, fill=INK)
        y += 78
    if not done:                                         # caret
        x = 80 + f_brief_big.getlength(lines[-1]) + 6
        d.rectangle((x, y - 70, x + 4, y - 14), fill=INK)
    else:
        d.text((80 + f_brief_big.getlength(lines[-1]) + 4, y - 78), "”", font=f_brief_big, fill=INK)
    if think is not None:
        dots = "." * (1 + int(think * 9) % 3)
        d.text((80, y + 50), f"→ {S['model']}  (Ollama, on this laptop){dots}", font=f_mono, fill=GREY)
        if think >= 1:
            d.text((80, y + 96), f"→ {N_ROOMS} rooms in {S['seconds']} s", font=f_mono, fill=INK)
    return np.asarray(im, np.float32)


def frames(F):
    brief = S["brief"]
    # 1. typing (2.2 s)
    for i in range(66):
        n = int(len(brief) * ease(i / 58))
        yield card(brief[:n]), 0, False
    # 2. thinking (1.0 s)
    for i in range(30):
        yield card(brief, think=min(1.0, i / 22), done=True), 0, False
    last_card = card(brief, think=1.0, done=True)
    grow = sorted(F.glob("grow_*.png"))
    morph = sorted(F.glob("morph_*.png"))
    rise = sorted(F.glob("rise_*.png"))
    # 3. card → rooms popping in
    first = load(F, grow[0].name)
    for i in range(10):
        k = ease(i / 9)
        yield last_card * (1 - k) + first * k, 1, True
    for p in grow:
        yield load(F, p.name), 1, True
    g_last = load(F, grow[-1].name)
    for _ in range(14):
        yield g_last, 1, True
    # 4. rows → plan
    for i, p in enumerate(morph):
        yield load(F, p.name), (1 if i < 8 else 2), True
    m_last = load(F, morph[-1].name)
    for _ in range(24):
        yield m_last, 2, True
    # 5. walls rise, camera tilts
    for i, p in enumerate(rise):
        yield load(F, p.name), (2 if i < 10 else 3), True
    axo, render = load(F, rise[-1].name), load(F, "render.png")
    for _ in range(14):
        yield axo, 3, True
    # 6. render + push in
    for i in range(30):
        k = ease(i / 29)
        yield axo * (1 - k) + render * k, (3 if i < 15 else 4), True
    for i in range(66):
        yield push(render, 1 + 0.06 * ease(i / 65)), 4, True


def decorate(img, cap, show_brief):
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.text((56, 56), "Brief → Plan", font=f_title, fill=INK)
    d.text((58, 112), "DAY 15 / 100  ·  A LOCAL LLM INSIDE GRASSHOPPER", font=f_tiny, fill=GREY)
    if show_brief:
        d.text((58, 160), f"“{S['brief']}”", font=f_brief, fill=(70, 66, 60))
    for i in range(len(CAPS)):
        d.rectangle((58 + i * 34, H - 132, 58 + i * 34 + 22, H - 128), fill=INK if i <= cap else LIGHT)
    d.text((56, H - 108), CAPS[cap], font=f_cap, fill=(50, 48, 45))
    return np.asarray(im)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="frames")
    ap.add_argument("--out", default="media/reel.mp4")
    ap.add_argument("--web", default=None, help="also write a 720 × 900 copy here")
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    def enc(path, w, h, crf):
        return subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo",
                                 "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                 "-vf", f"scale={w}:{h}:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                                 "-crf", str(crf), "-preset", "slow", "-movflags", "+faststart", str(path)],
                                stdin=subprocess.PIPE)
    procs = [enc(out, W, H, 18)] + ([enc(a.web, 720, 900, 26)] if a.web else [])
    n = 0
    for img, cap, show in frames(Path(a.frames)):
        f = decorate(img, cap, show)
        for p in procs:
            p.stdin.write(f.tobytes())
        n += 1
    Image.fromarray(f).save(out.with_name("reel_cover.jpg"), quality=90)
    for p in procs:
        p.stdin.close()
        p.wait()
    print(f"{out}: {n} frames, {n / FPS:.1f} s")


if __name__ == "__main__":
    main()
