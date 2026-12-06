"""Day 09 · Sun Hours + AI Advisor (Barcelona Eixample block)

    .venv/bin/python run.py                         # analysis only, all wings 27 m
    .venv/bin/python run.py --h 27 27 27 27 --ask   # + LLM advice, checked
    .venv/bin/python run.py --ask --apply           # + apply the top passing suggestion, rerun, log the pair
    .venv/bin/python run.py --pairs 12              # 12 random massings → data/advisor_pairs.jsonl
    .venv/bin/python run.py --ask --apply --grid 1 --image   # final image (1 m grid)

Heights are given N E S W.
"""
import argparse
import json
import random
from pathlib import Path

import numpy as np

import advisor
import massing
import sun

HERE = Path(__file__).parent
PAIRS = HERE / "data" / "advisor_pairs.jsonl"


def analyse(heights, grid=2.0):
    scene = massing.build_scene(heights)
    pts = massing.sample_points(heights, grid)
    hours, possible = sun.direct_sun_hours(pts, scene)
    cells = zip(pts["group"].tolist(), pts["z"].tolist(), hours.tolist(), pts["area"].tolist())
    summary = advisor.summarise(heights, cells, possible)
    return {"scene": scene, "pts": pts, "hours": hours, "summary": summary,
            "gfa_m2": round(massing.gfa(heights))}


def heights_from(vals):
    return {f"h_{s}": float(v) for s, v in zip(massing.SIDES, vals)}


def show(summary, label=""):
    c = summary["courtyard"]
    w = summary["wings"]
    print(f"{label}heights N/E/S/W {[summary['heights_m'][f'h_{s}'] for s in massing.SIDES]} m · "
          f"courtyard ≥2 h: {c['pct_area_with_2h_or_more']}% · mean {c['mean_sun_h']} h · "
          + " · ".join(f"{s[0].upper()} wing {w[s]['mean_sun_h']} h" for s in massing.SIDES))


def show_advice(advice, checks):
    print(f"\nAI: {advice.get('summary', '')}")
    for i, (s, c) in enumerate(zip(advice.get("suggestions", []), checks), 1):
        mark = "✓" if c["ok"] else "✗ " + "; ".join(c["notes"])
        print(f"  {i}. {s['action']}  [{s['slider']} → {s['new_value_m']:g} m]  {mark}\n     {s['reason']}")


def one_round(heights, model, grid, apply, log=True, image=False):
    before = analyse(heights, grid)
    show(before["summary"], "before: ")
    advice = advisor.ask(before["summary"], model)
    checks = advisor.check(before["summary"], advice)
    show_advice(advice, checks)
    if not apply:
        return before, advice, checks, None
    top = advisor.top_passing(advice, checks)
    if top is None:
        print("\nNo suggestion passed the checks: nothing applied.")
        if log:
            advisor.log_pair(PAIRS, before["summary"], advice, checks, model,
                             extra={"applied": None, "rating": "no valid suggestion"})
        return before, advice, checks, None
    new_h = dict(heights)
    new_h[top["slider"]] = float(top["new_value_m"])
    after = analyse(new_h, grid)
    show(after["summary"], "after:  ")
    b, a = advisor.key_numbers(before["summary"]), advisor.key_numbers(after["summary"])
    lost = before["gfa_m2"] - after["gfa_m2"]
    print(f"\n→ courtyard ≥2 h: {b['courtyard_pct_2h']}% → {a['courtyard_pct_2h']}% · "
          f"inner facades {b['facades_mean_h']} → {a['facades_mean_h']} h · floor area {-lost:+,} m²")
    if log:
        row = advisor.log_pair(PAIRS, before["summary"], advice, checks, model,
                               applied={"slider": top["slider"], "from": heights[top["slider"]], "to": new_h[top["slider"]],
                                        "rank": advice["suggestions"].index(top) + 1},
                               after=a, extra={"gfa_before_m2": before["gfa_m2"], "gfa_after_m2": after["gfa_m2"],
                                               "grid_m": grid})
        print(f"  logged ({row['rating']}) → {PAIRS.relative_to(HERE)}")
    if image:
        import render
        out = render.before_after(before, after, advice, checks, top, HERE / "media" / "before_after.png")
        print(f"  image → {out.relative_to(HERE)}")
    return before, advice, checks, after


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--h", nargs=4, type=float, default=[27, 27, 27, 27], metavar=("N", "E", "S", "W"))
    ap.add_argument("--grid", type=float, default=2.0)
    ap.add_argument("--model", default=advisor.MODEL)
    ap.add_argument("--ask", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--image", action="store_true")
    ap.add_argument("--no-log", action="store_true")
    ap.add_argument("--pairs", type=int, help="run N random massings, ask, apply, log")
    ap.add_argument("--seed", type=int, default=9)
    ap.add_argument("--3dm", dest="rhino", action="store_true", help="also write out/massing.3dm")
    args = ap.parse_args()
    PAIRS.parent.mkdir(exist_ok=True)

    if args.pairs:
        rng = random.Random(args.seed)
        for i in range(args.pairs):
            h = heights_from([rng.choice([12, 15, 18, 21, 24, 27, 30]) for _ in range(4)])
            print(f"\n=== pair {i + 1}/{args.pairs} ===")
            one_round(h, args.model, args.grid, apply=True)
        return

    heights = heights_from(args.h)
    if args.ask:
        res, *_ = one_round(heights, args.model, args.grid, apply=args.apply, log=not args.no_log, image=args.image)
    else:
        res = analyse(heights, args.grid)
        show(res["summary"])
        print(json.dumps(res["summary"], indent=1))
    if args.rhino:
        import render
        out = HERE / "out"; out.mkdir(exist_ok=True)
        massing.export_3dm(res["scene"], out / "massing.3dm", res["pts"]["quads"], render.colors_255(res["hours"]))
        print(f"  → out/massing.3dm")


if __name__ == "__main__":
    main()
