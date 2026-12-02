"""Day 08 · programme chart and the before/after image for the post."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image

from schema import CATEGORIES

COLORS = dict(zip(CATEGORIES, ["#e7603d", "#4f75a4", "#3d6452", "#e0992d", "#64a066", "#784e80", "#8a8f8c"]))


def programme_chart(df: pd.DataFrame, project: str, path: Path) -> None:
    """Horizontal bars, biggest space on top, coloured by category."""
    d = df.sort_values("total_m2")
    h = max(4, 0.32 * len(d) + 1.5)
    fig, ax = plt.subplots(figsize=(9, h), dpi=160)
    labels = [f"{n} ×{c}" if c > 1 else n for n, c in zip(d["name"], d["count"])]
    # Numeric positions: briefs often repeat names ("Storage" twice), and string
    # categories would stack both on one row.
    y = range(len(d))
    bars = ax.barh(y, d["total_m2"], color=[COLORS.get(c, "#8a8f8c") for c in d["category"]])
    ax.set_yticks(list(y), labels)
    for b, v, ok in zip(bars, d["total_m2"], d["verified"]):
        ax.text(b.get_width(), b.get_y() + b.get_height() / 2, f" {v:,.0f}" + ("" if ok else " ?"),
                va="center", fontsize=8)
    ax.set_xlabel("m²")
    ax.set_title(f"{project}\n{len(d)} spaces · {d['total_m2'].sum():,.0f} m²", loc="left", fontsize=11)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    used = [c for c in CATEGORIES if c in set(d["category"])]
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=COLORS[c]) for c in used], labels=used,
              loc="lower right", frameon=False, fontsize=8)
    ax.tick_params(axis="y", labelsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def render_page(pdf: Path, page: int, dpi: int = 110) -> Image.Image | None:
    """PDF page → image. Needs pypdfium2; returns None if it isn't installed."""
    try:
        import pypdfium2 as pdfium
    except ImportError:
        return None
    doc = pdfium.PdfDocument(str(pdf))
    return doc[page - 1].render(scale=dpi / 72).to_pil()


def before_after(pdf: Path, page: int, chart: Path, path: Path) -> None:
    left = render_page(pdf, page)
    if left is None:
        print("  (pip install pypdfium2 for before_after.png)")
        return
    right = Image.open(chart).convert("RGB")
    h = 1200
    left = left.resize((int(left.width * h / left.height), h))
    right = right.resize((int(right.width * h / right.height), h))
    gap = 40
    out = Image.new("RGB", (left.width + right.width + gap, h), "white")
    out.paste(left, (0, 0))
    out.paste(right, (left.width + gap, 0))
    out.save(path)
