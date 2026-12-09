"""Three descriptions → media/scene.json: the massings side by side, for rhino_frames.py.

    .venv/bin/python export_scene.py
"""
import json
import time
from pathlib import Path

import massing

PROMPTS = [
    "mid-rise, stepped terraces facing south, central courtyard",
    "slender residential tower on a corner plot",
    "long low bar, three storeys, facing the sea to the west",
]
GAP = 28.0


def main():
    items, x = [], 0.0
    for p in PROMPTS:
        t = time.time()
        m, notes = massing.ask(p)
        m, changes = massing.guard(p, m)
        secs = time.time() - t
        fl = massing.floors(m)
        xs = [v for plate in fl for r in plate for v in (r[0], r[2])]
        w = max(xs) - min(xs)
        dx = x - min(xs)                       # place left to right along x, all centred on y = 0
        fl = [[(r[0] + dx, r[1], r[2] + dx, r[3]) for r in plate] for plate in fl]
        x += w + GAP
        st = massing.stats(m, fl)
        items.append({"prompt": p, "seconds": round(secs, 1), "params": m.model_dump(),
                      "notes": notes + changes, "stats": st, "floors": fl})
        print(f"{secs:.1f}s {p!r}\n   {m.model_dump()}\n   {st} {notes + changes}")
    Path("media/scene.json").write_text(json.dumps({"model": massing.MODEL, "items": items}, indent=1))


if __name__ == "__main__":
    main()
