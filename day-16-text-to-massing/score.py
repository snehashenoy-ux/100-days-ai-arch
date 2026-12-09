"""Score each prompt version against what I'd expect an architect to draw.

    .venv/bin/python score.py          # reads media/tests_v1/v2/v3.json, applies guard() to v3

A prompt passes when shape, floors, facing and setbacks are all right.
"""
import json
from pathlib import Path

from massing import Massing, guard

EXPECT = {  # prompt index → checks
    0: dict(shape={"courtyard"}, floors=(5, 8), facing={"S"}, steps=True, all_sides=False),
    1: dict(shape={"tower"}, floors=(9, 40), steps=False, slender=True),
    2: dict(shape={"bar"}, floors=(3, 3), facing={"W"}, steps=False),
    3: dict(shape={"courtyard"}, floors=(7, 7), steps=False),
    4: dict(shape={"U"}, floors=(1, 5), facing={"E"}, steps=False),
    5: dict(floors=(12, 12), steps=True, all_sides=True),
    6: dict(shape={"bar"}, floors=(2, 2), steps=False),
    7: dict(shape={"L"}, facing={"N"}, steps=False),
    8: dict(shape={"tower"}, floors=(40, 40), steps=False),
    9: dict(shape={"tower", "courtyard", "U", "L"}, steps=True, all_sides=True),
}


def check(i, q):
    e, fails = EXPECT[i], []
    if "shape" in e and q["shape"] not in e["shape"]:
        fails.append(f"shape {q['shape']}")
    if "floors" in e and not e["floors"][0] <= q["floors"] <= e["floors"][1]:
        fails.append(f"floors {q['floors']}")
    if "facing" in e and q["facing"] not in e["facing"]:
        fails.append(f"facing {q['facing']}")
    steps = bool(q["setback_every"] and q["setback_m"])
    if "steps" in e and steps != e["steps"]:
        fails.append("setbacks" + (" added" if steps else " missing"))
    if e.get("steps") and "all_sides" in e and bool(q.get("setback_all_sides")) != e["all_sides"]:
        fails.append("all sides" if e["all_sides"] else "should be one side")
    if e.get("slender") and max(q["length_m"], q["width_m"]) > 22:
        fails.append(f"not slender {q['length_m']:.0f}x{q['width_m']:.0f}")
    return fails


def main():
    table = {}
    for v in ("v1", "v2", "v3", "v3+guard"):
        rows = json.loads(Path(f"media/tests_{v.split('+')[0]}.json").read_text())
        res = []
        for i, r in enumerate(rows):
            q = r["params"]
            if v.endswith("guard"):
                q = guard(r["prompt"], Massing.model_validate({"setback_all_sides": False, **q}))[0].model_dump()
            res.append(check(i, q))
        table[v] = res
        print(f"{v:<9} {sum(not f for f in res)}/10   " + " | ".join(", ".join(f) or "ok" for f in res))
    Path("media/scores.json").write_text(json.dumps(table, indent=1))


if __name__ == "__main__":
    main()
