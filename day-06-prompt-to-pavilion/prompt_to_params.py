"""Day 06 · Prompt-to-Pavilion
Turn a sentence into pavilion parameters with a local LLM (Ollama), then
write them to JSON for Grasshopper to read.

    .venv/bin/python prompt_to_params.py "a light, porous canopy for a plaza"
    .venv/bin/python prompt_to_params.py "..." --name porous_canopy
    .venv/bin/python prompt_to_params.py --use porous_canopy     # switch Grasshopper to a saved one
    .venv/bin/python prompt_to_params.py --list

Every run saves params/<name>.json and copies it to params.json, the file
Grasshopper watches. Changing that file changes the geometry.
"""
import argparse
import json
import re
import shutil
from pathlib import Path

import ollama
from pydantic import BaseModel, Field, ValidationError

MODEL = "qwen2.5:14b"
HERE = Path(__file__).parent
SAVED = HERE / "params"
ACTIVE = HERE / "params.json"


# ------------------------------------------------------------------ schema
# The "contract" between the LLM and Grasshopper. Ollama forces the reply into
# this JSON *shape*, but it does NOT enforce the min/max limits (the first test
# returned opening=80, meaning 80%). So the limits are also written into the
# prompt, pydantic checks them, errors are sent back for a retry, and as a last
# resort values are clamped. Grasshopper never receives impossible numbers.
class Pavilion(BaseModel):
    span: float = Field(ge=8, le=30, description="Length of the canopy in metres")
    depth: float = Field(ge=6, le=20, description="Width of the canopy in metres")
    height: float = Field(ge=3, le=9, description="Peak height in metres")
    cells: int = Field(ge=15, le=150, description="Number of Voronoi cells; porous/delicate = many small cells, heavy/solid = few big cells")
    opening: float = Field(ge=0.3, le=0.9, description="Size of the hole in each cell, 0.3 = mostly closed and sheltering, 0.9 = almost all open and light")
    curvature: float = Field(ge=0, le=1, description="0 = barrel vault curved in one direction, 1 = dome curved in both directions")
    member: float = Field(ge=0.05, le=0.3, description="Frame thickness in metres; light = thin, heavy = thick")
    seed: int = Field(ge=0, le=9999, description="Random seed for the cell pattern")
    rationale: str = Field(description="One sentence explaining how the prompt led to these numbers")


SYSTEM = """You are a parametric architect. Translate the user's description of a pavilion
into numeric parameters for a Voronoi gridshell (a curved lattice canopy).

Think about what each word implies:
- light, airy, porous, delicate -> many cells, large openings, thin members
- heavy, sheltering, solid, rainy, protective -> fewer cells, small openings, thick members
- tall, monumental -> greater height; intimate, low -> lower height
- dome, enclosing, nest -> high curvature; vault, tunnel, walkway, canopy -> low curvature
- plaza, market, gathering -> larger span; kiosk, reading nook -> smaller span

Use the full range of each parameter when the prompt is extreme. Reply with JSON only.

Allowed ranges (stay inside them; fractions are decimals, not percentages):
"""


def ranges() -> str:
    lines = []
    for name, f in Pavilion.model_fields.items():
        lo = next((m.ge for m in f.metadata if hasattr(m, "ge")), None)
        hi = next((m.le for m in f.metadata if hasattr(m, "le")), None)
        span = f"{lo} to {hi}" if lo is not None else "text"
        lines.append(f"- {name}: {span}. {f.description}")
    return "\n".join(lines)


def clamp(raw: dict) -> Pavilion:
    """Last resort: pull every number back inside its range."""
    out = {}
    for name, f in Pavilion.model_fields.items():
        v = raw.get(name)
        lo = next((m.ge for m in f.metadata if hasattr(m, "ge")), None)
        hi = next((m.le for m in f.metadata if hasattr(m, "le")), None)
        if lo is not None:
            v = min(max(float(v if v is not None else lo), lo), hi)
            if f.annotation is int:
                v = int(round(v))
        out[name] = v if v is not None else ""
    return Pavilion(**out)


def ask(prompt: str, tries: int = 3) -> Pavilion:
    messages = [{"role": "system", "content": SYSTEM + ranges()}, {"role": "user", "content": prompt}]
    for attempt in range(1, tries + 1):
        r = ollama.chat(model=MODEL, messages=messages, format=Pavilion.model_json_schema(),
                        options={"temperature": 0.4})
        try:
            return Pavilion.model_validate_json(r.message.content)
        except ValidationError as e:
            problems = "; ".join(f"{err['loc'][0]}={err['input']} ({err['msg']})" for err in e.errors())
            print(f"  attempt {attempt}: out of range -> {problems}")
            messages += [{"role": "assistant", "content": r.message.content},
                         {"role": "user", "content": f"These values are outside the allowed ranges: {problems}. "
                                                     "Return the JSON again with every value inside its range."}]
    print("  still out of range, clamping values into range")
    return clamp(json.loads(r.message.content))


def slug(text: str) -> str:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return "_".join(words[:4]) or "pavilion"


def activate(path: Path) -> None:
    shutil.copyfile(path, ACTIVE)
    print(f"Grasshopper now reads: {path.name}  ->  {ACTIVE.name}")


def show(data: dict) -> None:
    for k, v in data.items():
        if k not in ("rationale", "prompt"):
            print(f"  {k:<10} {v}")
    print(f"\n  why: {data['rationale']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt", nargs="?", help="describe the pavilion")
    ap.add_argument("--name", help="file name for this pavilion (default: from the prompt)")
    ap.add_argument("--use", help="switch params.json to a saved pavilion, no LLM")
    ap.add_argument("--list", action="store_true", help="list saved pavilions")
    a = ap.parse_args()
    SAVED.mkdir(exist_ok=True)

    if a.list:
        for p in sorted(SAVED.glob("*.json")):
            print(f"{p.stem:<28} {json.loads(p.read_text()).get('prompt', '')}")
        return
    if a.use:
        path = SAVED / f"{a.use}.json"
        if not path.exists():
            raise SystemExit(f"No saved pavilion called {a.use!r}. Try --list.")
        show(json.loads(path.read_text()))
        activate(path)
        return
    if not a.prompt:
        ap.error("give a prompt, --use NAME or --list")

    print(f"Asking {MODEL}…")
    pav = ask(a.prompt)
    data = {"prompt": a.prompt, **pav.model_dump()}
    path = SAVED / f"{a.name or slug(a.prompt)}.json"
    path.write_text(json.dumps(data, indent=2))
    show(data)
    print(f"\nSaved {path.relative_to(HERE)}")
    activate(path)


if __name__ == "__main__":
    main()
