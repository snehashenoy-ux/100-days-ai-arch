"""Frames from rhino_frames.py → media/reel.mp4 (1080 × 1350, 30 fps, ~8.8 s).

    ../day-13-floor-plan-vectoriser/.venv/bin/python make_reel.py frames/ --out media/reel.mp4

Plan (top view) → walls rise while the camera tilts into a shaded axonometric
→ crossfade to the Cycles render → slow push-in.
"""
import argparse
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1350, 30
BG = np.array([246, 243, 237], np.float32)
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
f_title = ImageFont.truetype(FONT, 40)
f_cap = ImageFont.truetype(FONT, 28)
f_tiny = ImageFont.truetype(FONT, 22)
CAPS = ["PLAN  ·  152 walls, 76 rooms, from a 1924 scan",
        "SHADED AXO  ·  walls extruded to 9 ft in Rhino",
        "RENDERED  ·  floors coloured by the LLM's room label"]


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def frames(F):
    def load(name):
        im = np.asarray(Image.open(F / name).convert("RGBA"), np.float32)
        a = im[..., 3:4] / 255
        return im[..., :3] * a + BG * (1 - a)

    def push(img, z):
        cw, ch = W / z, H / z
        x0, y0 = (W - cw) / 2, (H - ch) / 2
        return np.asarray(Image.fromarray(img.astype(np.uint8)).resize((W, H), Image.LANCZOS,
                                                                       box=(x0, y0, x0 + cw, y0 + ch)), np.float32)

    plan, render, axo = load("pen_000.png"), load("render.png"), load("sh_104.png")
    for _ in range(36):                    # 1.2 s plan
        yield plan, 0, 0.0
    for i in range(105):                   # 3.5 s walls rise, camera tilts to the axo
        sh = load(f"sh_{i:03d}.png")
        if i < 30:
            k = ease(i / 29)
            sh = load(f"pen_{i:03d}.png") * (1 - k) + sh * k
        yield sh, (0 if i < 25 else 1), 0.0
    for _ in range(24):                    # 0.8 s hold
        yield axo, 1, 0.0
    for i in range(30):                    # 1.0 s shaded → render
        k = ease(i / 29)
        yield axo * (1 - k) + render * k, (1 if i < 15 else 2), 0.0
    for i in range(70):                    # 2.3 s push in
        yield push(render, 1 + 0.06 * ease(i / 69)), 2, 0.0


def decorate(img, cap):
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.text((56, 56), "Floor plan → Rhino", font=f_title, fill=(28, 28, 28))
    d.text((58, 112), "DAY 14 / 100  ·  GAYLORD APARTMENTS, 1924", font=f_tiny, fill=(120, 116, 110))
    for i in range(3):
        d.rectangle((58 + i * 34, H - 132, 58 + i * 34 + 22, H - 128), fill=(28, 28, 28) if i <= cap else (205, 200, 192))
    d.text((56, H - 108), CAPS[cap], font=f_cap, fill=(50, 48, 45))
    return np.asarray(im)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("frames")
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
    for img, cap, _ in frames(Path(a.frames)):
        f = decorate(img, cap)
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
