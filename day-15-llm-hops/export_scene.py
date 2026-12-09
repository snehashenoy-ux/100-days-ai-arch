"""One real LLM run → media/scene.json, which rhino_frames.py and make_reel.py animate.

    .venv/bin/python export_scene.py "a 2-bed flat with a home studio and a small balcony"

Stores both layouts of the same rooms: the programme packed in rows (what /programme returns)
and the plan (what /plan returns), so the reel can morph one into the other.
"""
import json
import sys
import time
from pathlib import Path

import app
import layout


def main():
    brief = sys.argv[1] if len(sys.argv) > 1 else "a 2-bed flat with a home studio and a small balcony"
    model = sys.argv[2] if len(sys.argv) > 2 else app.DEFAULT_MODEL
    t = time.time()
    rooms = app.get_programme(brief, model)
    secs = time.time() - t
    plan = layout.make_plan([(r.name, r.area_m2) for r in rooms])
    print(layout.summary(plan))

    # programme rows, keyed by name (the corridor has no row: it only exists in the plan)
    rows = {r.name: (x, y, w, d) for r, x, y, w, d in app.pack(rooms, 14.0)}
    out = {
        "brief": brief, "model": model, "seconds": round(secs, 1),
        "programme": [{"name": r.name, "area": r.area_m2} for r in rooms],
        "rooms": [{"name": r.name, "kind": r.kind, "area": r.area, "real_area": r.real_area,
                   "outdoor": r.outdoor, "plan": [r.x, r.y, r.w, r.d], "row": rows.get(r.name)}
                  for r in plan.rooms],
        "walls": [list(w) for w in plan.walls],
        "doors": [list(d) for d in plan.doors],
        "footprint": [plan.width, plan.depth],
        "total": round(sum(r.real_area for r in plan.rooms if not r.outdoor), 1),
    }
    Path("media").mkdir(exist_ok=True)
    Path("media/scene.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"media/scene.json  ({secs:.1f} s from {model})")


if __name__ == "__main__":
    main()
