"""Day 08 · 9:16 reel from a parsed brief.

    .venv/bin/python make_reel.py briefs/site_gallery.pdf          # reads out/site_gallery/programme.json
    .venv/bin/python make_reel.py briefs/site_gallery.pdf --page 5

Top half: the real PDF page, each room highlighted as it is read.
Bottom half: the same room growing as a bar, then everything sorts by size
and the total is checked against the brief. Style matches the website:
ice-blue ink on blueprint navy, one orange accent.

Writes out/<brief>/reel.mp4 (1080×1920, 30 fps) and reel_cover.jpg.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
W, H, FPS = 1080, 1920, 30
PAPER, INK, DIM, RULE, GRID = (10, 22, 38), (207, 230, 255), (143, 180, 219), (60, 106, 153), (20, 43, 71)
ACC = (255, 107, 61)
DISPLAY = "/System/Library/Fonts/Supplemental/Impact.ttf"   # stand-in for Archivo Black
MONO = "/System/Library/Fonts/Menlo.ttc"                   # stand-in for IBM Plex Mono
MAX_ROWS = 14

f_disp = ImageFont.truetype(DISPLAY, 104)
f_hud = ImageFont.truetype(MONO, 30)
f_lab = ImageFont.truetype(MONO, 25)
f_small = ImageFont.truetype(MONO, 22)
f_total = ImageFont.truetype(DISPLAY, 96)

M = 60                       # side margin
PDF_BOX = (M, 490, W - M, 990)
BAR_TOP, BAR_BOTTOM = 1070, 1440
LABEL_W = 430


def ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def nums(s: str) -> set[float]:
    return {float(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", s)}


# ------------------------------------------------------------------ pdf
def locate(tp, page_h, rows):
    """Find each room on the page: the row band whose text has the room name AND its area."""
    used, out = set(), []
    for r in rows:
        hit = None
        s = tp.search(r["name"], match_case=True, match_whole_word=True)
        while (m := s.get_next()):
            i, _ = m
            if i in used:
                continue
            l, b, _, t = tp.get_charbox(i)
            line = tp.get_text_bounded(left=0, bottom=b - 1, right=10_000, top=t + 1)
            if {round(r["area_m2"], 1), round(r["total_m2"], 1)} & {round(x, 1) for x in nums(line)}:
                used.add(i)
                hit = (l, b, t)
                break
        out.append(hit)
    # Extend each hit to the full text line (name ... 40 m2).
    chars = [tp.get_charbox(k) for k in range(tp.count_chars())]
    boxes = []
    for h in out:
        if h is None:
            boxes.append(None)
            continue
        l, b, t = h
        mid = (b + t) / 2
        on_line = [c for c in chars if c[1] <= mid <= c[3] and c[2] > c[0]]
        boxes.append((min(c[0] for c in on_line), b, max(c[2] for c in on_line), t))
    return boxes


def render_crop(pdf: Path, page: int, boxes):
    doc = pdfium.PdfDocument(str(pdf))
    pg = doc[page - 1]
    pw, ph = pg.get_size()
    found = [b for b in boxes if b]
    pad = 26
    x0, x1 = min(b[0] for b in found) - pad, max(b[2] for b in found) + pad
    y_top, y_bot = max(b[3] for b in found) + pad * 2.6, min(b[1] for b in found) - pad   # pdf coords, y up
    # Fit the crop to the panel's aspect so nothing is distorted.
    bw, bh = PDF_BOX[2] - PDF_BOX[0], PDF_BOX[3] - PDF_BOX[1]
    cw, ch = x1 - x0, y_top - y_bot
    if cw / ch < bw / bh:
        extra = ch * bw / bh - cw
        x0, x1 = x0 - extra / 2, x1 + extra / 2
    else:
        extra = cw * bh / bw - ch
        y_top, y_bot = y_top + extra / 2, y_bot - extra / 2
    scale = 4
    page_img = pg.render(scale=scale).to_pil().convert("RGB")
    m = int(max(pw, ph) * scale)                      # generous white margin
    img = Image.new("RGB", (page_img.width + 2 * m, page_img.height + 2 * m), "white")
    img.paste(page_img, (m, m))
    crop = img.crop((int(x0 * scale) + m, int((ph - y_top) * scale) + m,
                     int(x1 * scale) + m, int((ph - y_bot) * scale) + m))
    k = bw / crop.width
    crop = crop.resize((bw, int(crop.height * k)), Image.LANCZOS).crop((0, 0, bw, bh))

    def to_px(b):
        l, bot, r, t = b
        return (PDF_BOX[0] + (l - x0) * scale * k, PDF_BOX[1] + (y_top - t) * scale * k,
                PDF_BOX[0] + (r - x0) * scale * k, PDF_BOX[1] + (y_top - bot) * scale * k)
    return crop, [to_px(b) if b else None for b in boxes], len(doc)


# ------------------------------------------------------------------ frame pieces
def background() -> Image.Image:
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    for x in range(0, W, 60):
        d.line([(x, 0), (x, H)], fill=GRID)
    for y in range(0, H, 60):
        d.line([(0, y), (W, y)], fill=GRID)
    d.rectangle([24, 24, W - 25, H - 25], outline=RULE, width=2)
    return im


def text(d, xy, s, font, fill=INK, anchor="la", alpha=1.0):
    if alpha <= 0:
        return
    c = tuple(int(PAPER[i] + (fill[i] - PAPER[i]) * alpha) for i in range(3))
    d.text(xy, s, font=font, fill=c, anchor=anchor)


def arrow(d, x, y, w, color):
    d.line([(x, y), (x + w, y)], fill=color, width=10)
    d.polygon([(x + w + 4, y), (x + w - 26, y - 22), (x + w - 26, y + 22)], fill=color)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--page", type=int, help="page to show (default: the one with most rooms)")
    ap.add_argument("--day", default="08")
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()

    out = args.out / args.pdf.stem
    data = json.loads((out / "programme.json").read_text())
    spaces = data["spaces"]
    if args.page:
        page = args.page
    else:
        counts = {}
        for s in spaces:
            counts[s["source_page"]] = counts.get(s["source_page"], 0) + 1
        page = max(counts, key=counts.get)

    # Rooms on the shown page, in reading order; capped so rows stay legible.
    rows = [s for s in spaces if s["source_page"] == page]
    rows = sorted(rows, key=lambda s: -s["total_m2"])[:MAX_ROWS]
    pg = pdfium.PdfDocument(str(args.pdf))[page - 1]
    tp = pg.get_textpage()
    boxes = locate(tp, pg.get_size()[1], rows)
    order = sorted(range(len(rows)), key=lambda i: -(boxes[i][3] if boxes[i] else -1e9))   # top of page first
    rows = [rows[i] for i in order]
    boxes = [boxes[i] for i in order]
    crop, px_boxes, n_pages = render_crop(args.pdf, page, boxes)
    n = len(rows)
    sorted_idx = {i: r for r, i in enumerate(sorted(range(n), key=lambda i: -rows[i]["total_m2"]))}
    vmax = max(r["total_m2"] for r in rows)
    row_h = min(46, (BAR_BOTTOM - BAR_TOP) / n)
    bar_x0, bar_x1 = M + LABEL_W, W - M - 230
    shown_total = sum(r["total_m2"] for r in rows)
    verified = sum(1 for r in rows if r["verified"])
    stated = data.get("stated_total_m2")

    # timeline (seconds)
    T_INTRO, STEP, GROW = 1.6, 0.5, 0.45
    T_SORT = T_INTRO + n * STEP + 0.4
    T_CHECK = T_SORT + 0.9
    T_END = T_CHECK + 3.2
    total_frames = int(T_END * FPS)

    bg = background()
    ff = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                           "-crf", "18", "-movflags", "+faststart", str(out / "reel.mp4")], stdin=subprocess.PIPE)
    last = None
    for f in range(total_frames):
        t = f / FPS
        im = bg.copy()
        d = ImageDraw.Draw(im, "RGBA")

        # header
        text(d, (M, 70), f"DAY {args.day} / 100", f_hud)
        text(d, (W - M, 70), "AI × ARCHITECTURE", f_hud, DIM, anchor="ra")
        a = ease(t / 0.6)
        text(d, (M, 150), "COMPETITION BRIEF", f_disp, alpha=a)
        arrow(d, M + 4, 315, int(110 * a), INK)
        text(d, (M + 150, 262), "AREA SCHEDULE", f_disp, alpha=ease((t - 0.25) / 0.6))
        text(d, (M, 410), "a local LLM reads the PDF so you don't retype it", f_small, DIM, alpha=ease((t - 0.5) / 0.6))

        # before: pdf
        text(d, (M, PDF_BOX[1] - 44), f"BEFORE · {args.pdf.name} · p.{page}/{n_pages}", f_small, DIM)
        pa = ease((t - 0.3) / 0.7)
        if pa > 0:
            panel = Image.blend(Image.new("RGB", crop.size, PAPER), crop, pa)
            im.paste(panel, PDF_BOX[:2])
            d = ImageDraw.Draw(im, "RGBA")
        d.rectangle(PDF_BOX, outline=INK, width=2)
        for i, b in enumerate(px_boxes):
            ti = T_INTRO + i * STEP
            if b is None or t < ti:
                continue
            x0, y0, x1, y1 = b[0] - 8, b[1] - 5, b[2] + 8, b[3] + 5
            if t < ti + STEP and t < T_SORT:          # current row: orange highlight
                d.rectangle([x0, y0, x1, y1], fill=ACC + (70,), outline=ACC + (255,), width=3)
            else:                                     # already read: thin navy tick box
                d.rectangle([x0, y0, x1, y1], outline=PAPER + (150,), width=2)

        # after: bars
        text(d, (M, BAR_TOP - 54), "AFTER · programme.csv", f_small, DIM)
        if t >= T_SORT:
            text(d, (W - M, BAR_TOP - 54), "sorted by area", f_small, DIM, anchor="ra", alpha=ease((t - T_SORT) / 0.4))
        sort_p = ease((t - T_SORT) / 0.8)
        grown = 0.0
        for i, r in enumerate(rows):
            ti = T_INTRO + i * STEP
            g = ease((t - ti) / GROW)
            if g <= 0:
                continue
            slot = i + (sorted_idx[i] - i) * sort_p
            y = BAR_TOP + slot * row_h
            cy = y + row_h / 2
            label = (f"{r['name']} ×{r['count']}" if r["count"] > 1 else r["name"])
            label = label if len(label) <= 26 else label[:25] + "…"
            current = ti <= t < ti + STEP and t < T_SORT
            text(d, (bar_x0 - 18, cy), label, f_lab, ACC if current else INK, anchor="rm", alpha=g)
            v = r["total_m2"] * g
            grown += v
            x1 = bar_x0 + (bar_x1 - bar_x0) * v / vmax
            d.rectangle([bar_x0, y + 6, max(x1, bar_x0 + 2), y + row_h - 6], fill=ACC if current else INK)
            mark = "✓" if r["verified"] else "?"
            text(d, (x1 + 14, cy), f"{v:,.0f} {mark}", f_lab, INK if r["verified"] else ACC, anchor="lm", alpha=g)
        d.line([(bar_x0, BAR_TOP), (bar_x0, BAR_TOP + n * row_h)], fill=INK, width=2)

        # total
        text(d, (M, 1470), "TOTAL", f_small, DIM)
        text(d, (M, 1495), f"{grown:,.0f} m²", f_total)
        ca = ease((t - T_CHECK) / 0.5)
        cx = 440
        if stated:
            ok = abs(shown_total - stated) / stated <= 0.02
            text(d, (cx, 1500), f"brief says {stated:,.0f} m² {'✓' if ok else '≠'}", f_lab,
                 INK if ok else ACC, alpha=ca)
        text(d, (cx, 1540), f"{verified}/{n} rows traced to the PDF", f_lab, INK, alpha=ca)
        text(d, (cx, 1580), "qwen2.5 · runs offline", f_lab, DIM, alpha=ca)
        text(d, (M, 1820), "@sneha.computes", f_small, DIM)
        text(d, (W - M, 1820), "100 days · 1 tool a day", f_small, DIM, anchor="ra")

        ff.stdin.write(im.tobytes())
        last = im
    ff.stdin.close()
    ff.wait()
    last.save(out / "reel_cover.jpg", quality=92)
    print(f"{n} rooms · {T_END:.1f}s → {out / 'reel.mp4'}")


if __name__ == "__main__":
    main()
