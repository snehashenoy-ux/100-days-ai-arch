"""frames/f_000..299.png (from td_timeline.py) → media/clip.mp4 (1080 × 1350, 30 fps, loops).

    ../day-13-floor-plan-vectoriser/.venv/bin/python make_clip.py --web ../../snehashenoy-ux.github.io/media/d17.mp4

TouchDesigner's non-commercial licence caps renders at 1280 px, so frames come out 1024 × 1280
and are scaled up here. Overlays stay small: the particles are the content.
"""
import argparse
import subprocess
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1350, 30
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
f_tiny = ImageFont.truetype(FONT, 22)
f_cap = ImageFont.truetype(FONT, 30)
LIGHT, DIM = (236, 232, 224), (150, 146, 140)
CAPS = [(0.0, 1.3, "a street in Barcelona, one photo"),
        (1.3, 4.0, "depth from that one image  ·  421,500 points"),
        (4.0, 7.4, "the street drifts apart, back to front"),
        (7.4, 10.0, "and settles back into the photo")]


def caption(s):
    for a, b, text in CAPS:
        if a <= s < b:
            k = min(1.0, (s - a) / 0.35, (b - s) / 0.35)
            return text, max(0.0, k)
    return "", 0.0


def mix(c, bg, k):
    return tuple(int(bg[j] + (c[j] - bg[j]) * k) for j in range(3))


def decorate(img, f):
    im = img.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(im)
    s = f / FPS
    photo = s < 1.2 or s > 9.6                         # over the photo the text needs a shadow
    for dx, dy, col in ([(2, 2, (0, 0, 0))] if photo else []) + [(0, 0, None)]:
        d.text((56 + dx, 52 + dy), "DAY 17 / 100  ·  ONE PHOTO → POINT CLOUD → TOUCHDESIGNER",
               font=f_tiny, fill=col or (LIGHT if photo else DIM))
    text, k = caption(s)
    if text:
        bg = (14, 13, 12)
        for dx, dy, col in ([(2, 2, (0, 0, 0))] if photo else []) + [(0, 0, None)]:
            d.text((56 + dx, H - 96 + dy), text, font=f_cap, fill=col or (LIGHT if photo else mix(LIGHT, bg, k)))
    return np.asarray(im)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default="frames")
    ap.add_argument("--out", default="media/clip.mp4")
    ap.add_argument("--web", default=None)
    a = ap.parse_args()
    out = Path(a.out)
    out.parent.mkdir(exist_ok=True)

    def enc(path, w, h, crf, maxrate):       # particle noise barely compresses: cap the bitrate
        return subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-y", "-f", "rawvideo",
                                 "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                 "-vf", f"scale={w}:{h}:flags=lanczos", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                                 "-crf", str(crf), "-maxrate", maxrate, "-bufsize", maxrate, "-preset", "slow", "-movflags", "+faststart", str(path)],
                                stdin=subprocess.PIPE)
    procs = [enc(out, W, H, 20, "8M")] + ([enc(a.web, 720, 900, 26, "2500k")] if a.web else [])
    files = sorted(Path(a.frames).glob("f_*.png"))
    cover = None
    for i, p in enumerate(files):
        fr = decorate(Image.open(p).convert("RGB"), i)
        if i == 175:
            cover = fr
        for pr in procs:
            pr.stdin.write(fr.tobytes())
    Image.fromarray(cover).save(out.with_name("clip_cover.jpg"), quality=90)
    for pr in procs:
        pr.stdin.close()
        pr.wait()
    print(f"{out}: {len(files)} frames, {len(files) / FPS:.1f} s")


if __name__ == "__main__":
    main()
