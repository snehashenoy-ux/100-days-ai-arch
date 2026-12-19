"""Day 21 · a local LLM explains the facade trade-offs to a client, through Hops.

    ../day-15-llm-hops/.venv/bin/python app.py        # serves http://127.0.0.1:6501

In Grasshopper, drop a Hops component and point it at http://127.0.0.1:6501/explain.
Feed it one item per option (lists): names, daylight %, heat kWh, glass ratio, top/bottom row openness.

Small local models are bad at arithmetic and like to invent numbers, so:
- every comparison is computed here in Python and handed to the model as a fact sheet;
- the model writes words only (structured output, one paragraph per option, no digits allowed);
- the exact figures come out of a separate output, computed, so they can't be wrong;
- the prose is checked: no digits, every size word ("a third", "half") must be on that option's own
  fact line, and the glass must be in the right row; if not, the next seed is tried (temperature 0, max 4).
Runs on this machine through Ollama (qwen2.5:7b); nothing leaves the laptop.
"""
import json
import re
import sys
import time
from pathlib import Path

import ghhops_server as hs
import ollama
from flask import Flask
from pydantic import BaseModel

MODEL = "qwen2.5:7b"

# ghhops_server reads list inputs only from branch {0}, but Grasshopper sends a script component's list
# on {0;0}. Merge whatever branches arrive into {0} before parsing (a list input has no real tree anyway).
_from_input = hs.params._GHParam.from_input


def _from_any_branch(self, input_data):
    tree = input_data.get("InnerTree", {})
    if self.access != hs.HopsParamAccess.TREE and "{0}" not in tree and tree:
        input_data = dict(input_data, InnerTree={"{0}": [i for k in sorted(tree) for i in tree[k]]})
    return _from_input(self, input_data)


hs.params._GHParam.from_input = _from_any_branch
app = Flask(__name__)
hops = hs.Hops(app)


class Option(BaseModel):
    name: str              # exactly as on the fact sheet
    headline: str          # 3-6 words, e.g. "Bright but hot"
    explanation: str       # 2-3 sentences for the client


class Explanation(BaseModel):
    options: list[Option]
    recommendation: str    # 1-2 sentences


SYSTEM = """You explain facade design options to a client who is not an architect.
The project: the south facade of a 12 m wide office room in Barcelona, 12 windows in two rows,
with a 0.8 m balcony above and a building across the street.
"Daylight" is how much open sky the room sees through the windows (more = brighter room, better views).
"Summer heat" is the sun energy hitting the glass from June to September (more = hotter room, more cooling).
Rules:
- Write NO digits at all. The exact figures are printed under your text by the software,
  so describe sizes in words ("about a third less heat", "the most light").
- Plain words. No jargon: no "Pareto", "fitness", "kWh/m2", "WWR", "genome", "reference".
- Each option's explanation uses only that option's line of the fact sheet.
- Headline: 3-6 words, a feeling a client gets (e.g. "Cool and calm, a bit dim").
- Each explanation: 2-3 sentences: what the facade looks like, what it gives, what it costs.
- The recommendation names one option and says who it suits. 1-2 sentences."""


def pct(a, b):
    """Signed % change from b to a, rounded to a whole number."""
    return round((a - b) / b * 100)


FRACTIONS = [(0.1, "a tenth"), (1 / 6, "a sixth"), (0.25, "a quarter"), (1 / 3, "a third"),
             (0.5, "half"), (2 / 3, "two thirds"), (0.75, "three quarters"), (1.0, "double")]


def in_words(x):
    """0.32 -> 'about a third', 0.61 -> 'nearly two thirds', 0.28 -> 'just over a quarter'."""
    v, name = min(FRACTIONS, key=lambda f: abs(f[0] - x))
    q = "about" if abs(x - v) < 0.03 else "nearly" if x < v else "just over"
    return f"{q} {name}"


def change_in_words(a, b, what):
    p = (a - b) / b
    if abs(p) < 0.08:
        return f"about the same {what}"
    if p >= 0.9:
        return f"{in_words(a / b - 1).replace('double', 'twice')} as much {what} again" if p < 0.95 else f"about twice the {what}"
    w = in_words(abs(p))
    if p > 0 and w.endswith("half"):
        return f"{w} as much {what} again"                # "about half as much daylight again"
    return f"{w} {'more' if p > 0 else 'less'} {what}"


def fact_sheet(opts):
    """Everything the model may say, already in words: no digits for it to copy or misjudge.
    Comparisons are against the middle option by heat."""
    ref = sorted(opts, key=lambda o: o["heat"])[len(opts) // 2]
    lines = []
    for o in opts:
        rows = ("more glass in the top row, tucked under the balcony, which shades it from the high summer sun" if o["top"] > o["bottom"] + 0.05 else
                "more glass in the bottom row" if o["bottom"] > o["top"] + 0.05 else
                "about the same glass in both rows")
        line = f'- {o["name"]}: glass covers {in_words(o["wwr"])} of the wall, {rows}.'
        if o is ref:
            lo = min(opts, key=lambda x: x["heat"])
            hi = max(opts, key=lambda x: x["heat"])
            def vs(phrase, other):                      # "half as much daylight again AS", "a third less heat THAN"
                return f'{phrase} {"as" if phrase.endswith("again") else "than"} {other["name"]}'
            line += (f' The middle option: {vs(change_in_words(o["daylight"], lo["daylight"], "daylight"), lo)},'
                     f' and {vs(change_in_words(o["heat"], hi["heat"], "summer heat"), hi)}.')
        else:
            line += (f' Compared with {ref["name"]}: {change_in_words(o["daylight"], ref["daylight"], "daylight")}'
                     f' and {change_in_words(o["heat"], ref["heat"], "summer heat")}.')
        lines.append(line)
    return "\n".join(lines)


def numbers(text):
    return {n.replace(",", "").lstrip("+") for n in re.findall(r"[+\-−]?\d[\d,]*(?:\.\d+)?", text.replace("−", "-"))}


def figures(opts):
    """The numbers line printed under each option: computed here, never written by the model."""
    ref = sorted(opts, key=lambda o: o["heat"])[len(opts) // 2]
    out = []
    for o in opts:
        f = f'{round(o["wwr"] * 100)} % glass · daylight {o["daylight"]:.1f} % · summer heat {round(o["heat"], -1):,.0f} kWh'
        if o is not ref:
            f += f' ({pct(o["daylight"], ref["daylight"]):+d} % light, {pct(o["heat"], ref["heat"]):+d} % heat vs {ref["name"]})'
        out.append(f.replace("-", "−"))
    return out


SIZES = ["twice", "double", "two thirds", "three quarters", "half", "a third", "a quarter", "a sixth", "a tenth"]


def problems(ex, opts, facts):
    """What the digit-free prose can still get wrong: digits, sizes that aren't on the option's own fact
    line ('twice as much light' when the sheet says 'half as much again'), and the glass on the wrong row."""
    lines = facts.splitlines()
    out = []
    for o, line in zip(ex.options, lines):
        txt = (o.headline + " " + o.explanation).lower()
        out += ["digit %s" % n for n in numbers(txt)]
        line_l, rest = line.lower(), txt
        for w in SIZES:                               # longest first, so "two thirds" isn't also read as "a third"
            if w in rest:
                if w not in line_l:
                    out.append(f'{o.name}: "{w}" is not on its fact line')
                rest = rest.replace(w, "")
        for row in ("top", "bottom"):
            other = "bottom" if row == "top" else "top"
            if f"more glass in the {row} row" in line_l and (f"{other} row" in txt and "balcony" in txt.split(f"{other} row")[1][:40]
                                                             or f"more glass in the {other}" in txt):
                out.append(f"{o.name}: glass put in the {other} row")
    out += ["digit %s" % n for n in numbers(ex.recommendation)]
    return out


def explain_options(opts, model=MODEL, tries=4):
    """Temperature 0 with a fixed seed is repeatable; if the checks fail, try the next seed."""
    for seed in range(tries):
        facts, ex, bad = _explain_once(opts, model, seed)
        if not bad:
            break
    return facts, ex, bad


def _explain_once(opts, model, seed):
    facts = fact_sheet(opts)
    t = time.time()
    res = ollama.chat(model=model, format=Explanation.model_json_schema(), options={"temperature": 0, "seed": seed},
                      messages=[{"role": "system", "content": SYSTEM},
                                {"role": "user", "content": "Fact sheet:\n" + facts +
                                 "\n\nExplain each option in this order (name = the option name exactly as written), then recommend one."}])
    ex = Explanation.model_validate_json(res.message.content)
    bad = problems(ex, opts, facts)
    print(f"  {model} seed {seed}: {time.time() - t:.1f} s, problems: {bad or 'none'}")
    return facts, ex, bad


@hops.component(
    "/explain",
    name="Explain trade-offs",
    nickname="Explain",
    description="A local LLM explains facade options to a client, using only the numbers you give it.",
    inputs=[
        hs.HopsString("Names", "N", "Option names", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Daylight", "D", "Daylight (sky view) %", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Heat", "H", "Summer solar gain on the glass, kWh", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Glass", "G", "Glass-to-wall ratio 0-1", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Top", "T", "Mean opening of the top row 0-1", access=hs.HopsParamAccess.LIST),
        hs.HopsNumber("Bottom", "B", "Mean opening of the bottom row 0-1", access=hs.HopsParamAccess.LIST),
    ],
    outputs=[
        hs.HopsString("Headlines", "H", "One short headline per option"),
        hs.HopsString("Explanations", "E", "One paragraph per option"),
        hs.HopsString("Figures", "N", "The exact numbers for each option, computed, not generated"),
        hs.HopsString("Recommendation", "R", "Which one, and for whom"),
        hs.HopsString("Facts", "F", "The fact sheet the model was given"),
        hs.HopsString("Check", "C", "Numbers in the text that are not on the fact sheet"),
    ],
)
def explain(names, daylight, heat, glass, top, bottom):
    opts = [dict(name=n, daylight=d, heat=h, wwr=g, top=t, bottom=b)
            for n, d, h, g, t, b in zip(names, daylight, heat, glass, top, bottom)]
    facts, ex, invented = explain_options(opts)
    return ([o.headline for o in ex.options], [o.explanation for o in ex.options], figures(opts),
            ex.recommendation, facts,
            "ok: no digits, sizes and rows match the fact sheet" if not invented else "check: " + "; ".join(invented))


def picks_from_pareto():
    """The 3 options picked in pareto.py, as /explain inputs (for testing without Grasshopper)."""
    p = json.load(open(Path(__file__).parent / "out" / "pareto.json"))
    by_n = {d["n"]: d for d in p["designs"]}
    names = {"cool": "Option A (shaded)", "balanced": "Option B (balanced)", "bright": "Option C (bright)"}
    return [dict(name=names[k], **{f: by_n[n][f] for f in ("daylight", "heat", "wwr", "top", "bottom")})
            for k, n in p["picks"].items()]


if __name__ == "__main__":
    if "--test" in sys.argv:                          # run once on the picks, print, save out/explanation.json
        facts, ex, invented = explain_options(picks_from_pareto())
        print(facts, "\n")
        opts = picks_from_pareto()
        for o, f in zip(ex.options, figures(opts)):
            print(f"{o.name}: {o.headline}\n  {o.explanation}\n  [{f}]\n")
        print("Recommendation:", ex.recommendation, "\nCheck:", invented or "ok")
        json.dump({"facts": facts, **ex.model_dump(), "figures": figures(opts), "invented_numbers": invented},
                  open(Path(__file__).parent / "out" / "explanation.json", "w"), indent=1)
    else:
        app.run(host="127.0.0.1", port=6501, debug=False)
