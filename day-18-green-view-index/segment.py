"""Green View Index: segment each street photo and measure % sky, greenery, cars, road, buildings.

    ../day-05-depth-point-cloud/.venv/bin/python segment.py            # streets/*.jpg → out/

SegFormer-B5 trained on ADE20K labels every pixel with one of 150 classes. They're grouped into
six things an urban planner cares about. Writes, per street:
    out/<name>_groups.npy   group index per pixel (0..6), at the photo's size
    out/<name>_overlay.jpg  the photo with the groups painted on
and out/results.json with the percentages, ranked by greenery.
"""
import glob
import json
import os

import numpy as np
import torch
from PIL import Image
from transformers import SegformerForSemanticSegmentation

MODEL = "nvidia/segformer-b5-finetuned-ade-640-640"
LONG = 1024                                    # inference size (long side); logits are upsampled to the photo

# ADE20K class ids → groups. Order matters: it's the stacking order in the bars.
GROUPS = {
    "greenery": [4, 9, 17, 29, 66, 72],        # tree, grass, plant, field, flower, palm
    "sky": [2],
    "cars": [20, 80, 83, 102, 116, 127],       # car, bus, truck, van, minibike, bicycle
    "people": [12],
    "road": [6, 11, 52, 13],                   # road, sidewalk, path, earth
    "buildings": [0, 1, 25, 48, 84, 14, 8, 42, 86, 63],   # wall, building, house, skyscraper, tower,
}                                              # door, window, column, awning, blind
COLORS = {"greenery": (84, 214, 110), "sky": (120, 190, 255), "cars": (255, 112, 64),
          "people": (255, 92, 170), "road": (110, 110, 118), "buildings": (214, 196, 168),
          "other": (40, 38, 36)}
NAMES = list(GROUPS) + ["other"]


def load():
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    m = SegformerForSemanticSegmentation.from_pretrained(MODEL).to(dev).eval()
    return m, dev


def segment(m, dev, im):
    w, h = im.size
    s = LONG / max(w, h)
    sw, sh = round(w * s / 32) * 32, round(h * s / 32) * 32
    x = np.asarray(im.resize((sw, sh), Image.BICUBIC), np.float32) / 255
    x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    x = torch.from_numpy(x.transpose(2, 0, 1)[None].astype(np.float32)).to(dev)
    with torch.no_grad():
        lg = m(pixel_values=x).logits
        lg = torch.nn.functional.interpolate(lg, size=(h, w), mode="bilinear", align_corners=False)
    return lg.argmax(1)[0].cpu().numpy()


def to_groups(cls):
    g = np.full(cls.shape, len(GROUPS), np.uint8)              # default: other
    for i, ids in enumerate(GROUPS.values()):
        g[np.isin(cls, ids)] = i
    return g


def overlay(im, g, a=0.62):
    pal = np.array([COLORS[n] for n in NAMES], np.float32)
    col = pal[g]
    base = np.asarray(im, np.float32)
    al = np.where(g == len(GROUPS), 0.0, a)[..., None]          # "other" (signs, poles, hills) stays unpainted
    return Image.fromarray((base * (1 - al) + col * al).astype(np.uint8))


def main():
    os.makedirs("out", exist_ok=True)
    m, dev = load()
    res = []
    for p in sorted(glob.glob("streets/*.jpg")):
        name = os.path.splitext(os.path.basename(p))[0]
        im = Image.open(p).convert("RGB")
        cls = segment(m, dev, im)
        g = to_groups(cls)
        np.save(f"out/{name}_groups.npy", g)
        overlay(im, g).save(f"out/{name}_overlay.jpg", quality=90)
        pct = {n: round(100 * float((g == i).mean()), 1) for i, n in enumerate(NAMES)}
        top = np.bincount(cls.ravel(), minlength=150)
        res.append({"name": name, "size": im.size, **pct,
                    "top_classes": {m.config.id2label[int(k)].strip(): round(100 * top[k] / cls.size, 1)
                                    for k in np.argsort(-top)[:8]}})
        print(f"{name:12s} " + "  ".join(f"{n} {pct[n]:5.1f}" for n in NAMES))
    res.sort(key=lambda r: -r["greenery"])
    json.dump(res, open("out/results.json", "w"), indent=1)


if __name__ == "__main__":
    main()
