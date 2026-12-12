"""Before / after for every street in streets/, ranked by green view (run segment.py first).

    ../day-05-depth-point-cloud/.venv/bin/python make_compare.py     # → media/before_after.jpg

Each card: the photo as shot, the same photo with the segmentation painted on, and its numbers.
Photos are fitted whole (no cropping), so the picture matches the pixels that were counted.
"""
from PIL import Image, ImageDraw

from make_media import BG, CITY, DIM, GREEN, LIGHT, bar, font, legend, ranked

BOX_W, BOX_H = 440, 600          # each half of a card
GAP, M, COLS = 16, 70, 2
CARD_W, CARD_H = BOX_W * 2 + GAP, BOX_H + 190


def fit(im, w, h):
    s = min(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    c = Image.new("RGB", (w, h), (24, 23, 21))
    c.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return c


def card(r, rank):
    c = Image.new("RGB", (CARD_W, CARD_H), BG)
    c.paste(fit(Image.open(f"streets/{r['name']}.jpg").convert("RGB"), BOX_W, BOX_H), (0, 0))
    c.paste(fit(Image.open(f"out/{r['name']}_overlay.jpg").convert("RGB"), BOX_W, BOX_H), (BOX_W + GAP, 0))
    d = ImageDraw.Draw(c)
    for x, t in [(10, "before"), (BOX_W + GAP + 10, "after")]:
        d.rounded_rectangle((x, 10, x + d.textlength(t, font=font(22)) + 20, 44), 6, fill=(14, 13, 12))
        d.text((x + 10, 12), t, font=font(22), fill=LIGHT)
    y = BOX_H + 22
    d.text((0, y), f"{rank}", font=font(48, True), fill=GREEN if rank == 1 else LIGHT)
    d.text((60, y + 6), CITY[r["name"]], font=font(38, True), fill=LIGHT)
    g = f"{r['greenery']:.1f}% green"
    d.text((CARD_W - d.textlength(g, font=font(44, True)), y), g, font=font(44, True), fill=GREEN)
    bar(d, 0, y + 78, CARD_W, 26, r)
    d.text((0, y + 118), f"sky {r['sky']:.0f}%    cars {r['cars']:.1f}%    people {r['people']:.1f}%    "
                         f"road {r['road']:.0f}%    buildings {r['buildings']:.0f}%", font=font(24), fill=DIM)
    return c


def main():
    res = ranked()
    rows = (len(res) + COLS - 1) // COLS
    W = M * 2 + CARD_W * COLS + 60 * (COLS - 1)
    H = 290 + rows * (CARD_H + 60) + 20
    sheet = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(sheet)
    d.text((M, 60), f"Green View Index · {len(res)} streets, before and after", font=font(60, True), fill=LIGHT)
    d.text((M, 140), "SegFormer-B5 (ADE20K) labels every pixel; ranked by the share that is greenery.",
           font=font(30), fill=DIM)
    legend(d, M, 200, 26, 7, 200)
    for i, r in enumerate(res):
        x = M + (i % COLS) * (CARD_W + 60)
        y = 290 + (i // COLS) * (CARD_H + 60)
        sheet.paste(card(r, i + 1), (x, y))
    sheet.save("media/before_after.jpg", quality=90)
    print("media/before_after.jpg", sheet.size)
    for i, r in enumerate(res):
        print(f"{i + 1:2d}  {CITY[r['name']]:20s} {r['greenery']:5.1f}%")


if __name__ == "__main__":
    main()
