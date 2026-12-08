"""Label rooms with an LLM from geometry alone.

The room names in this scan are ~4 px tall; easyocr reads the title block and
nothing else (see ocr.py). So the LLM gets what the vectors *can* tell it:
size, proportions, façade length and which rooms open into which.

    .venv/bin/python label_rooms.py out/rooms.json --model qwen2.5:14b
"""
import argparse
import json
from collections import Counter
from typing import Literal

import ollama
from pydantic import BaseModel

TYPES = ["LIVING", "BED", "KITCHEN", "DINING", "BATH", "CLOSET", "HALL", "CORRIDOR", "STAIR", "ELEVATOR", "OTHER"]
Kind = Literal["LIVING", "BED", "KITCHEN", "DINING", "BATH", "CLOSET", "HALL", "CORRIDOR", "STAIR", "ELEVATOR", "OTHER"]


class Label(BaseModel):
    reason: str  # first, so the model reasons before it commits to a type
    type: Kind


SYSTEM = """You are an architect reading a 1924 floor plan of a Los Angeles apartment block
(Gaylord Apartments, Walker and Eisen). It is an L-shaped double-loaded corridor building:
one corridor, studio and one-bedroom apartments on both sides, a main stair and elevators.
Each apartment typically has: a LIVING room on the façade (the biggest room, often with
a Murphy bed), a KITCHEN (long and narrow, ~7 ft wide) with a DINING alcove, a BATH
(~5 × 8 ft), CLOSETs (< 30 sq ft) and a small entry HALL off the corridor.
Some apartments have a separate BED room on the façade.

You can't see the drawing. You get one room's measured facts: area in sq ft,
width × length in ft, façade = length of exterior wall it touches (0 = interior room),
and the rooms it opens into, with the same facts.
A room over 800 sq ft that opens into dozens of rooms is the corridor.

Give the room exactly one type from: """ + ", ".join(TYPES) + """.
Use the neighbours: a closet opens off a hall or bedroom, a bath opens off a hall or
bedroom, a kitchen opens off the living room or the corridor. Reason in under 20 words, then answer."""


def describe(r, by_id):
    def one(x):
        f = "interior" if x["facade_ft"] == 0 else f"façade {x['facade_ft']:.0f} ft"
        return f"{x['area_ft2']} sq ft, {x['width_ft']:.0f} × {x['length_ft']:.0f} ft, {f}"
    nb = [by_id[i] for i in r["neighbours"]]
    lines = [f"Room {r['id']}: {one(r)}, opens into {len(nb)} rooms."]
    for x in sorted(nb, key=lambda x: -x["area_ft2"])[:8]:
        lines.append(f"  - neighbour {x['id']}: {one(x)}, opens into {len(x['neighbours'])} rooms")
    return "\n".join(lines)


def ask(rooms, model):
    """One call per room. With the whole 76-room table in one prompt, the model
    stopped looking ids up and repeated the same few labels."""
    by_id = {r["id"]: r for r in rooms}
    out = {}
    for r in rooms:
        res = ollama.chat(model=model, format=Label.model_json_schema(), options={"temperature": 0},
                          messages=[{"role": "system", "content": SYSTEM},
                                    {"role": "user", "content": describe(r, by_id)}])
        out[r["id"]] = Label.model_validate_json(res.message.content)
    return out


def rule(r):
    """Baseline: size only, no LLM."""
    a, w = r["area_ft2"], r["width_ft"]
    if a > 800:
        return "CORRIDOR"
    if a > 150:
        return "LIVING" if r["facade_ft"] > 0 else "STAIR"
    if a > 80:
        return "KITCHEN" if w < 8 else "DINING"
    if a > 30:
        return "BATH"
    return "CLOSET"


def score(pred, truth):
    keys = [k for k, v in truth.items() if not k.startswith("_") and v != "OTHER"]
    ok = sum(pred.get(int(k)) == truth[k] for k in keys)
    return ok, len(keys)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rooms")
    ap.add_argument("--model", default="qwen2.5:14b")
    ap.add_argument("--truth", default="truth.json")
    a = ap.parse_args()
    data = json.load(open(a.rooms))
    rooms = data["rooms"]
    truth = json.load(open(a.truth))

    print(f"asking {a.model} about {len(rooms)} rooms")
    llm = ask(rooms, a.model)
    for r in rooms:
        lab = llm.get(r["id"])
        r["type"] = lab.type if lab else "OTHER"
        r["reason"] = lab.reason if lab else "no answer"
        r["type_rule"] = rule(r)
        r["type_true"] = truth.get(str(r["id"]), "OTHER")

    ok_llm, n = score({r["id"]: r["type"] for r in rooms}, truth)
    ok_rule, _ = score({r["id"]: r["type_rule"] for r in rooms}, truth)
    data["labelling"] = {"model": a.model, "scored_rooms": n,
                         "llm_correct": ok_llm, "rule_correct": ok_rule}
    json.dump(data, open(a.rooms, "w"), indent=1)

    print(f"\nLLM  {ok_llm}/{n} = {ok_llm / n:.0%}")
    print(f"rule {ok_rule}/{n} = {ok_rule / n:.0%}")
    miss = Counter((r["type_true"], r["type"]) for r in rooms
                   if r["type_true"] != "OTHER" and r["type"] != r["type_true"])
    print("LLM mistakes (true → guessed):", ", ".join(f"{t}→{g}×{c}" for (t, g), c in miss.most_common()))


if __name__ == "__main__":
    main()
