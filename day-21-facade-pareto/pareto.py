"""Day 21 · Pareto front of the Day 20 Galapagos run, and the 3 facades to show a client.

Reads  ../day-20-facade-optimiser/out/evaluations.csv   (361 rows logged during the run, 18 Dec 19:12-19:14)
Writes out/pareto.json   all designs + front flags + the 3 picks
       out/replay.json   the 3 picks + the start design, for gh/dump_designs.py

A design is on the front if no other design has more (or equal) daylight AND less (or equal) heat,
with at least one strictly better. Galapagos optimised a weighted sum, but it logged both objectives,
so the trade-off curve can be read straight off the log. No re-run needed.
"""
import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).parent
LOG = HERE.parent / "day-20-facade-optimiser" / "out" / "evaluations.csv"
RUN_START = "2026-12-18T19:12"                        # earlier rows are Day 20's sanity checks
RUN_END = "2026-12-18T19:15"                          # later rows are re-solves, not the run

rows = [r for r in csv.DictReader(open(LOG)) if RUN_START <= r["time"] < RUN_END]
designs = []
for i, r in enumerate(rows):
    a = [float(r["a%02d" % k]) for k in range(12)]
    designs.append({"n": i + 1, "a": a, "daylight": float(r["daylight_pct"]), "heat": float(r["heat_kwh"]),
                    "fitness": float(r["fitness"]),
                    "wwr": round(sum(a) / 12 * (2 * 1.75 * 12) / (12 * 3.5), 3),   # glass / wall area
                    "top": round(sum(a[6:]) / 6, 2), "bottom": round(sum(a[:6]) / 6, 2)})

# de-duplicate re-scored elites (same genome) before ranking
uniq = {}
for d in designs:
    uniq.setdefault(tuple(d["a"]), d)
pool = list(uniq.values())


def dominated(d, others):
    return any(o["daylight"] >= d["daylight"] and o["heat"] <= d["heat"] and
               (o["daylight"] > d["daylight"] or o["heat"] < d["heat"]) for o in others)


front = sorted([d for d in pool if not dominated(d, pool)], key=lambda d: d["heat"])
front_ids = {d["n"] for d in front}

# picks: the two ends of the front, and the Day 20 winner (best weighted score, which is always on the front)
cool = front[0]
bright = max(front, key=lambda d: d["daylight"])
balanced = max(pool, key=lambda d: d["fitness"])
assert balanced["n"] in front_ids

# knee for reference: furthest front point from the straight line between the two ends (normalised axes)
def norm(d):
    return ((d["heat"] - cool["heat"]) / (bright["heat"] - cool["heat"]),
            (d["daylight"] - cool["daylight"]) / (bright["daylight"] - cool["daylight"]))
knee = max(front, key=lambda d: abs(norm(d)[1] - norm(d)[0]) / math.sqrt(2))

picks = {"cool": cool, "balanced": balanced, "bright": bright}
print("run rows %d, unique genomes %d, on front %d" % (len(designs), len(pool), len(front)))
for k, d in list(picks.items()) + [("knee", knee)]:
    print("%-8s #%-3d daylight %.2f %%  heat %6.0f kWh  wwr %.2f  top %.2f bottom %.2f  fitness %.5f"
          % (k, d["n"], d["daylight"], d["heat"], d["wwr"], d["top"], d["bottom"], d["fitness"]))

out = HERE / "out"
json.dump({"designs": designs, "front": [d["n"] for d in front],
           "picks": {k: d["n"] for k, d in picks.items()}, "knee": knee["n"]},
          open(out / "pareto.json", "w"), indent=1)
replay = [{"id": "start", "a": [0.45] * 12}] + [{"id": k, "a": d["a"]} for k, d in picks.items()]
json.dump(replay, open(out / "replay.json", "w"))
