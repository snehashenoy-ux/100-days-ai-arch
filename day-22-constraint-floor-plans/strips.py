"""Day 22 · the same loop, but the LLM describes the layout and Python does the maths.

    .venv/bin/python strips.py                          # qwen2.5:7b, seed 0, up to 10 rounds
    .venv/bin/python strips.py --model qwen2.5:14b --seed 2

Writing raw coordinates, both qwen2.5:7b and :14b got the zoning roughly right and the arithmetic wrong
(gaps, overlaps, rooms that don't add up), and repairs didn't converge (see loop.py and out/runs/*_edges_*).
Same lesson as Day 21: let the model decide, let Python count.

The model writes the plan as strips: columns from west to east, each with a width, and in each column the
rooms from the street (y = 0) back, each with a depth. Python scales the widths to 10 m and each column's
depths to 7 m and builds the rectangles, so the rooms always tile the flat exactly: no gaps, no overlaps,
nothing outside. The checker (plan.check, unchanged) still tests sizes, widths, doors, windows and the
front door, and those problems go back to the model with the plan and a picture of it.
Rounds are saved in the same format as loop.py, so render.py draws them.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import ollama
from pydantic import BaseModel

from plan import ADJACENT, BRIEF, D, ROOMS, W, ascii_map, check, score


class Slot(BaseModel):
    name: str
    depth: float           # metres, along y


class Column(BaseModel):
    width: float           # metres, along x
    rooms: list[Slot]      # from the street (y = 0) back to y = 7


class Layout(BaseModel):
    thinking: str
    columns: list[Column]  # from west (x = 0) to east (x = 10)


SYSTEM = f"""You are an architect zoning a small flat. You describe the plan as strips, and a program turns them
into exact rooms. The flat is {W:g} m wide (x, west to east) and {D:g} m deep (y, from the street at y = 0 to the back).
Give columns from west to east, each with a width in metres. In each column, list its rooms from the street
backwards, each with a depth in metres. Each room's area is the column width × its depth.
The widths should add up to {W:g} m and the depths in each column to {D:g} m (the program scales them to fit exactly).
Rooms share a wall when they are next to each other in the same column, or in neighbouring columns with
overlapping depths. A room has an outside wall if it is in the first or last column, or first or last in its column.
Use each of these rooms exactly once: {", ".join(ROOMS)}. Return JSON only."""


def to_plan(layout):
    """Columns -> rectangles, scaled to tile the flat exactly. Returns the plan and notes on what was scaled."""
    cols = [c for c in layout["columns"] if c["rooms"] and c["width"] > 0]
    notes = []
    tw = sum(c["width"] for c in cols)
    if abs(tw - W) > 0.05:
        notes.append(f"column widths added up to {tw:g} m, scaled to {W:g} m")
    rooms, x = [], 0.0                                     # round the wall lines, not the sizes, so walls stay shared
    for c in cols:
        x1 = x + c["width"] * W / tw
        td = sum(max(s["depth"], 0.01) for s in c["rooms"])
        if abs(td - D) > 0.05:
            notes.append(f"depths in the column with {', '.join(s['name'] for s in c['rooms'])} added up to {td:g} m, "
                         f"scaled to {D:g} m")
        y = 0.0
        for s in c["rooms"]:
            y1 = y + max(s["depth"], 0.01) * D / td
            X0, X1, Y0, Y1 = round(x, 2), round(x1, 2), round(y, 2), round(y1, 2)
            rooms.append({"name": s["name"], "x": X0, "y": Y0, "w": round(X1 - X0, 2), "h": round(Y1 - Y0, 2)})
            y = y1
        x = x1
    return {"rooms": rooms}, notes


def normalised(layout):
    """Widths scaled to W and each column's depths to D, as to_plan does, rounded to 0.05 m."""
    cols = [c for c in layout["columns"] if c["rooms"] and c["width"] > 0]
    tw = sum(c["width"] for c in cols)
    out = []
    for c in cols:
        td = sum(max(sl["depth"], 0.01) for sl in c["rooms"])
        out.append({"width": round(round(c["width"] * W / tw / 0.05) * 0.05, 2),
                    "rooms": [{"name": sl["name"], "depth": round(round(max(sl["depth"], 0.01) * D / td / 0.05) * 0.05, 2)}
                              for sl in c["rooms"]]})
    return {"thinking": layout.get("thinking", ""), "columns": out}


def _descend(L, cost, best, steps, floor):
    """Pair moves: shift `step` m from one column's width to another's, or from one room's depth to another's
    in the same column. Keep any move that lowers the cost."""
    for step in steps:
        improved = True
        while improved and best > 0:
            improved = False
            for vs in _groups(L):
                for a in vs:
                    for b in vs:
                        if a == b or _get(L, b) - step < floor:
                            continue
                        T = _shift(L, [(a, step), (b, -step)])
                        c = cost(T)
                        if c < best - 1e-9:
                            L, best, improved = T, c, True
    return L, best


def _groups(L):
    return [[("w", i) for i in range(len(L["columns"]))]] + \
           [[("d", i, j) for j in range(len(c["rooms"]))] for i, c in enumerate(L["columns"])]


def _get(L, v):
    return L["columns"][v[1]]["width"] if v[0] == "w" else L["columns"][v[1]]["rooms"][v[2]]["depth"]


def _shift(L, moves):
    T = json.loads(json.dumps(L))
    for v, dx in moves:
        if v[0] == "w":
            T["columns"][v[1]]["width"] = round(T["columns"][v[1]]["width"] + dx, 2)
        else:
            T["columns"][v[1]]["rooms"][v[2]]["depth"] = round(T["columns"][v[1]]["rooms"][v[2]]["depth"] + dx, 2)
    return T


def fit(layout, steps=(1.0, 0.5, 0.2, 0.1, 0.05), floor=0.5, jumps=800, seed=0):
    """Python sizes the layout the model chose. It keeps the model's columns and the order of rooms in each,
    and only changes widths and depths (totals stay W and D), minimising the checker's own score:
    pair-move descent, then random jumps that move several sizes at once (to get past trade-offs such as
    'a deeper hall reaches bed1 but shrinks the living room'), each followed by descent. Under a second."""
    import random
    rnd = random.Random(seed)
    cost = lambda L: score(check(to_plan(L)[0]))
    L = normalised(layout)
    L, best = _descend(L, cost, cost(L), steps, floor)
    for _ in range(jumps):
        if best == 0:
            break
        moves = []
        for vs in _groups(L):
            if len(vs) > 1 and rnd.random() < 0.5:
                a, b = rnd.sample(vs, 2)
                dx = rnd.choice([0.25, 0.5, 0.75, 1.0, 1.5])
                if _get(L, b) - dx >= floor:
                    moves += [(a, dx), (b, -dx)]
        if not moves:
            continue
        T = _shift(L, moves)
        c = cost(T)
        if c < best + 2:                                    # a small step uphill is fine if descent then wins
            T, c = _descend(T, cost, c, steps[2:], floor)
            if c < best - 1e-9:
                L, best = T, c
    return L


def arrange(layout, max_orders=48, seed=0):
    """Python also tries the order of rooms inside each column (the model still decides which rooms share a
    column, and how many columns). Every combination is sized with a quick descent; the best one is then
    sized properly with fit(). Returns (layout, reordered: bool)."""
    import itertools
    import random
    L = normalised(layout)
    cost = lambda T: score(check(to_plan(T)[0]))
    per_col = [list(itertools.permutations(c["rooms"])) for c in L["columns"]]
    combos = list(itertools.product(*per_col))
    if len(combos) > max_orders:
        combos = [tuple(tuple(c["rooms"]) for c in L["columns"])] + random.Random(seed).sample(combos, max_orders - 1)
    scored = []
    for combo in combos:
        T = {"thinking": L["thinking"], "columns": [{"width": c["width"], "rooms": list(r)} for c, r in zip(L["columns"], combo)]}
        T, c = _descend(T, cost, cost(T), (1.0, 0.5, 0.2), 0.5)
        scored.append((c, T))
        if c == 0:
            break
    scored.sort(key=lambda t: t[0])
    best = None
    for c, T in scored[:3]:                                 # finish the three most promising orders properly
        F = fit(T, seed=seed)
        fc = cost(F)
        if best is None or fc < best[0]:
            best = (fc, F)
        if fc == 0:
            break
    order = lambda X: [[r["name"] for r in c["rooms"]] for c in X["columns"]]
    return best[1], order(best[1]) != order(L)


def describe(layout):
    """The layout as the model wrote it, plus the rooms it produces, for the repair prompt."""
    return json.dumps(layout["columns"])


def ask(model, prompt, seed, temperature):
    r = ollama.chat(model=model, format=Layout.model_json_schema(),
                    options={"temperature": temperature, "seed": seed, "num_ctx": 8192},
                    messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}])
    L = Layout.model_validate_json(r["message"]["content"])
    return {"thinking": L.thinking, "columns": [c.model_dump() for c in L.columns]}


def first_prompt():
    return BRIEF + ("\nIn `thinking`, decide the zoning first: how many columns, which rooms go in each and in what "
                    "order from the street, and roughly how wide and deep they must be to reach their minimum areas. "
                    "Then give the columns.")


def where(layout):
    """room -> (column number from 1, position from the street from 1, rooms in that column)"""
    return {s["name"]: (i, j, len(c["rooms"])) for i, c in enumerate(layout["columns"], 1)
            for j, s in enumerate(c["rooms"], 1)}


def spans(layout):
    """room -> (column, y0, y1) in the model's own (unscaled) depths, as it wrote them."""
    out = {}
    for i, c in enumerate(layout["columns"], 1):
        y = 0.0
        for sl in c["rooms"]:
            out[sl["name"]] = (i, y, y + sl["depth"])
            y += sl["depth"]
    return out


def beside(a, b, layout):
    """For two rooms in neighbouring columns: who actually sits next to a, and what would make b reach it."""
    sp = spans(layout)
    ca, a0, a1 = sp[a]
    cb, b0, b1 = sp[b]
    nxt = [n for n, (c, y0, y1) in sp.items() if c == cb and min(a1, y1) - max(a0, y0) > 0.01]
    return (f"({a} is in column {ca} at depth {a0:g}–{a1:g} m from the street, {b} in column {cb} at {b0:g}–{b1:g} m. "
            f"Next to {a}, column {cb} has {', '.join(nxt) or 'nothing'}. Reorder column {cb} or change depths so {b} "
            f"lies beside {a} for at least 0.9 m.)")


def explain(p, layout):
    """Add where the rooms sit in the layout, in the model's own terms."""
    w = where(layout)
    ncol = len(layout["columns"])
    if p.kind == "adjacency":
        a, b = p.rooms
        (ca, ja, _), (cb, jb, _) = w[a], w[b]
        if abs(ca - cb) > 1:
            return p.message + f" ({a} is in column {ca}, {b} in column {cb}: not neighbours, so they can never share a wall.)"
        if ca == cb:
            return p.message + f" (Both are in column {ca}, at positions {ja} and {jb} from the street: only rooms next to each other in a column share a wall.)"
        return p.message + " " + beside(a, b, layout)
    if p.kind == "window":
        n = p.rooms[0]
        c, j, k = w[n]
        return p.message + f" ({n} is in column {c} of {ncol}, position {j} of {k}: put it in the first or last column, or first or last in its column.)"
    if p.kind == "entrance":
        c, j, _ = w[p.rooms[0]]
        return p.message + f" (hall is position {j} in column {c}: make it first in its column, at the street.)"
    return p.message


def hub_hint(layout, problems):
    """When one room misses several doors, say why in the model's terms: a room only touches its own and the
    neighbouring columns, so a room that needs many doors has to sit in a middle column."""
    w = where(layout)
    ncol = len(layout["columns"])
    miss = {}
    for p in problems:
        if p.kind == "adjacency":
            for n in p.rooms:
                miss.setdefault(n, []).append(p)
    for n, ps in sorted(miss.items(), key=lambda kv: -len(kv[1])):
        if len(ps) >= 2 and n in w:
            need = [b for a, b in ADJACENT if a == n] + [a for a, b in ADJACENT if b == n]
            c = w[n][0]
            return (f"Note: {n} needs doors to {len(need)} rooms ({', '.join(need)}) but sits in column {c} of {ncol}. "
                    f"A room only touches rooms in its own column and the columns right next to it, so {n} should be "
                    f"in a middle column with those rooms on both sides of it or above it.")
    return ""


def squeeze(p, layout):
    """Why a width or area can't be met in this arrangement: what the other columns need."""
    n = p.rooms[0]
    cols = layout["columns"]
    mine = [i for i, c in enumerate(cols) if any(sl["name"] == n for sl in c["rooms"])]
    if not mine:
        return ""
    i = mine[0]
    need = lambda c: max(ROOMS[sl["name"]][1] for sl in c["rooms"] if sl["name"] in ROOMS)
    others = sum(need(c) for j, c in enumerate(cols) if j != i)
    if others + ROOMS[n][1] > W:
        return (f" The other {len(cols) - 1} columns need at least {others:g} m between them for their rooms' minimum "
                f"widths, so column {i + 1} can't get {ROOMS[n][1]:g} m: use fewer columns, or move rooms so narrow and "
                f"wide rooms share columns.")
    depth = sum(ROOMS[sl["name"]][0] / max(cols[i]["width"], 0.1) for sl in cols[i]["rooms"] if sl["name"] in ROOMS)
    if depth > D:
        return (f" The rooms in column {i + 1} ({', '.join(sl['name'] for sl in cols[i]['rooms'])}) need more than "
                f"{D:g} m of depth at this width: move one of them to another column.")
    return ""


def repair_prompt(layout, plan, notes, problems, worse=None, sizing=False, ordering=False):
    rooms = "\n".join(f"- {r['name']}: x {r['x']:g}–{r['x'] + r['w']:.2f}, y {r['y']:g}–{r['y'] + r['h']:.2f}, "
                      f"{r['w'] * r['h']:.1f} m²" for r in plan["rooms"])
    lines = "\n".join(f"{i}. {explain(p, layout)}" + (squeeze(p, layout) if sizing and p.kind in ("width", "area") else "")
                      for i, p in enumerate(problems, 1))
    hub = hub_hint(layout, problems)
    if hub:
        lines += "\n" + hub
    note = (f"\nYour last attempt was worse ({worse} problems), so here is your best layout so far again.\n" if worse else "")
    scaled = ("\nNote: " + "; ".join(notes) + ".\n") if notes else ""
    if sizing:
        tried = "every width and depth" + (" and every order of rooms inside each column" if ordering else "")
        change = ("which rooms share a column, or the number of columns" if ordering else
                  "which column a room is in, the order of rooms in a column, or the number of columns")
        ask_for = (f"A program has already tried {tried} for this arrangement, so these problems can't "
                   f"be fixed that way. Change the arrangement: {change}. Rough sizes are fine; the program sizes the rooms again. "
                   "Keep what works. Return the whole layout. In `thinking`, say in a sentence or two which rooms you move and why.")
        head = "Your layout, after the program sized it"
    else:
        ask_for = ("Fix these problems by changing widths, depths, the order of rooms in a column, or which column a room "
                   "is in. Keep what works. Return the whole layout. In `thinking`, say in a sentence or two what you change.")
        head = "Your layout"
    return (BRIEF + note + f"\n{head} (columns west to east, rooms from the street back):\n{describe(layout)}\n"
            f"{scaled}\nThe rooms it gives:\n{rooms}\n\nWhat it looks like:\n{ascii_map(plan)}\n\n"
            f"A checker found {len(problems)} problems:\n{lines}\n\n" + ask_for)


def run(model, seed, rounds, temperature, out, resume=False, sizing=False, samples=1, ordering=False):
    out.mkdir(parents=True, exist_ok=True)
    best, best_s, worse, history, seen, repeat = None, None, None, [], set(), False
    start = 0
    if resume:                                              # pick up a stopped run: rebuild best/seen from its rounds
        for f in sorted(out.glob("round_*.json")):
            rec = json.loads(f.read_text())
            probs = check(rec["plan"])
            seen.add(json.dumps(rec.get("proposed", rec["layout"])["columns"], sort_keys=True))
            history.append({"round": rec["round"], "seconds": rec["seconds"], "score": rec["score"],
                            "n": len(probs), "from_round": rec["from_round"]})
            if best is None or rec["score"] < best_s:
                best, best_s, worse = {"round": rec["round"], "layout": rec["layout"], "plan": rec["plan"],
                                       "notes": rec["notes"], "problems": probs}, rec["score"], None
            else:
                worse = len(probs)
            start = rec["round"] + 1
        print(f"resuming at round {start}, best so far round {best['round']} (score {best_s})", flush=True)
    for k in range(start, rounds + 1):
        t0 = time.time()
        prompt = first_prompt() if best is None else \
            repair_prompt(best["layout"], best["plan"], best["notes"], best["problems"], worse, sizing, ordering)
        temp = max(temperature, 0.8) if repeat else temperature
        cands = []                                          # several answers per round; the checker picks
        for c in range(samples):
            try:
                pr = ask(model, prompt, seed * 1000 + k * 10 + c, temp if samples == 1 else max(temp, 0.7))
                reordered = False
                if sizing and ordering:
                    lay, reordered = arrange(pr, seed=seed)
                    lay = dict(lay, thinking=pr["thinking"])
                else:
                    lay = dict(fit(pr), thinking=pr["thinking"]) if sizing else pr
                pl, nt = to_plan(lay)
                if sizing:
                    nt = []                                 # Python set the sizes; nothing was scaled
                pl["thinking"] = lay["thinking"]
                pb = check(pl)
                cands.append((score(pb), c, pr, lay, pl, nt, pb, reordered))
            except Exception as e:
                print(f"round {k}.{c}: bad answer ({e.__class__.__name__}: {e})", flush=True)
            if cands and cands[-1][0] == 0:
                break
        if not cands:
            history.append({"round": k, "error": "no usable answer"})
            continue
        s, pick, proposed, layout, plan, notes, problems, reordered = min(cands, key=lambda t: t[0])
        sample_scores = [t[0] for t in cands]
        key = json.dumps(proposed["columns"], sort_keys=True)
        repeat = key in seen
        seen.add(key)
        rec = {"round": k, "model": model, "seed": seed, "mode": "strips", "seconds": round(time.time() - t0, 1),
               "temperature": temp, "repeat": repeat, "sizing": sizing, "samples": sample_scores, "picked": pick, "ordering": ordering, "reordered": reordered, "proposed": proposed, "layout": layout, "notes": notes, "map": ascii_map(plan),
               "plan": plan, "problems": [p.as_dict() for p in problems], "score": s,
               "from_round": best["round"] if best else None}
        (out / f"round_{k:02d}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        history.append({"round": k, "seconds": rec["seconds"], "score": s, "n": len(problems), "from_round": rec["from_round"]})
        print(f"round {k}: {len(problems)} problems, score {s}  ({rec['seconds']} s, T={temp}{', repeat' if repeat else ''}"
              f"{f', samples {sample_scores}' if samples > 1 else ''})"
              f"  — {layout['thinking'][:110]}", flush=True)
        for p in problems:
            print("     ", p.message, flush=True)
        if best is None or s < best_s:
            best, best_s, worse = {"round": k, "layout": layout, "plan": plan, "notes": notes, "problems": problems}, s, None
        else:
            worse = len(problems)
        if not problems:
            break
    summary = {"model": model, "seed": seed, "mode": "strips", "temperature": temperature, "passed": best_s == 0,
               "best_round": best["round"] if best else None, "rounds": history}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print("PASSED" if best_s == 0 else f"not solved; best round {best['round']} with score {best_s}")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--resume", action="store_true", help="continue a run that stopped, up to --rounds")
    ap.add_argument("--sizing", action="store_true", help="Python sizes the model's layout before checking")
    ap.add_argument("--samples", type=int, default=1, help="answers per round; the checker keeps the best")
    ap.add_argument("--order", action="store_true", help="with --sizing: Python also tries the room order in each column")
    a = ap.parse_args()
    tag = (f"{a.model.replace(':', '-')}_strips{'_sized' if a.sizing else ''}{'_ordered' if a.order else ''}"
           f"{f'_k{a.samples}' if a.samples > 1 else ''}_s{a.seed}")
    run(a.model, a.seed, a.rounds, a.temperature, Path(__file__).parent / "out" / "runs" / tag, a.resume, a.sizing,
        a.samples, a.order)
