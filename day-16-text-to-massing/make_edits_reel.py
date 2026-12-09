"""frames_edits/ (from rhino_edits.py) + media/edits.json → media/reel_edits.mp4 (1080 × 1350, 30 fps).

    ../day-13-floor-plan-vectoriser/.venv/bin/python make_edits_reel.py --web ../../snehashenoy-ux.github.io/media/d16.mp4

Hook (the whole chain fast-forwarded) → the sentence types out, the bar grows → four edits: the
changed words are selected and retyped, the building morphs → the first prompt's answer to
"a slender tower, 30 storeys" (grey, wrong) is corrected.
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
INK, GREY = (28, 28, 28), (120, 116, 110)
RED, GREEN = (196, 72, 58), (52, 130, 84)
TXT = {"bar": (196, 150, 40), "courtyard": (204, 112, 84), "tower": (84, 122, 186)}
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
MONO = "/System/Library/Fonts/Menlo.ttc"
f_title = ImageFont.truetype(FONT, 30)
f_tiny = ImageFont.truetype(FONT, 21)
f_sent = ImageFont.truetype(FONT, 50)
f_mono = ImageFont.truetype(MONO, 25)
f_badge = ImageFont.truetype(FONT, 30)
f_hook = ImageFont.truetype(BOLD, 62)
SCALE, OY = 0.86, 128
OX = int((W - W * SCALE) / 2)
SX, SY, LH = 64, 150, 64                          # sentence position, line height

E = json.loads(Path("media/edits.json").read_text())
STEPS = E["steps"]


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


# ── frames ────────────────────────────────────────────────────────────────────
_ramp = {}


def edge_fade(h, w):
    if (h, w) not in _ramp:
        y = np.arange(h, dtype=np.float32)
        x = np.arange(w, dtype=np.float32)
        top = np.clip((y - 60) / 140, 0, 1)
        side = np.clip(x / 60, 0, 1) * np.clip((w - 1 - x) / 60, 0, 1)
        _ramp[(h, w)] = top[:, None, None] * side[None, :, None]
    return _ramp[(h, w)]


_cache = {}


def frame(F, seg, i):
    key = (seg, i)
    if key not in _cache:
        if len(_cache) > 40:
            _cache.clear()
        im = Image.open(F / f"seg{seg}_{i:03d}.png").convert("RGBA")
        im = np.asarray(im.resize((int(W * SCALE), int(H * SCALE)), Image.LANCZOS), np.float32)
        out = np.empty((H, W, 3), np.float32)
        out[:] = BG
        h, w = im.shape[:2]
        a = im[..., 3:4] / 255 * edge_fade(h, w)
        hh = min(h, H - OY)
        reg = out[OY:OY + hh, OX:OX + w]
        reg[:] = im[:hh, :, :3] * a[:hh] + reg * (1 - a[:hh])
        _cache[key] = out
    return _cache[key]


def nframes(F, seg):
    return len(list(F.glob(f"seg{seg}_*.png")))


# ── text ──────────────────────────────────────────────────────────────────────
def layout(text):
    """Char index → (line, x). Wraps on spaces at the sentence width."""
    pos, line, x, maxw = [], 0, 0.0, W - 2 * SX
    words = text.split(" ")
    for wi, w in enumerate(words):
        wl = f_sent.getlength(w)
        if x > 0 and x + wl > maxw:
            line, x = line + 1, 0.0
        for k in range(len(w)):
            pos.append((line, x + f_sent.getlength(w[:k])))
        x += wl
        if wi < len(words) - 1:
            pos.append((line, x))
            x += f_sent.getlength(" ")
    return pos


def draw_sentence(d, text, hl=None, hl_col=(255, 226, 140), caret=None):
    """hl = (start, end, fraction of the span highlighted); caret = char index."""
    pos = layout(text)
    if hl and hl[1] > hl[0]:
        a, b, k = hl
        b = a + max(1, int(round((b - a) * k)))
        runs = {}
        for i in range(a, min(b, len(text))):
            ln, x = pos[i]
            x1 = x + f_sent.getlength(text[i])
            r = runs.get(ln)
            runs[ln] = (min(r[0], x), max(r[1], x1)) if r else (x, x1)
        for ln, (x0, x1) in runs.items():
            y = SY + ln * LH
            d.rectangle((SX + x0 - 3, y + 4, SX + x1 + 3, y + LH - 2), fill=hl_col)
    for i, ch in enumerate(text):
        ln, x = pos[i]
        d.text((SX + x, SY + ln * LH), ch, font=f_sent, fill=INK)
    if caret is not None:
        if caret < len(text):
            ln, x = pos[caret]
        elif text:
            ln, x = pos[-1]
            x += f_sent.getlength(text[-1])
        else:
            ln, x = 0, 0
        y = SY + ln * LH
        d.rectangle((SX + x + 1, y + 8, SX + x + 4, y + LH - 6), fill=INK)
    return (max(p[0] for p in pos) + 1) if pos else 1


def diff(a, b):
    """Word-aligned changed span: (prefix length, old middle, new middle)."""
    p = 0
    while p < min(len(a), len(b)) and a[p] == b[p]:
        p += 1
    p = a.rfind(" ", 0, p) + 1 if p < len(a) or p < len(b) else p
    s = 0
    while s < min(len(a), len(b)) - p and a[-1 - s] == b[-1 - s]:
        s += 1
    while s > 0 and not (a[len(a) - s] in " ," or a[len(a) - s - 1] == " "):
        s -= 1
    return p, a[p:len(a) - s], b[p:len(b) - s]


def summary(st):
    p, s = st["params"], st["stats"]
    L, Wd = s["footprint_m"]
    out = f"→ {p['shape']} · {s['floors']} floors · {max(L, Wd):.0f} × {min(L, Wd):.0f} m"
    if p["setback_every"]:
        out += f" · terraces to {p['facing']}"
    elif p["shape"] != "tower":
        out += f" · faces {p['facing']}"
    return out


# ── overlays ──────────────────────────────────────────────────────────────────
def overlay(img, st):
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    if st.get("hook") is not None:
        k = st["hook"]
        d.text((SX, 150), "Change one word.", font=f_hook, fill=INK)
        d.text((SX, 226), "Watch the building change.", font=f_hook, fill=tuple(int(BG[j] + (INK[j] - BG[j]) * k) for j in range(3)))
    else:
        d.text((SX, 44), "DAY 16 / 100  ·  TEXT → MASSING IN GRASSHOPPER", font=f_tiny, fill=GREY)
    if "text" in st:
        n_lines = draw_sentence(d, st["text"], st.get("hl"), st.get("hl_col", (255, 226, 140)), st.get("caret"))
        y = SY + n_lines * LH + 10
        if st.get("summary"):
            sm, col, k = st["summary"]
            c = tuple(int(BG[j] + (col[j] - BG[j]) * k) for j in range(3))
            d.text((SX + 2, y), sm, font=f_mono, fill=c)
        if st.get("badge"):
            txt, col, k = st["badge"]
            y2 = y + 44
            c = tuple(int(BG[j] + (col[j] - BG[j]) * k) for j in range(3))
            w = f_badge.getlength(txt)
            d.rounded_rectangle((SX, y2, SX + w + 28, y2 + 48), 10, fill=c)
            d.text((SX + 14, y2 + 6), txt, font=f_badge, fill=(255, 255, 255))
    d.text((SX, H - 62), "a local LLM (qwen2.5) picks 11 numbers  ·  Python builds the floors  ·  Rhino renders",
            font=f_tiny, fill=GREY)
    return np.asarray(im)


# ── timeline ──────────────────────────────────────────────────────────────────
def colour_of(st):
    return GREY if st["version"] == "v1" else TXT[st["params"]["shape"]]


def timeline(F):
    segs = [nframes(F, j) for j in range(len(STEPS))]
    # 1. hook: the whole chain fast-forwarded, 1.5 s
    allf = [(j, i) for j in range(len(STEPS)) for i in range(segs[j])]
    pick = [allf[int(k * (len(allf) - 1) / 44)] for k in range(45)]
    for k, (j, i) in enumerate(pick):
        yield frame(F, j, i), {"hook": ease(k / 12)}
    for k in range(6):                                           # quick dip to the background
        yield frame(F, 0, 0) * 0 + np.array(BG, np.float32), {}
    # 2. the first sentence types out, the bar grows
    s0 = STEPS[0]
    text = s0["text"]
    empty = frame(F, 0, 0)
    for k in range(28):
        yield empty, {"text": text[:int(len(text) * ease(k / 24))], "caret": int(len(text) * ease(k / 24))}
    for i in range(segs[0]):
        yield frame(F, 0, i), {"text": text, "summary": (summary(s0), colour_of(s0), ease(i / 10))}
    last = frame(F, 0, segs[0] - 1)
    for _ in range(10):
        yield last, {"text": text, "summary": (summary(s0), colour_of(s0), 1)}
    # 3. edits; the last two steps are the v1 answer and its correction
    prev = s0
    for j in range(1, len(STEPS)):
        st = STEPS[j]
        if st["text"] != prev["text"]:
            p, old, new = diff(prev["text"], st["text"])
            for k in range(9):                                       # select the old words
                yield last, {"text": prev["text"], "hl": (p, p + len(old), ease((k + 1) / 7)),
                             "summary": (summary(prev), colour_of(prev), 1 - k / 9)}
            n = max(len(new), 1)
            n_type = max(8, int(n * 0.9))
            for k in range(n_type + 2):                              # type the new ones
                m = min(n, int(n * (k + 1) / n_type))
                t = prev["text"][:p] + new[:m] + prev["text"][p + len(old):]
                yield last, {"text": t, "hl": (p, p + m, 1), "hl_col": (255, 240, 200), "caret": p + m}
        badge = None
        for i in range(segs[j]):
            k = ease(i / max(segs[j] - 8, 1))
            info = {"text": st["text"], "summary": (summary(st), colour_of(st), k)}
            if st["version"] == "v1":
                info["badge"] = ("✗  my first prompt ignored “slender” and “30”", RED, ease((i - 14) / 8))
            elif prev["version"] == "v1":
                info["badge"] = ("✓  3 prompt rewrites + a keyword check", GREEN, k)
            badge = info.get("badge")
            yield frame(F, j, i), info
        last = frame(F, j, segs[j] - 1)
        hold = 40 if st["version"] == "v1" else (24 if prev["version"] == "v1" else 10)
        for _ in range(hold):
            yield last, {"text": st["text"], "summary": (summary(st), colour_of(st), 1),
                         "badge": (badge[0], badge[1], 1) if badge else None}
        prev = st
    # 4. hold on the final tower
    for k in range(36):
        yield last, {"text": prev["text"], "summary": (summary(prev), colour_of(prev), 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="frames_edits")
    ap.add_argument("--out", default="media/reel_edits.mp4")
    ap.add_argument("--web", default=None, help="also write a 720 × 900 copy here")
    a = ap.parse_args()
    out = Path(a.out)

    def enc(path, w, h, crf):
        return subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo",
                                 "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                 "-vf", f"scale={w}:{h}:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                                 "-crf", str(crf), "-preset", "slow", "-movflags", "+faststart", str(path)],
                                stdin=subprocess.PIPE)
    procs = [enc(out, W, H, 18)] + ([enc(a.web, 720, 900, 26)] if a.web else [])
    n, cover = 0, None
    for img, st in timeline(Path(a.frames)):
        f = overlay(img, st)
        if st.get("hook") is not None and n == 30:
            cover = f
        for p in procs:
            p.stdin.write(f.tobytes())
        n += 1
    Image.fromarray(cover if cover is not None else f).save(out.with_name("reel_edits_cover.jpg"), quality=90)
    for p in procs:
        p.stdin.close()
        p.wait()
    print(f"{out}: {n} frames, {n / FPS:.1f} s")


if __name__ == "__main__":
    main()
