"""The OCR attempt, kept so the result can be reproduced.

    .venv/bin/python ocr.py ../day-13-floor-plan-vectoriser/plans/gaylord_apartments.png

Upscales 5×, sharpens, runs easyocr and writes out/ocr.json.
On this scan it reads the title block and nothing else: the room names are
~4 px tall, below what the detector can find even after upscaling.
"""
import argparse
import json
from pathlib import Path

import cv2
import easyocr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("plan")
    ap.add_argument("--scale", type=int, default=5)
    a = ap.parse_args()
    g = cv2.imread(a.plan, cv2.IMREAD_GRAYSCALE)
    S = a.scale
    big = cv2.resize(g, None, fx=S, fy=S, interpolation=cv2.INTER_LANCZOS4)
    big = cv2.addWeighted(big, 1.8, cv2.GaussianBlur(big, (0, 0), 3), -0.8, 0)
    reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    res = reader.readtext(big, text_threshold=0.4, low_text=0.25, link_threshold=0.3, width_ths=0.7, min_size=20)
    hits = [{"box": [[float(p[0]) / S, float(p[1]) / S] for p in box], "text": t, "conf": round(float(c), 3)}
            for box, t, c in res]
    Path("out").mkdir(exist_ok=True)
    Path("out/ocr.json").write_text(json.dumps(hits, indent=1))
    for h in hits:
        print(f"{h['conf']:.2f}  {h['text']}")


if __name__ == "__main__":
    main()
