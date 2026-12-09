"""One sentence, edited a word at a time → media/edits.json, for the word-swap reel.

    .venv/bin/python export_edits.py

Each step is a real call to the model. The last sentence is asked twice: once with the FIRST
system prompt (v1, no keyword check), which ignored "30 storeys" and "slender", and once with
what the component uses now (v3 + guard). The reel labels the first one as v1.
Floors are kept in the local frame (facing = -y) with a separate angle, so the reel can rotate
the building when only `facing` changes instead of squashing it.
"""
import json
import time
from pathlib import Path

import massing

STEPS = [
    "a long bar, 3 storeys, facing south",
    "a long bar, 3 storeys, facing west",
    "a long bar, 9 storeys, facing west",
    "a courtyard block, 9 storeys, facing west",
    "a stepped courtyard block, 9 storeys, facing west",
    "a slender tower, 30 storeys",
]
ANGLE = {"S": 0, "E": 90, "N": 180, "W": 270}


def entry(text, m, notes, secs, version):
    local = massing.floors(m.model_copy(update={"facing": "S"}))
    return {"text": text, "version": version, "seconds": round(secs, 1), "params": m.model_dump(),
            "notes": notes, "stats": massing.stats(m, local), "angle": ANGLE[m.facing], "floors": local}


def main():
    out = []
    for i, s in enumerate(STEPS):
        t = time.time()
        raw, clamped = massing.ask(s)
        secs = time.time() - t
        m, changes = massing.guard(s, raw)
        if i == len(STEPS) - 1:
            t1 = time.time()
            v1, c1 = massing.ask(s, system=massing.SYSTEM_V1)
            out.append(entry(s, v1, c1, time.time() - t1, "v1"))
            print(f"      v1: {v1.shape} {v1.floors}fl {v1.length_m:.0f}x{v1.width_m:.0f}")
        out.append(entry(s, m, clamped + changes, secs, "v3+guard"))
        q = m.model_dump()
        print(f"{secs:4.1f}s {s:<52} raw {raw.shape} {raw.floors}fl {raw.length_m:.0f}x{raw.width_m:.0f} "
              f"sb {raw.setback_every}/{raw.setback_m} | guarded {q['shape']} {q['floors']}fl "
              f"{q['length_m']:.0f}x{q['width_m']:.0f} {q['facing']} sb {q['setback_every']}/{q['setback_m']} {changes}")
    Path("media/edits.json").write_text(json.dumps({"model": massing.MODEL, "steps": out}, indent=1))


if __name__ == "__main__":
    main()
