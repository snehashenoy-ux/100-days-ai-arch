"""Day 22 · generate, check, repair.

    .venv/bin/python loop.py                       # qwen2.5:7b, seed 0, up to 10 rounds
    .venv/bin/python loop.py --model qwen2.5:14b --seed 3 --rounds 12

Round 0: the LLM proposes a plan from the brief. Every round after: plan.check() lists what is wrong (with
numbers and coordinates), and the LLM gets its plan back with that list and is asked to fix it. If a round
makes the plan worse, the next repair starts from the best plan so far. Stops when a plan passes.
Everything runs locally through Ollama. Each round is saved to out/runs/<model>_s<seed>/round_NN.json.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import ollama
from pydantic import BaseModel

from plan import BRIEF, ROOMS, ascii_map, check, score

SHOW = 5                   # problems per repair round, biggest first: a 7B model drowns in a list of 15


class Room(BaseModel):             # "box" format: corner + size
    name: str
    x: float
    y: float
    w: float
    h: float


class Plan(BaseModel):
    thinking: str          # a sentence or two on the layout or the fix, written before the rooms
    rooms: list[Room]


class RoomE(BaseModel):            # "edges" format: the four wall lines
    name: str
    x0: float
    x1: float
    y0: float
    y1: float


class PlanE(BaseModel):
    thinking: str
    rooms: list[RoomE]


SYSTEM = {
    "box": """You are an architect laying out a small flat as rectangles on a grid.
Every room is one axis-aligned rectangle: x, y is its lower-left corner, w its size along x, h its size along y,
all in metres with at most one decimal. Two rooms share a wall when one's edge lies on the other's edge
(for example a room ending at x = 4.3 and another starting at x = 4.3, overlapping in y).
Return JSON only, with exactly these room names: """ + ", ".join(ROOMS) + ".",
    "edges": """You are an architect laying out a small flat as rectangles on a grid.
Every room is one axis-aligned rectangle given by its walls: x0 (left), x1 (right), y0 (bottom), y1 (top),
in metres with at most one decimal, x0 < x1 and y0 < y1. Area = (x1 - x0) × (y1 - y0).
Two rooms share a wall when they use the same number: a room with x1 = 4.3 and a room with x0 = 4.3 are side by side,
sharing the stretch of wall where their y ranges overlap. Reuse wall numbers so rooms fit together with no gaps.
Return JSON only, with exactly these room names: """ + ", ".join(ROOMS) + ".",
}
ZONING = ("\nFirst decide the zoning in `thinking`: split the flat into two or three strips (for example columns "
          "side by side, each running from y = 0 to y = 7), say which rooms go in each strip and in what order, and "
          "check that the room depths in each column add up to 7 m and the column widths add up to 10 m. Then give the rooms.")


def to_box(r):
    return {"name": r["name"], "x": round(r["x0"], 2), "y": round(r["y0"], 2),
            "w": round(r["x1"] - r["x0"], 2), "h": round(r["y1"] - r["y0"], 2)}


def to_edges(r):
    return {"name": r["name"], "x0": r["x"], "x1": round(r["x"] + r["w"], 2), "y0": r["y"], "y1": round(r["y"] + r["h"], 2)}


def ask(model, prompt, seed, temperature, fmt):
    schema = PlanE if fmt == "edges" else Plan
    r = ollama.chat(model=model, format=schema.model_json_schema(),
                    options={"temperature": temperature, "seed": seed, "num_ctx": 8192},
                    messages=[{"role": "system", "content": SYSTEM[fmt]}, {"role": "user", "content": prompt}])
    p = schema.model_validate_json(r["message"]["content"])
    rooms = [rm.model_dump() for rm in p.rooms]
    rooms = [to_box(r) for r in rooms] if fmt == "edges" else \
        [dict(r, x=round(r["x"], 2), y=round(r["y"], 2), w=round(r["w"], 2), h=round(r["h"], 2)) for r in rooms]
    return {"thinking": p.thinking, "rooms": rooms}


def first_prompt(zoning):
    return BRIEF + (ZONING if zoning else "\nPropose a plan. In `thinking`, say in a sentence how the rooms are arranged.")


def repair_prompt(plan, problems, fmt, worse=None):
    shown = [to_edges(r) for r in plan["rooms"]] if fmt == "edges" else plan["rooms"]
    rooms = "\n".join(json.dumps(r) for r in shown)
    top = sorted(problems, key=lambda p: -p.amount)[:SHOW]
    lines = "\n".join(f"{i}. {p.message}" for i, p in enumerate(top, 1))
    more = f" (the {len(top)} biggest are listed)" if len(problems) > len(top) else ""
    note = (f"\nYour last attempt was worse ({worse} problems), so here is your best plan so far again.\n" if worse else "")
    return (BRIEF + note + f"\nYour plan:\n{rooms}\n\nWhat it looks like:\n{ascii_map(plan)}\n\n"
            f"A checker found {len(problems)} problems{more}:\n{lines}\n\n"
            "Fix these problems. Rooms that are not mentioned are fine: keep them where they are unless they "
            "have to move to make space. Return the whole plan. In `thinking`, say in a sentence what you change.")


def run(model, seed, rounds, temperature, out, fmt="edges", zoning=True):
    out.mkdir(parents=True, exist_ok=True)
    best, best_s, worse, history, seen = None, None, None, [], set()
    repeat = False
    for k in range(rounds + 1):
        t0 = time.time()
        prompt = first_prompt(zoning) if best is None else repair_prompt(best["plan"], best["problems"], fmt, worse)
        try:
            temp = max(temperature, 0.8) if repeat else temperature   # same plan as before: shake it up
            plan = ask(model, prompt, seed * 100 + k, temp, fmt)
        except Exception as e:                              # malformed JSON: count it as a failed round
            print(f"round {k}: bad answer ({e.__class__.__name__})")
            history.append({"round": k, "error": str(e)})
            continue
        problems = check(plan)
        s = score(problems)
        new_key = json.dumps(sorted((r["name"], r["x"], r["y"], r["w"], r["h"]) for r in plan["rooms"]))
        repeat = new_key in seen
        seen.add(new_key)
        rec = {"round": k, "model": model, "seed": seed, "format": fmt, "zoning": zoning, "seconds": round(time.time() - t0, 1), "temperature": temp,
               "repeat": repeat, "map": ascii_map(plan), "plan": plan,
               "problems": [p.as_dict() for p in problems], "score": s, "from_round": best["round"] if best else None}
        (out / f"round_{k:02d}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        history.append({k2: rec[k2] for k2 in ("round", "seconds", "score", "from_round")} | {"n": len(problems)})
        print(f"round {k}: {len(problems)} problems, score {s}  ({rec['seconds']} s, T={temp}{', repeat' if repeat else ''})"
              f"  — {plan['thinking'][:110]}", flush=True)
        if best is None or s < best_s:
            best, best_s, worse = {"round": k, "plan": plan, "problems": problems}, s, None
        else:
            worse = len(problems)
        if not problems:
            break
    summary = {"model": model, "seed": seed, "temperature": temperature, "format": fmt, "zoning": zoning, "passed": best_s == 0,
               "best_round": best["round"] if best else None, "rounds": history}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    sys.stdout.flush()
    print("PASSED" if best_s == 0 else f"not solved; best round {best['round']} with score {best_s}")
    return summary


def blame(problems):
    """Rooms ranked by how much of the score they cause (an overlap counts against both rooms)."""
    b = {}
    for p in problems:
        for n in p.rooms:
            b[n] = b.get(n, 0) + p.amount + 1
    return sorted(b, key=lambda n: -b[n])


def focus_prompt(plan, problems, target):
    shown = "\n".join(json.dumps(to_edges(r)) for r in plan["rooms"])
    mine = "\n".join(f"- {p.message}" for p in problems if target in p.rooms)
    gaps = "\n".join(f"- {p.message}" for p in problems if p.kind == "gaps")
    return (BRIEF + f"\nThe current plan:\n{shown}\n\nWhat it looks like:\n{ascii_map(plan)}\n\n"
            f"Problems with {target}:\n{mine}\n" + (f"Empty floor that could be used:\n{gaps}\n" if gaps else "") +
            f"\nMove or resize {target} to fix its problems. You may also change ONE neighbouring room if it has to "
            "make space. Do not create new overlaps: use the empty floor or share wall numbers with the rooms around. "
            f"Return only the rooms you change. In `thinking`, say in a sentence what you change and why.")


def run_focus(model, seed, rounds, temperature, out, fmt="edges", zoning=True):
    """Hill climbing with the LLM as the move: one room per round, kept only if the score drops."""
    out.mkdir(parents=True, exist_ok=True)
    plan = None
    for tries in range(4):                                  # a first plan that parses
        try:
            t0 = time.time()
            plan = ask(model, first_prompt(zoning), seed * 100 + tries, temperature, fmt)
            break
        except Exception as e:
            print("bad first answer", e.__class__.__name__)
    problems = check(plan)
    s = score(problems)
    history = [{"round": 0, "target": None, "accepted": True, "score": s, "n": len(problems)}]
    rec = {"round": 0, "model": model, "seed": seed, "mode": "focus", "format": fmt, "zoning": zoning,
           "seconds": round(time.time() - t0, 1), "target": None, "accepted": True, "map": ascii_map(plan),
           "plan": plan, "problems": [p.as_dict() for p in problems], "score": s}
    (out / "round_00.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
    print(f"round 0: {len(problems)} problems, score {s}  — {plan['thinking'][:110]}", flush=True)
    tried, hot = set(), False                               # rooms that failed on the current plan
    for k in range(1, rounds + 1):
        if not problems:
            break
        ranked = [n for n in blame(problems) if n not in tried]
        if not ranked:                                      # every flagged room failed: start over, hotter
            tried, hot = set(), True
            ranked = blame(problems)
        target = ranked[0]
        temp = 0.8 if hot else temperature
        t0 = time.time()
        try:
            prompt = focus_prompt(plan, problems, target)
            r = ollama.chat(model=model, format=PlanE.model_json_schema(),
                            options={"temperature": temp, "seed": seed * 100 + k, "num_ctx": 8192},
                            messages=[{"role": "system", "content": SYSTEM["edges"]}, {"role": "user", "content": prompt}])
            p = PlanE.model_validate_json(r["message"]["content"])
        except Exception as e:
            print(f"round {k}: bad answer ({e.__class__.__name__})", flush=True)
            tried.add(target)
            continue
        changed = {rm.name: to_box(rm.model_dump()) for rm in p.rooms if rm.name in ROOMS}
        cand = {"thinking": p.thinking, "rooms": [changed.get(rm["name"], rm) for rm in plan["rooms"]]}
        cp = check(cand)
        cs = score(cp)
        ok = cs < s
        rec = {"round": k, "model": model, "seed": seed, "mode": "focus", "format": fmt, "zoning": zoning,
               "seconds": round(time.time() - t0, 1), "temperature": temp, "target": target,
               "changed": sorted(changed), "accepted": ok, "map": ascii_map(cand), "plan": cand,
               "problems": [q.as_dict() for q in cp], "score": cs, "score_before": s}
        (out / f"round_{k:02d}.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False))
        history.append({"round": k, "target": target, "accepted": ok, "score": cs, "n": len(cp)})
        print(f"round {k}: {target:7s} -> {len(cp):2d} problems, score {cs:6.2f} {'KEPT' if ok else 'rejected'}"
              f"  — {p.thinking[:100]}", flush=True)
        if ok:
            plan, problems, s, tried, hot = cand, cp, cs, set(), False
        else:
            tried.add(target)
    summary = {"model": model, "seed": seed, "mode": "focus", "temperature": temperature, "format": fmt,
               "zoning": zoning, "passed": not problems, "final_score": s, "rounds": history}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print("PASSED" if not problems else f"not solved; score {s}, {len(problems)} problems")
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["whole", "focus"], default="whole",
                    help="whole: repair the whole plan each round; focus: one room per round, kept if better")
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--rounds", type=int, default=10)
    ap.add_argument("--temperature", type=float, default=0.3)
    ap.add_argument("--format", choices=["edges", "box"], default="edges", help="how rooms are written")
    ap.add_argument("--no-zoning", action="store_true", help="first prompt without the zoning step")
    a = ap.parse_args()
    tag = f"{a.model.replace(':', '-')}_{a.format}{'' if a.no_zoning else '_zoned'}{'_focus' if a.mode == 'focus' else ''}_s{a.seed}"
    (run_focus if a.mode == "focus" else run)(a.model, a.seed, a.rounds, a.temperature, Path(__file__).parent / "out" / "runs" / tag, a.format, not a.no_zoning)
