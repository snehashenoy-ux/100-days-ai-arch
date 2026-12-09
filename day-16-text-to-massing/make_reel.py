"""frames/ (from rhino_frames.py) + media/scene.json → media/reel.mp4 (1080 × 1350, 30 fps).

    ../day-13-floor-plan-vectoriser/.venv/bin/python make_reel.py --web ../../snehashenoy-ux.github.io/media/d16.mp4

For each description: it types out, the model answers with numbers, the massing grows floor by floor,
the camera pans to the next plot. Then it pulls back to all three and the line drawing turns into a render.
"""
import argparse
import json
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1350, 30
BG = (246, 243, 237)
INK, GREY, LIGHT = (28, 28, 28), (120, 116, 110), (205, 200, 192)
COLS = [(226, 140, 112), (110, 148, 206), (222, 176, 60)]    # a little deeper than the Rhino colours, for text
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
MONO = "/System/Library/Fonts/Menlo.ttc"
f_title = ImageFont.truetype(FONT, 40)
f_tiny = ImageFont.truetype(FONT, 22)
f_cap = ImageFont.truetype(FONT, 28)
f_prompt = ImageFont.truetype(FONT, 40)
f_list = ImageFont.truetype(FONT, 27)
f_mono = ImageFont.truetype(MONO, 24)
SCALE, OX, OY = 0.8, 108, 262            # where the Rhino frame sits under the text

S = json.loads(Path("media/scene.json").read_text())
ITEMS = S["items"]
CAPS = ["A Hops component in Grasshopper  ·  a local LLM picks 11 numbers",
        "“slender”: a keyword check trims 30 × 18 m to 20 × 18 m",
        "“three storeys” → exactly 3  (the first prompt version ignored this)",
        "3 sentences → 3 massings  ·  all on this laptop"]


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


def summary(it):
    p = it["params"]
    L, Wd = max(p["length_m"], p["width_m"]), min(p["length_m"], p["width_m"])
    s = f"{p['shape']} · {it['stats']['floors']} floors · {L:.0f} × {Wd:.0f} m"
    if p["setback_every"]:
        s += " · stepped all sides" if p["setback_all_sides"] else f" · terraces to {p['facing']}"
    elif p["shape"] != "tower":
        s += f" · faces {p['facing']}"
    return s


_cache = {}


def load(F, name):
    if name not in _cache:
        im = Image.open(F / name).convert("RGBA")
        im = im.resize((int(W * SCALE), int(H * SCALE)), Image.LANCZOS)
        _cache.clear() if len(_cache) > 8 else None
        _cache[name] = np.asarray(im, np.float32)
    return _cache[name]


_ramp = {}


def edge_fade(h):
    """Alpha multiplier per row: fades the frame's top (under the prompt) and bottom (under the caption)."""
    if h not in _ramp:
        y = np.arange(h, dtype=np.float32)
        top = np.clip((y - 20) / 150, 0, 1)
        bot = np.clip((990 - y) / 110, 0, 1)
        x = np.arange(int(W * SCALE), dtype=np.float32)
        side = np.clip(x / 70, 0, 1) * np.clip((x[-1] - x) / 70, 0, 1)
        _ramp[h] = (top * bot)[:, None, None] * side[None, :, None]
    return _ramp[h]


def place(rgba):
    """Composite a scaled Rhino frame onto the page background."""
    out = np.empty((H, W, 3), np.float32)
    out[:] = BG
    h, w = rgba.shape[:2]
    a = rgba[..., 3:4] / 255 * edge_fade(h)
    reg = out[OY:OY + h, OX:OX + w]
    hh = min(h, H - OY)
    reg[:hh] = rgba[:hh, :, :3] * a[:hh] + reg[:hh] * (1 - a[:hh])
    return out


def push(img, z, cy=790):
    cw, ch = W / z, H / z
    x0, y0 = (W - cw) / 2, min(max(cy - ch / 2, 0), H - ch)
    return np.asarray(Image.fromarray(img.astype(np.uint8)).resize((W, H), Image.LANCZOS,
                                                                   box=(x0, y0, x0 + cw, y0 + ch)), np.float32)


def mix(a, b, k):
    return a * (1 - k) + b * k


def frames(F):
    """Yields (image, overlay state)."""
    for i, it in enumerate(ITEMS):
        grow = sorted(F.glob(f"s{i}_grow_*.png"))
        pan = sorted(F.glob(f"s{i}_pan_*.png"))
        for p in pan:
            yield place(load(F, p.name)), {"cap": i}
        empty = place(load(F, grow[0].name))
        text = it["prompt"]
        n_type = max(24, int(len(text) / 1.6))
        for f in range(n_type + 4):
            yield empty, {"cap": i, "item": i, "typed": text[:int(len(text) * min(1, f / n_type))], "caret": True}
        for f in range(20):
            yield empty, {"cap": i, "item": i, "typed": text, "think": f / 19}
        for p in grow:
            yield place(load(F, p.name)), {"cap": i, "item": i, "typed": text, "think": 1, "answer": True}
        last = place(load(F, grow[-1].name))
        for _ in range(22):
            yield last, {"cap": i, "item": i, "typed": text, "think": 1, "answer": True}
    back = sorted(F.glob("back_*.png"))
    for f, p in enumerate(back):
        pen = place(load(F, p.name))
        ren = place(load(F, p.name.replace("back_", "backr_")))
        yield mix(pen, ren, ease((f - 8) / (len(back) - 9))), {"cap": 3, "list": min(1, f / 14)}
    final = place(load(F, back[-1].name.replace("back_", "backr_")))
    for f in range(75):
        yield push(final, 1 + 0.16 * ease(f / 74)), {"cap": 3, "list": 1}


def decorate(img, st):
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.text((56, 52), "Text → Massing", font=f_title, fill=INK)
    d.text((58, 106), "DAY 16 / 100  ·  DESCRIBE A BUILDING, GET A MASSING", font=f_tiny, fill=GREY)
    if "item" in st:
        i, col = st["item"], COLS[st["item"]]
        d.rectangle((58, 166, 92, 200), fill=col)
        d.text((67, 164), str(i + 1), font=f_list, fill=(255, 255, 255))
        lines = wrap("“" + st["typed"] + ("" if st.get("caret") else "”"), f_prompt, W - 200)
        y = 158
        for ln in lines[:2]:
            d.text((112, y), ln, font=f_prompt, fill=INK)
            y += 54
        if st.get("caret"):
            x = 112 + f_prompt.getlength(lines[min(len(lines), 2) - 1]) + 5
            d.rectangle((x, y - 48, x + 3, y - 8), fill=INK)
        if "think" in st:
            it = ITEMS[i]
            if st.get("answer"):
                d.text((112, y + 12), f"→ {summary(it)}   ({it['seconds']} s)", font=f_mono, fill=col)
            else:
                dots = "." * (1 + int(st["think"] * 7) % 3)
                d.text((112, y + 12), f"→ {S['model']}{dots}", font=f_mono, fill=GREY)
    if "list" in st:
        k = st["list"]
        y = 160
        for i, it in enumerate(ITEMS):
            c = tuple(int(BG[j] + (COLS[i][j] - BG[j]) * k) for j in range(3))
            t = tuple(int(BG[j] + (INK[j] - BG[j]) * k) for j in range(3))
            d.rectangle((58, y + 4, 80, y + 26), fill=c)
            d.text((96, y), f"“{it['prompt']}”", font=f_list, fill=t)
            y += 42
    for i in range(len(CAPS)):
        d.rectangle((58 + i * 34, H - 132, 58 + i * 34 + 22, H - 128), fill=INK if i <= st["cap"] else LIGHT)
    d.text((56, H - 108), CAPS[st["cap"]], font=f_cap, fill=(50, 48, 45))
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
    for img, st in frames(Path(a.frames)):
        f = decorate(img, st)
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
