"""Day 13 · 9:16 reel. The six pipeline stages morph into each other, printed like a risograph poster.

    .venv/bin/python make_reel.py              # full reel  → media/reel.mp4 + media/reel_cover.jpg
    .venv/bin/python make_reel.py --frames 0,120,300   # stills → out/reel_frames/

Each transition is the real operation, not a crossfade:
  gray → binary      the threshold sweeps down to Otsu
  binary → mask      the line kernel grows 1 → 25 px and the lettering melts away
  mask → skeleton    walls erode to their centrelines
  skeleton → Hough   247 lines draw in, top to bottom
  Hough → merged     a field of pink hairlines wipes across to the final walls + columns
"""
import argparse
import json
import subprocess
from pathlib import Path

import cv2
import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import steps

HERE = Path(__file__).parent
PLAN = HERE / "plans" / "gaylord_apartments.png"
W, H, FPS = 1080, 1920, 30

# risograph palette
BG = np.array([19, 17, 19], np.float32)          # near-black ink
PINK = np.array([244, 164, 184], np.float32)     # fluorescent pink, printed
PINK_HI = np.array([255, 214, 222], np.float32)
PAPER = np.array([231, 227, 219], np.float32)
PINK_T = tuple(int(c) for c in PINK)
PINK_DIM = (150, 98, 112)
PAPER_T = tuple(int(c) for c in PAPER)

MONO = "/System/Library/Fonts/Menlo.ttc"
COND = "/System/Library/Fonts/Avenir Next Condensed.ttc"
f_tiny = ImageFont.truetype(MONO, 15)
f_small = ImageFont.truetype(MONO, 19)
f_mono = ImageFont.truetype(MONO, 24)
f_title = ImageFont.truetype(COND, 92, index=8)     # Heavy
f_stage = ImageFont.truetype(COND, 64, index=8)
f_num = ImageFont.truetype(COND, 230, index=10)     # Ultra Light
f_lab = ImageFont.truetype(COND, 30, index=2)       # Demi Bold

# layout
PANEL = (34, 34, W - 34, 1722)                   # black printed area
PX, PY = 60, 318                                 # plan origin (plan is 960 × 861)
rng = np.random.default_rng(13)


# ───────────────────────── pipeline stages as ink maps (0..1) ─────────────────────────
def build_stages():
    gray = steps.load_gray(PLAN)
    otsu, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    mask, _, _, col_mask = steps.wall_mask(binary)
    thick = steps.wall_thickness(mask)
    skel = steps.skeleton(mask)
    raw = steps.hough(skel)
    walls = steps.merge(steps.snap(raw), line_tol=max(3, round(thick)), gap=12)
    cols = steps.columns(col_mask)
    ink = 1 - gray.astype(np.float32) / 255
    ink = np.clip((ink - 0.2) / 0.65, 0, 1)        # drop the scan's gray paper
    return dict(gray=gray, ink=ink, otsu=otsu, binary=binary, mask=mask, skel=skel,
                raw=raw, walls=walls, cols=cols, thick=thick)


def halftone(ink, pitch=5):
    """Ink map → round-dot screen, drawn at 3× and downsampled for soft edges."""
    s = 3
    h, w = ink.shape
    big = np.zeros((h * s, w * s), np.uint8)
    for y in range(pitch // 2, h, pitch):
        row = ink[y]
        for x in range(pitch // 2, w, pitch):
            v = row[x]
            if v > 0.04:
                r = pitch * s * 0.62 * np.sqrt(v)
                cv2.circle(big, (x * s, y * s), int(r), 255, -1, cv2.LINE_AA)
    return cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA).astype(np.float32) / 255


def lines_layer(shape, segs, t=1):
    img = np.zeros(shape, np.uint8)
    for x1, y1, x2, y2 in segs:
        cv2.line(img, (x1, y1), (x2, y2), 255, t, cv2.LINE_AA)
    return img.astype(np.float32) / 255


def rects_layer(shape, rects):
    img = np.zeros(shape, np.uint8)
    for x, y, w, h in rects:
        cv2.rectangle(img, (x, y), (x + w, y + h), 255, -1)
    return img.astype(np.float32) / 255


# ───────────────────────── print effects ─────────────────────────
def colorize(a, hi=None):
    """Ink alpha → pink on black. Optional `hi` layer printed in the lighter pink on top."""
    out = BG + (PINK - BG) * a[..., None]
    if hi is not None:
        out = out + (PINK_HI - out) * hi[..., None]
    return out


def misregister(rgb, dx=3, dy=1, amt=0.22):
    """A second, slightly offset pass of the pink plate."""
    shifted = np.roll(np.roll(rgb, dy, 0), dx, 1)
    return np.maximum(rgb, BG + (shifted - BG) * amt)


GRAIN = [rng.normal(0, 1, (H, W)).astype(np.float32) for _ in range(6)]
SPECKS = (rng.random((H, W)) > 0.9993).astype(np.float32)
SPECKS = cv2.GaussianBlur(cv2.dilate(SPECKS, np.ones((2, 2))), (3, 3), 0)


def grain(frame, i):
    g = GRAIN[(i // 2) % len(GRAIN)]
    return np.clip(frame + g[..., None] * 9 - SPECKS[..., None] * 60, 0, 255)


def hairline_field(height, width=300, seed=0):
    """The tall pink line-field from the reference poster, used as a wipe."""
    r = np.random.default_rng(seed)
    f = np.zeros((height, width), np.float32)
    for x in range(0, width, 3):
        a = r.uniform(0.25, 1.0) * (0.35 + 0.65 * np.sin(np.pi * x / width))
        y0 = int(r.uniform(0, 0.08) * height)
        y1 = height - int(r.uniform(0, 0.08) * height)
        f[y0:y1, x] = a
        if r.random() < 0.3:
            f[y0:y1, min(width - 1, x + 1)] = a * 0.5
    # horizontal banding like a vertical blind
    band = 0.75 + 0.25 * (np.arange(height) // 6 % 2)
    return f * band[:, None]


FIELD = hairline_field(PANEL[3] - PANEL[1] - 40, 300, seed=5)


# ───────────────────────── static poster layers ─────────────────────────
def text_block(draw, xy, lines, font, fill, spacing=4):
    x, y = xy
    for ln in lines:
        draw.text((x, y), ln, font=font, fill=fill)
        y += font.size + spacing
    return y


def static_base(S):
    img = Image.new("RGB", (W, H), PAPER_T)
    d = ImageDraw.Draw(img)
    d.rectangle(PANEL, fill=tuple(int(c) for c in BG))

    # header: small survey grid (top-left), like the reference's sheet index
    gx0, gy0, gx1, gy1 = 60, 66, 360, 262
    d.rectangle((gx0, gy0, gx1, gy1), outline=PINK_DIM, width=1)
    for i in range(1, 6):
        x = gx0 + i * (gx1 - gx0) // 6
        d.line((x, gy0, x, gy1), fill=PINK_DIM, width=1)
    for i in range(1, 8):
        y = gy0 + i * (gy1 - gy0) // 8
        d.line((gx0, y, gx1, y), fill=PINK_DIM, width=1)
    for i, s in enumerate(["GRAY", "BIN", "MASK", "SKEL", "HOUGH", "WALL"]):
        d.text((gx0 + 4 + i * 50, gy0 + 4), s, font=f_tiny, fill=PINK_T)
    d.text((gx0, gy1 + 8), "SHEET 13 / 100  ·  PIPELINE INDEX", font=f_tiny, fill=PINK_DIM)

    # title block (top-right)
    d.text((392, 52), "FLOOR PLAN", font=f_title, fill=PINK_T)
    d.text((392, 140), "VECTORISER", font=f_title, fill=PINK_T)
    d.text((396, 246), "DAY 13 / 100   ·   PART 1 OF 2   ·   OPENCV → SVG", font=f_small, fill=PINK_DIM)

    # plan frame + registration ticks
    x0, y0, x1, y1 = PX - 8, PY - 8, PX + 960 + 8, PY + 861 + 8
    d.rectangle((x0, y0, x1, y1), outline=PINK_DIM, width=1)
    for (cx, cy) in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
        d.line((cx - 14, cy, cx + 14, cy), fill=PINK_T, width=2)
        d.line((cx, cy - 14, cx, cy + 14), fill=PINK_T, width=2)
    d.text((x0, y1 + 8), "GAYLORD APARTMENTS, LOS ANGELES  ·  WALKER & EISEN, 1924  ·  WIKIMEDIA COMMONS",
           font=f_tiny, fill=PINK_DIM)

    # bottom-right: dense spec text, real numbers from the run
    spec = [
        "VECTORISE.PY  ─────────────────",
        f"input        {S['gray'].shape[1]} x {S['gray'].shape[0]} px",
        f"otsu         t = {int(S['otsu'])}",
        "min_thick    3 px",
        "min_len      25 px  (25x1, 1x25)",
        f"wall         {S['thick']:.1f} px",
        f"hough        {len(S['raw'])} raw lines",
        "snap         ±5°",
        "join         gap < 12 px  (door 19)",
        f"walls        {len(S['walls'])}",
        f"columns      {len(S['cols'])}",
    ]
    text_block(d, (676, 1452), spec, f_tiny, PINK_DIM, spacing=5)

    # bottom paper strip, printed pink on paper
    strip_y = PANEL[3] + 22
    cols = [
        ["OUT/WALLS.SVG", "OUT/WALLS.JSON", "OUT/STEPS.PNG"],
        ["THRESHOLD → MORPHOLOGY", "SKELETON → HOUGHLINESP", "SNAP → CLUSTER → JOIN"],
        ["NEXT · DAY 14", "JSON → DXF → RHINO", "LLM ROOM LABELS"],
        ["@SNEHA.COMPUTES", "SNEHASHENOY-UX.GITHUB.IO", "IAAC BARCELONA"],
    ]
    for i, c in enumerate(cols):
        text_block(d, (52 + i * 254, strip_y), c, f_tiny, (214, 120, 146), spacing=6)
    d.line((52, strip_y - 10, W - 52, strip_y - 10), fill=(214, 120, 146), width=1)
    return np.asarray(img).astype(np.float32)


STAGES = [
    ("01", "GRAY", "cv2.imread(GRAYSCALE)", "the scan as found"),
    ("02", "BINARY", "Otsu threshold", "ink = 1, paper = 0"),
    ("03", "WALL MASK", "thick ≥ 3 px ∧ straight ≥ 25 px", "text, hatch, door swings gone"),
    ("04", "SKELETON", "skeletonize()", "1 px centrelines"),
    ("05", "HOUGH", "cv2.HoughLinesP", "{raw} raw lines"),
    ("06", "MERGED", "snap ±5° · cluster · join < 12 px", "{walls} walls · {cols} columns"),
]
LABEL_BOX = (52, 1205, 1028, 1440)


def stage_label(i, S):
    """Lower-panel label for stage i, as an RGBA layer."""
    num, name, op, res = STAGES[i]
    res = res.format(raw=len(S["raw"]), walls=len(S["walls"]), cols=len(S["cols"]))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((44, 1168), num, font=f_num, fill=PINK_T + (255,))
    d.text((330, 1236), name, font=f_stage, fill=PINK_T + (255,))
    d.text((334, 1318), op, font=f_mono, fill=PAPER_T + (255,))
    d.text((334, 1356), "→ " + res, font=f_mono, fill=PINK_T + (255,))
    # progress: 6 boxes
    for k in range(6):
        x = 336 + k * 46
        box = (x, 1406, x + 34, 1424)
        if k <= i:
            d.rectangle(box, fill=PINK_T + (255,))
        else:
            d.rectangle(box, outline=PINK_DIM + (255,), width=1)
    return np.asarray(img).astype(np.float32)


def ring_layer(angle, t):
    """Small rotating survey ring, bottom-left (like the reference's dial diagrams)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy, r = 190, 1590, 92
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=PINK_T + (255,), width=2)
    d.ellipse((cx - r + 18, cy - r + 18, cx + r - 18, cy + r - 18), outline=PINK_DIM + (255,), width=1)
    for k in range(36):
        a = np.radians(k * 10 + angle)
        r0 = r - (12 if k % 9 == 0 else 6)
        d.line((cx + r0 * np.cos(a), cy + r0 * np.sin(a), cx + r * np.cos(a), cy + r * np.sin(a)),
               fill=PINK_T + (255,), width=1)
    a = np.radians(angle * 2.3)
    d.line((cx, cy, cx + (r - 22) * np.cos(a), cy + (r - 22) * np.sin(a)), fill=(255, 214, 222, 255), width=2)
    d.ellipse((cx - 5, cy - 5, cx + 5, cy + 5), fill=PINK_T + (255,))
    d.text((cx - r, cy + r + 10), f"T+{t:05.2f}s   θ {angle % 360:05.1f}°", font=f_tiny, fill=PINK_DIM + (255,))
    return img


# ───────────────────────── timeline ─────────────────────────
INTRO, HOLD, TRANS, OUTRO = 1.2, 1.3, 1.0, 2.4
SEG = []                                   # (kind, stage_a, stage_b, duration)
SEG.append(("intro", 0, 0, INTRO))
for k in range(6):
    SEG.append(("hold", k, k, HOLD + (0.3 if k == 0 else 0)))
    if k < 5:
        SEG.append(("trans", k, k + 1, TRANS))
SEG.append(("outro", 5, 5, OUTRO))
TOTAL = sum(s[3] for s in SEG)
NFRAMES = int(round(TOTAL * FPS))


def locate(t):
    acc = 0.0
    for kind, a, b, dur in SEG:
        if t < acc + dur:
            return kind, a, b, (t - acc) / dur
        acc += dur
    kind, a, b, _ = SEG[-1]
    return kind, a, b, 1.0


def ease(x):
    return x * x * (3 - 2 * x)


class Reel:
    def __init__(self):
        S = self.S = build_stages()
        sh = S["ink"].shape
        self.base = static_base(S)
        self.labels = [stage_label(i, S) for i in range(6)]
        b = S["binary"].astype(np.float32) / 255
        self.faint = b * 0.16
        self.st = [
            halftone(S["ink"]),
            b,
            S["mask"].astype(np.float32) / 255,
            cv2.dilate(S["skel"], np.ones((2, 2), np.uint8)).astype(np.float32) / 255,
            None,  # hough: drawn with progress
            None,  # merged
        ]
        # binary → mask: real openings with a growing kernel
        K = lambda w, h: cv2.getStructuringElement(cv2.MORPH_RECT, (w, h))
        self.open_steps = []
        for L in np.linspace(1, 25, 14).round().astype(int):
            th = 1 if L < 6 else (2 if L < 12 else 3)
            o = cv2.morphologyEx(S["binary"], cv2.MORPH_OPEN, K(th, th))
            hh = cv2.morphologyEx(o, cv2.MORPH_OPEN, K(int(L), 1))
            vv = cv2.morphologyEx(o, cv2.MORPH_OPEN, K(1, int(L)))
            cc = cv2.morphologyEx(S["binary"], cv2.MORPH_OPEN, K(6, 6)) if L >= 12 else 0
            self.open_steps.append(((hh | vv | cc).astype(np.float32) / 255, int(L)))
        # mask → skeleton: erosion by distance
        self.dist = cv2.distanceTransform(S["mask"], cv2.DIST_L2, 3)
        # hough lines sorted top → bottom, each pre-rendered
        self.raw_sorted = sorted(S["raw"], key=lambda s: min(s[1], s[3]))
        self.raw_full = lines_layer(sh, self.raw_sorted, 2)
        t = max(2, round(S["thick"]))
        self.walls_l = lines_layer(sh, S["walls"], t)
        self.cols_l = rects_layer(sh, S["cols"])
        self.walls_sorted = sorted(S["walls"], key=lambda s: min(s[0], s[2]))
        noise = rng.random(sh).astype(np.float32)
        self.dissolve = cv2.GaussianBlur(noise, (0, 0), 1.2)
        self.dissolve = (self.dissolve - self.dissolve.min()) / np.ptp(self.dissolve)

    # each returns (alpha, hi) for the plan area
    def stage(self, k):
        if k == 4:
            return np.maximum(self.faint, self.st[3] * 0.25), self.raw_full
        if k == 5:
            return np.maximum(self.faint, self.cols_l), self.walls_l
        return self.st[k], None

    def plan_layer(self, kind, a, b, p, t):
        if kind == "intro":
            al, hi = self.stage(0)
            reveal = (self.dissolve < ease(np.clip(p * 1.4 - 0.25, 0, 1))).astype(np.float32)
            return al * reveal, None, p
        if kind in ("hold", "outro"):
            return (*self.stage(a), None)
        e = ease(p)
        if a == 0:   # gray → binary: threshold sweeps down to Otsu
            ink = 1 - self.S["gray"].astype(np.float32) / 255
            thr_otsu = 1 - self.S["otsu"] / 255
            thr = 1.0 - (1.0 - thr_otsu) * e
            hard = (ink > thr).astype(np.float32)
            return np.maximum(self.st[0] * (1 - e), hard), None, None
        if a == 1:   # binary → mask: kernel grows
            idx = min(len(self.open_steps) - 1, int(e * len(self.open_steps)))
            return self.open_steps[idx][0], None, None
        if a == 2:   # mask → skeleton: erode by distance
            dmax = 5.0
            eroded = (self.dist >= e * dmax).astype(np.float32)
            return np.maximum(eroded, self.st[3] * e), None, None
        if a == 3:   # skeleton → Hough: draw lines top to bottom
            n = int(e * len(self.raw_sorted))
            hi = lines_layer(self.st[3].shape, self.raw_sorted[:n], 2)
            base = np.maximum(self.faint * e, self.st[3] * (1 - 0.75 * e))
            return base, hi, None
        if a == 4:   # Hough → merged: hairline wipe left → right
            return None, None, p
        raise ValueError

    def frame(self, i):
        t = i / FPS
        kind, a, b, p = locate(t)
        out = self.base.copy()
        sh = self.S["ink"].shape
        al, hi, wipe = self.plan_layer(kind, a, b, p, t)

        if kind == "trans" and a == 4:
            al4, hi4 = self.stage(4)
            al5, hi5 = self.stage(5)
            x = int(ease(p) * (sh[1] + 300)) - 150
            m = (np.arange(sh[1]) < x).astype(np.float32)[None, :]
            al = al5 * m + al4 * (1 - m)
            hi = hi5 * m + hi4 * (1 - m)
            # glitch: slices near the wipe edge slide sideways
            for y0 in range(0, sh[0], 23):
                if rng.random() < 0.35:
                    s = slice(y0, y0 + rng.integers(3, 12))
                    al[s] = np.roll(al[s], rng.integers(-24, 24), axis=1)
                    hi[s] = np.roll(hi[s], rng.integers(-24, 24), axis=1)
        plan = misregister(colorize(al, hi))
        out[PY:PY + sh[0], PX:PX + sh[1]] = plan

        # labels: crossfade during transitions, slide in on intro
        if kind == "trans":
            # old label out, new label in, never both at once; a flicker at the swap like a misprint
            if p < 0.45:
                k, v = a, 1 - ease(p / 0.45)
            else:
                k, v = b, ease((p - 0.45) / 0.55)
            if 0.4 < p < 0.6 and (i % 3 == 0):
                v *= 0.3
            la = self.labels[k][..., 3:] / 255 * v
            out = out * (1 - la) + self.labels[k][..., :3] * la
        else:
            k = a
            alpha = self.labels[k][..., 3:] / 255
            if kind == "intro":
                alpha = alpha * ease(np.clip(p * 2 - 1, 0, 1))
            out = out * (1 - alpha) + self.labels[k][..., :3] * alpha

        ring = np.asarray(ring_layer(t * 40, t)).astype(np.float32)
        ra = ring[..., 3:] / 255
        out = out * (1 - ra) + ring[..., :3] * ra

        # tall hairline field: sweeps on intro and on the Hough → merged wipe, idles at the edge otherwise
        fh, fw = FIELD.shape
        fy = PANEL[1] + 20
        if kind == "intro":
            fx = int(W - ease(p) * (W + fw))
        elif kind == "trans" and a == 4:
            fx = PX + int(ease(p) * (sh[1] + 300)) - 150 - fw // 2
        else:
            fx = None
        if fx is not None:
            x0, x1 = max(0, fx), min(W, fx + fw)
            if x1 > x0:
                f = FIELD[:, x0 - fx:x1 - fx][..., None]
                region = out[fy:fy + fh, x0:x1]
                out[fy:fy + fh, x0:x1] = region + (PINK - region) * f * 0.85

        if kind == "outro":
            out = self.outro_overlay(out, p)
        return grain(out, i).astype(np.uint8)

    def outro_overlay(self, out, p):
        img = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(img, "RGBA")
        e = ease(np.clip(p * 2.2, 0, 1))
        a = int(235 * e)
        # stamp, rotated block of text over the plan
        stamp = Image.new("RGBA", (560, 210), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        sd.rectangle((2, 2, 557, 207), outline=PINK_T + (a,), width=4)
        sd.text((26, 16), f"{len(self.S['walls'])} WALLS", font=f_title, fill=PINK_T + (a,))
        sd.text((30, 120), f"{len(self.S['cols'])} COLUMNS  ·  SVG + JSON", font=f_lab, fill=PINK_T + (a,))
        sd.text((30, 160), "PART 2 → DXF · RHINO · ROOM LABELS", font=f_small, fill=PAPER_T + (a,))
        stamp = stamp.rotate(-6, expand=True, resample=Image.BICUBIC)
        img.paste(stamp, (60, 470), stamp)
        return np.asarray(img).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", help="comma-separated frame numbers to save as PNG instead of rendering")
    ap.add_argument("--out", default=str(HERE / "media" / "reel.mp4"))
    a = ap.parse_args()
    reel = Reel()
    print(f"{TOTAL:.1f}s, {NFRAMES} frames")
    if a.frames:
        d = HERE / "out" / "reel_frames"
        d.mkdir(parents=True, exist_ok=True)
        for n in map(int, a.frames.split(",")):
            Image.fromarray(reel.frame(n)).save(d / f"f{n:04d}.png")
            print("saved", d / f"f{n:04d}.png", locate(n / FPS)[:3])
        return
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-crf", "21", "-maxrate", "12M", "-bufsize", "24M", "-preset", "slow", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cover_at = int((INTRO + HOLD + 0.3 + TRANS * 4 + HOLD * 4 + TRANS + HOLD * 0.6) * FPS)
    for i in range(NFRAMES):
        f = reel.frame(i)
        proc.stdin.write(f.tobytes())
        if i == cover_at:
            Image.fromarray(f).save(out.with_name("reel_cover.jpg"), quality=90)
        if i % 60 == 0:
            print(f"  frame {i}/{NFRAMES}")
    proc.stdin.close()
    proc.wait()
    print("wrote", out)


if __name__ == "__main__":
    main()
