"""The still for the post: the question, the cited answer, and the cited pages cropped to the evidence.

    .venv/bin/python make_media.py                     # → media/answer.jpg + media/card.jpg (asks once, caches out/answer.json)
    .venv/bin/python make_media.py "another question"
"""
import io
import json
import sys
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import rag
from highlight import page_image

Q = " ".join(sys.argv[1:]) or "Minimum stair width in housing?"
CACHE = rag.HERE / "out" / "answer.json"
BG, LIGHT, DIM, GREEN, PANEL = (14, 13, 12), (240, 236, 228), (150, 146, 140), (84, 214, 110), (26, 25, 23)
FONT = "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"
BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
ITAL = "/System/Library/Fonts/Supplemental/Arial Italic.ttf"


def font(size, kind=""):
    return ImageFont.truetype({"b": BOLD, "i": ITAL}.get(kind, FONT), size)


def result():
    if CACHE.exists():
        r = json.loads(CACHE.read_text())
        if r["question"] == Q:
            return r
    r = rag.ask(Q)
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r


def evidence_crop(png, w_out, h_out):
    """Crop a rendered page to a w_out × h_out frame centred on its green marks."""
    im = Image.open(io.BytesIO(png)).convert("RGB")
    a = np.asarray(im).astype(int)
    mark = np.array([0.55 * 255 + 0.45 * g for g in GREEN])          # a highlighted number on white paper
    num = (np.abs(a - mark).max(-1) < 22)
    ys = np.where(num.sum(1) > 6)[0]
    if not len(ys):                                                     # no number: centre on any green
        ys = np.where(((a[..., 1] - a[..., 0] > 40) & (a[..., 1] - a[..., 2] > 40)).any(1))[0]
    cy = int(ys.min() + (ys.max() - ys.min()) * 0.5) if len(ys) else im.height // 3
    cw = int(im.width * 0.90)                                   # page width minus margins
    ch = round(cw * h_out / w_out)
    top = max(0, min(im.height - ch, cy - ch // 3))                    # the number a third of the way down
    left = (im.width - cw) // 2
    return im.crop((left, top, left + cw, top + ch)).resize((w_out, h_out), Image.LANCZOS)


def draw_rich(d, xy, text, f, width, fill=LIGHT, chip_font=None):
    """Wrap text; [p. N] citations become green chips."""
    x0, y = xy
    x = x0
    line_h = f.size + 16
    for word in text.replace("*", "").split(" "):
        chip = word.startswith("[p.") or (word.endswith("]") and word[:-1].replace(".", "").isdigit())
        if chip:
            continue
        w = d.textlength(word + " ", font=f)
        if x + w > x0 + width:
            x, y = x0, y + line_h
        d.text((x, y), word, font=f, fill=fill)
        x += w
    return x, y, line_h


def main():
    r = result()
    W, H, M = 2400, 1350, 90
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    d.text((M, 70), "DAY 19 / 100  ·  ASK THE BUILDING CODE", font=font(30), fill=DIM)
    d.text((M, 120), "Chat with Spain's building code. Every answer cites its page.", font=font(56, "b"), fill=LIGHT)

    # left: question, answer, quote
    LW = 1040
    y = 260
    qf = font(40, "b")
    d.rounded_rectangle((M, y, M + LW, y + 96), 18, fill=PANEL)
    d.text((M + 34, y + 24), r["question"], font=qf, fill=LIGHT)
    y += 140
    af = font(38)
    for sent in [s.strip() for s in r["answer"].replace("].", "]|").split("|") if s.strip()]:
        body = sent.rsplit("[", 1)
        text, cite = body[0].strip().rstrip("."), ("[" + body[1]) if len(body) > 1 else ""
        lines = textwrap.wrap(text.replace("*", "") + ".", 46)
        for i, ln in enumerate(lines):
            d.text((M, y), ln, font=af, fill=LIGHT)
            if i == len(lines) - 1 and cite:
                cx = M + d.textlength(ln + "  ", font=af)
                lab = cite.strip("[]. ")
                cw = d.textlength(lab, font=font(30, "b")) + 28
                d.rounded_rectangle((cx, y + 2, cx + cw, y + 46), 10, fill=(32, 58, 42))
                d.text((cx + 14, y + 7), lab, font=font(30, "b"), fill=(126, 226, 160))
            y += 54
        y += 18
    if r["quote"]:
        y += 10
        q = r["quote"].rsplit("[", 1)[0].strip()
        if " | " in q:
            cells = [x.strip() for x in q.split(" | ")]
            q = " · ".join(x for i, x in enumerate(cells) if x and (i == 0 or x != cells[i - 1]))
        lines = textwrap.wrap(f"«{q}»", 58)
        d.rectangle((M, y, M + 5, y + 46 * len(lines) - 6), fill=GREEN)
        for ln in lines:
            d.text((M + 30, y), ln, font=font(32, "i"), fill=(207, 201, 191))
            y += 46
        d.text((M + 30, y + 8), "the sentence it answered from, as written in the code", font=font(24), fill=DIM)
    d.text((M, H - 92), f"CTE DB-SUA · 47 pages · {len(r['passages'])} passages retrieved · "
                        f"nomic-embed-text + Chroma + {rag.LLM}, all local", font=font(26), fill=DIM)

    # right: the cited pages, cropped to what's highlighted
    pages = r["pages"][:2] or [r["passages"][0]["page"]]
    pages.sort(key=lambda p: r["answer"].find(f"p. {p}"))         # in the order the answer cites them
    RX = M + LW + 80
    RW = W - RX - M
    ph = (H - 260 - 150 - 60 * (len(pages) - 1)) // len(pages)
    y = 260
    for pno in pages:
        im = evidence_crop(page_image(pno, r["passages"], r["answer"], r["quote"], zoom=2.4), RW, ph)
        c.paste(im, (RX, y))
        d.text((RX, y + im.height + 10), f"page {pno}", font=font(26, "b"), fill=GREEN)
        y += im.height + 60
    (rag.HERE / "media").mkdir(exist_ok=True)
    c.save(rag.HERE / "media" / "answer.jpg", quality=92)
    print("media/answer.jpg", c.size, "|", r["answer"])


def card(size=(1440, 1800)):
    """A 4:5 version for the website card: the question, the answer, the first cited page's evidence."""
    r = result()
    W, H = size
    M = 80
    c = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(c)
    d.text((M, 80), "ASK THE BUILDING CODE", font=font(34), fill=DIM)
    d.rounded_rectangle((M, 150, W - M, 260), 20, fill=PANEL)
    d.text((M + 36, 178), r["question"], font=font(50, "b"), fill=LIGHT)
    y = 320
    for sent in [s.strip() for s in r["answer"].replace("].", "]|").split("|") if s.strip()]:
        body = sent.rsplit("[", 1)
        text, cite = body[0].strip().rstrip("."), ("[" + body[1]) if len(body) > 1 else ""
        text = text.replace("*", "").replace(" regardless of the number of people it's designed for", "")
        lines = textwrap.wrap(text + ".", 34)
        for i, ln in enumerate(lines):
            d.text((M, y), ln, font=font(58), fill=LIGHT)
            if i == len(lines) - 1 and cite:
                cx = M + d.textlength(ln + "  ", font=font(58))
                lab = cite.strip("[]. ")
                cw = d.textlength(lab, font=font(40, "b")) + 34
                d.rounded_rectangle((cx, y + 4, cx + cw, y + 64), 12, fill=(32, 58, 42))
                d.text((cx + 17, y + 10), lab, font=font(40, "b"), fill=(126, 226, 160))
            y += 74
        y += 24
    pno = sorted(r["pages"], key=lambda p: r["answer"].find(f"p. {p}"))[0]
    ph = H - y - 140
    im = evidence_crop(page_image(pno, r["passages"], r["answer"], r["quote"], zoom=3.0), W - 2 * M, ph)
    c.paste(im, (M, y + 20))
    d.text((M, H - 100), f"page {pno} · CTE DB-SUA, Spain · all local", font=font(34, "b"), fill=GREEN)
    c.save(rag.HERE / "media" / "card.jpg", quality=92)
    print("media/card.jpg", c.size)


if __name__ == "__main__":
    main()
    card()
