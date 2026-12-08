"""walls.json + rooms.json → DXF in feet, ready for Rhino.

    .venv/bin/python export_dxf.py out/rooms.json --out out/gaylord.dxf

Layers
  A-WALL        walls as closed outlines, true thickness (≈8 in)
  A-WALL-CNTR   wall centrelines (what Day 13 found)
  A-COLS        piers
  A-OUTLINE     building footprint
  A-AREA        room boundaries
  A-AREA-IDEN   room labels: type (from the LLM) + area
"""
import argparse
import json
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

LAYERS = {  # name: ACI colour
    "A-WALL": 7, "A-WALL-CNTR": 8, "A-COLS": 5, "A-OUTLINE": 1, "A-AREA": 3, "A-AREA-IDEN": 2,
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rooms_json")
    ap.add_argument("--out", default="out/gaylord.dxf")
    a = ap.parse_args()
    R = json.loads(Path(a.rooms_json).read_text())
    W = json.loads(Path(R["walls_json"]).read_text())
    s = R["ft_per_px"]
    ox = min(p[0] for p in R["outline_px"])  # origin = building's bottom-left corner
    oy = max(p[1] for p in R["outline_px"])

    def ft(x, y):  # image px (y down) → feet (y up)
        return round((x - ox) * s, 3), round((oy - y) * s, 3)

    doc = ezdxf.new("R2010", setup=True)
    doc.units = ezdxf.units.FT
    doc.header["$INSUNITS"] = 2
    for name, colour in LAYERS.items():
        doc.layers.add(name, color=colour)
    msp = doc.modelspace()

    t = W["wall_thickness"] / 2
    for x1, y1, x2, y2 in W["walls"]:
        msp.add_line(ft(x1, y1), ft(x2, y2), dxfattribs={"layer": "A-WALL-CNTR"})
        if y1 == y2:    # horizontal: rectangle around the centreline
            box = [(x1, y1 - t), (x2, y1 - t), (x2, y1 + t), (x1, y1 + t)]
        elif x1 == x2:  # vertical
            box = [(x1 - t, y1), (x1 + t, y1), (x1 + t, y2), (x1 - t, y2)]
        else:           # the few diagonal fragments stay centreline-only
            continue
        msp.add_lwpolyline([ft(*p) for p in box], close=True, dxfattribs={"layer": "A-WALL"})

    for x, y, w, h in W["columns"]:
        msp.add_lwpolyline([ft(x, y), ft(x + w, y), ft(x + w, y + h), ft(x, y + h)],
                           close=True, dxfattribs={"layer": "A-COLS"})

    msp.add_lwpolyline([ft(*p) for p in R["outline_px"]], close=True, dxfattribs={"layer": "A-OUTLINE"})

    for r in R["rooms"]:
        msp.add_lwpolyline([ft(*p) for p in r["poly_px"]], close=True, dxfattribs={"layer": "A-AREA"})
        cx, cy = ft(*r["centroid_px"])
        big = r["area_ft2"] >= 60
        kind = r.get("type", "ROOM")
        if not big:
            kind = kind[:4]  # CLOS, BATH, HALL: room names don't fit in a closet
        msp.add_text(kind, height=1.2 if big else 0.7, dxfattribs={"layer": "A-AREA-IDEN"}) \
            .set_placement((cx, cy + (0.6 if big else 0.2)), align=TextEntityAlignment.MIDDLE_CENTER)
        if big:
            msp.add_text(f"{r['area_ft2']} SF", height=0.8, dxfattribs={"layer": "A-AREA-IDEN"}) \
                .set_placement((cx, cy - 1.0), align=TextEntityAlignment.MIDDLE_CENTER)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(a.out)
    xs = [ft(*p)[0] for p in R["outline_px"]]
    ys = [ft(*p)[1] for p in R["outline_px"]]
    print(f"{a.out}: {len(W['walls'])} walls, {len(W['columns'])} piers, {len(R['rooms'])} rooms, "
          f"extents {max(xs):.1f} × {max(ys):.1f} ft")


if __name__ == "__main__":
    main()
