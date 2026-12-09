"""Ten descriptions through the model → media/tests.json (+ a table for the README).

    .venv/bin/python run_prompts.py v1    # the first system prompt
    .venv/bin/python run_prompts.py v2    # after fixing what v1 got wrong
    .venv/bin/python run_prompts.py v3    # after fixing what v2 added (the one massing.SYSTEM uses)
"""
import json
import time
from pathlib import Path

import massing

import sys
VERSION = sys.argv[1] if len(sys.argv) > 1 else "v3"
SYSTEMS = {"v1": massing.SYSTEM_V1, "v2": massing.SYSTEM_V2, "v3": massing.SYSTEM}

PROMPTS = [
    "mid-rise, stepped terraces facing south, central courtyard",
    "slender residential tower on a corner plot",
    "long low bar, three storeys, facing the sea to the west",
    "Barcelona perimeter block, 7 floors",
    "U-shaped school around a playground that opens to the east",
    "ziggurat office building, 12 floors",
    "small two-storey house",
    "L-shaped housing wrapping a garden to the north",
    "40-storey skyscraper",
    "a building like a wedding cake",
]


def main():
    rows = []
    for p in PROMPTS:
        t = time.time()
        m, fixed = massing.ask(p, system=SYSTEMS[VERSION])
        secs = time.time() - t
        st = massing.stats(m, massing.floors(m))
        rows.append({"prompt": p, "seconds": round(secs, 1), "params": m.model_dump(), "clamped": fixed, "stats": st})
        q = m.model_dump()
        print(f"{secs:4.1f}s  {p[:48]:<48} {q['shape']:<9} {q['floors']:>2}fl {q['length_m']:>5.0f}x{q['width_m']:<4.0f}"
              f" cy{q['courtyard_ratio']:.2f} face {q['facing']} sb {q['setback_every']}/{q['setback_m']:.0f}{' all' if q.get('setback_all_sides') else ''}  {fixed or ''}")
    Path("media").mkdir(exist_ok=True)
    Path(f"media/tests_{VERSION}.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
