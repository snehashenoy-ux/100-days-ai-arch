"""Images for the README.

  out/dxf_preview.png   the DXF as Rhino will see it (rendered with ezdxf + matplotlib)
  out/labels.png        LLM labels vs the truth: green = right, red = wrong, grey = not scored
  out/ocr.png           what easyocr found on the full sheet (title only)
"""
import json
from pathlib import Path

import cv2
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import ezdxf
from ezdxf.addons.drawing import Frontend, RenderContext
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

OUT = Path("out")
R = json.loads((OUT / "rooms.json").read_text())


def dxf_preview():
    doc = ezdxf.readfile(OUT / "gaylord.dxf")
    for name in ("A-WALL-CNTR",):
        doc.layers.get(name).off()
    fig = plt.figure(figsize=(12, 11), dpi=150)
    ax = fig.add_axes([0, 0, 1, 1])
    ctx = RenderContext(doc)
    ctx.set_current_layout(doc.modelspace())
    Frontend(ctx, MatplotlibBackend(ax)).draw_layout(doc.modelspace(), finalize=True)
    fig.savefig(OUT / "dxf_preview.png", facecolor="white")
    plt.close(fig)


def labels():
    gray = cv2.imread(R["source"], cv2.IMREAD_GRAYSCALE)
    S = 2
    img = cv2.resize(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR), None, fx=S, fy=S, interpolation=cv2.INTER_CUBIC)
    img = cv2.addWeighted(img, 0.45, np.full_like(img, 255), 0.55, 0)
    fill = img.copy()
    for r in R["rooms"]:
        if r["type_true"] == "OTHER":
            c = (200, 200, 200)
        elif r["type"] == r["type_true"]:
            c = (120, 200, 120)
        else:
            c = (110, 110, 235)
        cv2.fillPoly(fill, [np.array(r["poly_px"]) * S], c)
    img = cv2.addWeighted(fill, 0.6, img, 0.4, 0)
    for r in R["rooms"]:
        if r["area_ft2"] < 60:
            continue
        x, y = (int(v * S) for v in r["centroid_px"])
        for i, (txt, col) in enumerate([(r["type"], (20, 20, 20)),
                                        ("" if r["type"] == r["type_true"] else f"is {r['type_true']}", (30, 30, 170))]):
            if txt:
                (tw, _), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.42, 1)
                cv2.putText(img, txt, (x - tw // 2, y + i * 16), cv2.FONT_HERSHEY_SIMPLEX, 0.42, col, 1, cv2.LINE_AA)
    lab = R["labelling"]
    head = f"LLM ({lab['model']}) from geometry only: {lab['llm_correct']}/{lab['scored_rooms']} right.  Size rule: {lab['rule_correct']}/{lab['scored_rooms']}."
    cv2.rectangle(img, (0, 0), (img.shape[1], 44), (255, 255, 255), -1)
    cv2.putText(img, head, (16, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (20, 20, 20), 2, cv2.LINE_AA)
    cv2.imwrite(str(OUT / "labels.png"), img)


def ocr():
    hits = json.loads((OUT / "ocr.json").read_text())
    gray = cv2.imread(R["source"], cv2.IMREAD_GRAYSCALE)
    img = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    for h in hits:
        pts = np.array(h["box"], np.int32)
        cv2.polylines(img, [pts], True, (40, 40, 230), 2)
        cv2.putText(img, f"{h['text']} ({h['conf']:.2f})", (int(pts[0][0]), int(pts[0][1]) - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (40, 40, 230), 1, cv2.LINE_AA)
    cv2.imwrite(str(OUT / "ocr.png"), img)


if __name__ == "__main__":
    dxf_preview()
    labels()
    if (OUT / "ocr.json").exists():
        ocr()
