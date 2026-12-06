"""Day 09 · bridge between Grasshopper and advisor.py.

The Grasshopper component (IronPython 2.7) can't run advisor.py, so it writes a
JSON request and calls this script with the project's own Python:

    .venv/bin/python gh_bridge.py request.json   →  prints a JSON reply

Request:  {"heights": {...}, "cells": [[group, z, hours, area], ...],
           "possible": 10, "ask": true, "log": false, "model": "qwen2.5:14b"}
Reply:    {"summary": {...}, "advice": {...} | null, "checks": [...] | null}
"""
import json
import sys
from pathlib import Path

import advisor

HERE = Path(__file__).parent


def main():
    req = json.loads(Path(sys.argv[1]).read_text())
    summary = advisor.summarise(req["heights"], req["cells"], req.get("possible", 10))
    out = {"summary": summary, "advice": None, "checks": None}
    if req.get("ask"):
        model = req.get("model") or advisor.MODEL
        out["advice"] = advisor.ask(summary, model)
        out["checks"] = advisor.check(summary, out["advice"])
        if req.get("log"):
            advisor.log_pair(HERE / "data" / "advisor_pairs.jsonl", summary, out["advice"], out["checks"],
                             model, extra={"source": "grasshopper"})
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
