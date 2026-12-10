"""Reel: the hand-driven point cloud on top, the TouchDesigner network underneath.

    ../day-13-floor-plan-vectoriser/.venv/bin/python make_stack.py TAKE.mov SCREEN.mov OUT.mp4

1080 × 1920, 30 fps. The take is cut down to its best moments. The network panel is a crop of a
screen recording; glowing pulses run along the wires to show the hand data travelling:
webcam → OSC In → Lag → Python → GLSL → 449k instanced points → render.
"""
import subprocess
import sys

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1080, 1920, 30
BG = (14, 13, 12)
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
f_cap = ImageFont.truetype(FONT, 50)
f_small = ImageFont.truetype(FONT, 26)
f_tag = ImageFont.truetype(FONT, 22)
LIGHT, DIM, HOT = (240, 236, 228), (150, 146, 140), (255, 122, 60)

# the take: (start s, end s, caption, which part of the network lights up)
CUTS = [(9.0, 12.5, "I'm stirring a photo with my finger", "all"),
        (29.2, 33.0, "pinch open: the photo lifts into 3D", "pinch"),
        (13.0, 17.5, "point: the room twists like water", "point"),
        (33.0, 37.6, "449k points · webcam → TouchDesigner", "all")]
TAKE_BOX = (100, 170, 880, 1100)         # x, y, w, h of the cloud on the canvas

# the network: crop of the screen recording (in its 3024 × 1964 pixels) and where it goes
CROP = (680, 740, 2320, 1000)            # x, y, w, h
NET_Y = 1390
NET_W = W
NET_H = round(CROP[3] * W / CROP[2])
SCREEN_END = 12.0                        # the recording ends on the screenshot toolbar: stop before it
# node centres in the screen recording, at half resolution (1512 wide)
NODES = {"hands_in": (404, 645), "hands_lag": (489, 645), "live": (575, 645), "live_exec": (660, 645),
         "pos_live": (490, 730), "points": (981, 407), "render": (1412, 446), "cloud": (631, 417)}
PATH = ["hands_in", "hands_lag", "live", "live_exec", "pos_live", "points", "render"]
TAGS = {"hands_in": "hand in (OSC)", "hands_lag": "smooth", "pos_live": "shader moves 449k points",
        "points": "instanced points", "render": "render"}
LIGHT_UP = {"all": PATH, "pinch": ["hands_in", "hands_lag", "live_exec", "pos_live"],
            "point": ["live_exec", "pos_live", "points"]}


BW = 1620                                 # the network is drawn at this width, then a moving view is cut from it
BH = round(BW * NET_H / NET_W)
VIEWS = {"all": ((BW / 2, BH / 2), 1.0)}  # filled in below from the node positions


def node_base(name):
    x, y = NODES[name]
    return ((x * 2 - CROP[0]) * BW / CROP[2], (y * 2 - CROP[1]) * BH / CROP[3])


def _mid(*names):
    pts = [node_base(n) for n in names]
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


VIEWS["pinch"] = (_mid("hands_in", "live_exec", "pos_live"), 2.1)      # zoom onto hand in → Python → shader
VIEWS["point"] = (_mid("pos_live", "points"), 1.45)                   # shader → instanced points


def reader(path, start, dur, w, h, vf=""):
    cmd = [FF, "-v", "error", "-ss", str(start), "-t", str(dur), "-i", path,
           "-vf", (vf + "," if vf else "") + f"fps={FPS},scale={w}:{h}:flags=lanczos",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    n = w * h * 3
    while True:
        b = p.stdout.read(n)
        if len(b) < n:
            break
        yield Image.frombytes("RGB", (w, h), b)


def screen_frames(path):
    cx, cy, cw, ch = CROP
    while True:                                                    # loop the (nearly static) recording
        yield from reader(path, 0, SCREEN_END, BW, BH, f"crop={cw}:{ch}:{cx}:{cy}")


def glow_layer(size, pts, color, r):
    g = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(g)
    for (x, y), a in pts:
        d.ellipse((x - r, y - r, x + r, y + r), fill=color + (int(255 * a),))
    return g.filter(ImageFilter.GaussianBlur(r * 0.6))


cam = {"c": VIEWS["all"][0], "z": 1.0}


def network(img, t, mode, k):
    """Glow the nodes of this segment, send a pulse down the wires, and ease a camera onto them."""
    img = img.convert("RGBA")
    lit = LIGHT_UP[mode]
    pulse = 0.55 + 0.45 * np.sin(t * 6)
    img.alpha_composite(glow_layer(img.size, [(node_base(n), k * (0.5 + 0.5 * pulse)) for n in lit], HOT, 44))
    pts = [node_base(n) for n in PATH]
    s = (t / 0.22) % (len(pts) - 1)                                 # one hop every 0.22 s
    trail = []
    for j in range(8):
        ss = s - j * 0.06
        if ss < 0:
            break
        ii, ff = int(ss), ss - int(ss)
        trail.append(((pts[ii][0] + (pts[ii + 1][0] - pts[ii][0]) * ff,
                       pts[ii][1] + (pts[ii + 1][1] - pts[ii][1]) * ff), k * (1 - j / 8)))
    img.alpha_composite(glow_layer(img.size, trail, (255, 230, 200), 15))

    (gx, gy), gz = VIEWS[mode]
    cam["z"] += (gz - cam["z"]) * 0.07
    cam["c"] = (cam["c"][0] + (gx - cam["c"][0]) * 0.07, cam["c"][1] + (gy - cam["c"][1]) * 0.07)
    w, h = BW / cam["z"], BH / cam["z"]
    left = min(max(cam["c"][0] - w / 2, 0), BW - w)
    top = min(max(cam["c"][1] - h / 2, 0), BH - h)
    out = img.resize((NET_W, NET_H), Image.LANCZOS, box=(left, top, left + w, top + h))

    d = ImageDraw.Draw(out)                                         # labels at a constant size, after the zoom
    placed = []
    for n in lit:
        if n not in TAGS:
            continue
        bx, by = node_base(n)
        x, y = (bx - left) * NET_W / w, (by - top) * NET_H / h
        tw = d.textlength(TAGS[n], font=f_tag)
        tx = min(max(x - tw / 2, 8), NET_W - tw - 8)
        ty = y + 22 * cam["z"] + 6
        for px, py, pw in placed:                                   # nudge down past a label it would overlap
            if abs(ty - py) < 34 and tx < px + pw + 12 and px < tx + tw + 12:
                ty = py + 34
        if ty > NET_H - 34:
            ty = y - 22 * cam["z"] - 36
        placed.append((tx, ty, tw))
        d.rounded_rectangle((tx - 8, ty - 3, tx + tw + 8, ty + 28), 6, fill=(20, 18, 16, int(230 * k)))
        d.text((tx, ty), TAGS[n], font=f_tag, fill=HOT + (int(255 * k),))
    return out.convert("RGB")


def main(take, screen, out):
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "19",
                            "-maxrate", "12M", "-bufsize", "12M", "-preset", "slow", "-movflags", "+faststart", out],
                           stdin=subprocess.PIPE)
    scr = screen_frames(screen)
    x0, y0, tw, th = TAKE_BOX
    t_all, cover = 0.0, None
    for ci, (a, b, cap, mode) in enumerate(CUTS):
        n = round((b - a) * FPS)
        for fi, fr in enumerate(reader(take, a, b - a, tw, th)):
            if fi >= n:
                break
            t = fi / FPS
            k = min(1.0, t / 0.25, (b - a - t) / 0.25)          # fade captions and glows at each cut
            canvas = Image.new("RGB", (W, H), BG)
            canvas.paste(fr, (x0, y0))
            d = ImageDraw.Draw(canvas)
            d.text((56, 92), "DAY 17 / 100  ·  HAND TRACKING → TOUCHDESIGNER", font=f_small, fill=DIM)
            if fi < 2 and ci > 0:                               # a 2-frame flash on each cut
                canvas = Image.blend(canvas, Image.new("RGB", (W, H), (255, 246, 236)), 0.35 if fi == 0 else 0.15)
                d = ImageDraw.Draw(canvas)
            cw = d.textlength(cap, font=f_cap)
            col = tuple(int(BG[j] + (LIGHT[j] - BG[j]) * k) for j in range(3))
            d.text(((W - cw) / 2, 1296), cap, font=f_cap, fill=col)
            net = network(next(scr), t_all, mode, max(k, 0.25))
            canvas.paste(net, (0, NET_Y))
            d.line((0, NET_Y - 1, W, NET_Y - 1), fill=(60, 56, 52), width=2)
            if ci == 0 and fi == 45:
                cover = canvas.copy()
            enc.stdin.write(canvas.tobytes())
            t_all += 1 / FPS
    enc.stdin.close()
    enc.wait()
    cover.save(out.rsplit(".", 1)[0] + "_cover.jpg", quality=90)
    print(f"{out}: {t_all:.1f} s")


if __name__ == "__main__":
    main(*sys.argv[1:4])
