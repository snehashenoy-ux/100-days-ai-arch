"""Day 09 · summary → LLM → checked advice → logged pair.

Standard library only, so the same file runs inside a Rhino 8 Grasshopper
Python 3 component (see gh/advisor_component.py) and from the terminal.
"""
import datetime
import json
import re
import urllib.request

OLLAMA = "http://localhost:11434/api/chat"
MODEL = "qwen2.5:14b"
SIDES = ["north", "east", "south", "west"]
FACES = {"north": "south", "east": "west", "south": "north", "west": "east"}
H_MIN, H_MAX = 6.0, 30.0
RULE_H = 2.0      # rule of thumb, see summarise()


# ------------------------------------------------------------------ summary
def _mean(xs, ws):
    tw = sum(ws)
    return round(sum(x * w for x, w in zip(xs, ws)) / tw, 1) if tw else None


def summarise(heights, cells, possible_hours, period="21 March, 08:00-18:00"):
    """cells: iterable of (group, z, hours, area). group is 'courtyard' or a side.
    Returns the small JSON the LLM sees."""
    by = {}
    for g, z, h, a in cells:
        by.setdefault(g, []).append((z, h, a))
    court = by.get("courtyard", [])
    c_area = sum(a for _, _, a in court)
    out = {
        "site": "Eixample block, Barcelona (41.39 N). Square ring around a courtyard, 4 wings.",
        "period": period,
        "possible_sun_hours": possible_hours,
        "heights_m": {f"h_{s}": heights[f"h_{s}"] for s in SIDES},
        "courtyard": {
            "area_m2": round(c_area),
            "mean_sun_h": _mean([h for _, h, _ in court], [a for *_, a in court]),
            "pct_area_with_2h_or_more": round(100 * sum(a for _, h, a in court if h >= RULE_H) / c_area, 1) if c_area else None,
            "note": "2 h on 21 March is a common rule of thumb (BRE-style), not a Spanish code requirement",
        },
        "wings": {},
    }
    for s in SIDES:
        rows = by.get(s, [])
        if not rows:
            continue
        h_top = heights[f"h_{s}"]
        bands = {"ground_floor": [r for r in rows if r[0] < 4],
                 "middle_floors": [r for r in rows if 4 <= r[0] < h_top - 6],
                 "top_floors": [r for r in rows if r[0] >= max(4, h_top - 6)]}
        w = {"inner_facade_faces": FACES[s],
             "mean_sun_h": _mean([h for _, h, _ in rows], [a for *_, a in rows]),
             "min_sun_h": round(min(h for _, h, _ in rows), 1)}
        for name, rr in bands.items():
            if rr:
                w[f"{name}_mean_sun_h"] = _mean([h for _, h, _ in rr], [a for *_, a in rr])
        out["wings"][s] = w
    return out


# ------------------------------------------------------------------ llm
SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "suggestions": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "action": {"type": "string"},
                    "slider": {"type": "string", "enum": [f"h_{s}" for s in SIDES]},
                    "new_value_m": {"type": "number"},
                    "reason": {"type": "string"},
                    "expected_effect": {"type": "string"},
                },
                "required": ["action", "slider", "new_value_m", "reason", "expected_effect"],
            },
        },
    },
    "required": ["summary", "suggestions"],
}

SYSTEM = """You are an environmental design advisor for architects in Barcelona.
You get sun-hours results for one Eixample block: a square ring of 4 wings around a courtyard.
The ONLY things the architect can change are the 4 wing heights: h_north, h_east, h_south, h_west,
each between 6 and 30 m. A wing's height shades the courtyard and the facing wing.
The inner facade of the north wing faces south, the south wing's faces north, and so on.

Goal: more sun in the courtyard and on the inner facades, while removing as little building as possible.

Give exactly 3 suggestions, best first. Each one changes ONE slider to a new value.
- reason must quote at least one number exactly as it appears in the data (e.g. "courtyard 62.4% with 2 h").
- Do not use numbers that are not in the data, except the new height.
- Do not suggest anything except changing a height (no materials, trees, rotation, green roofs).
Reply with JSON only."""


def ask(summary, model=MODEL, timeout=300):
    body = {"model": model, "stream": False, "format": SCHEMA, "options": {"temperature": 0},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": json.dumps(summary, indent=1)}]}
    req = urllib.request.Request(OLLAMA, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        reply = json.loads(r.read())["message"]["content"]
    return json.loads(reply)


# ------------------------------------------------------------------ checks
def _numbers(s):
    return [float(n.replace(",", "")) for n in re.findall(r"-?\d+(?:,\d{3})*(?:\.\d+)?", s)]


def _data_numbers(obj, out=None):
    out = set() if out is None else out
    if isinstance(obj, dict):
        for v in obj.values():
            _data_numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _data_numbers(v, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out |= {round(float(obj), 1), float(round(obj))}
    elif isinstance(obj, str):
        out |= {round(n, 1) for n in _numbers(obj)}
    return out


def check(summary, advice):
    """Flag every suggestion the data can't back up. Returns a list of notes per suggestion."""
    data = _data_numbers(summary)
    results = []
    sugg = advice.get("suggestions", [])
    for s in sugg:
        notes = []
        slider = s.get("slider")
        cur = summary["heights_m"].get(slider)
        new = s.get("new_value_m")
        if cur is None:
            notes.append(f"unknown slider '{slider}'")
        else:
            if new is None or not (H_MIN <= new <= H_MAX):
                notes.append(f"new height {new} m is outside {H_MIN:g}-{H_MAX:g} m")
            elif abs(new - cur) < 0.5:
                notes.append("doesn't change the height")
            elif new > cur:
                # Physics, not the LLM: a taller wing can only cast more shadow.
                # It never adds direct sun to the courtyard or to any facade.
                notes.append(f"raises {slider} ({cur:g} → {new:g} m): more height only adds shade")
        nums = [round(n, 1) for n in _numbers(s.get("reason", ""))]
        allowed = data | {round(float(new or 0), 1), round(abs((new or 0) - (cur or 0)), 1), RULE_H}
        cited = [n for n in nums if n in data]
        invented = [n for n in nums if n not in allowed]
        if not cited:
            notes.append("reason cites no number from the data")
        if invented:
            notes.append("reason uses numbers not in the data: " + ", ".join(f"{n:g}" for n in invented))
        if re.search(r"\b(tree|green roof|rotate|material|glazing|reflect|pergola|canopy)", s.get("action", "") + s.get("reason", ""), re.I):
            notes.append("suggests something other than a height change")
        results.append({"slider": slider, "ok": not notes, "notes": notes})
    if len(sugg) != 3:
        results.append({"slider": None, "ok": False, "notes": [f"expected 3 suggestions, got {len(sugg)}"]})
    return results


def top_passing(advice, checks):
    for s, c in zip(advice.get("suggestions", []), checks):
        if c["ok"]:
            return s
    return None


# ------------------------------------------------------------------ log
def key_numbers(summary):
    w = summary["wings"]
    return {"courtyard_pct_2h": summary["courtyard"]["pct_area_with_2h_or_more"],
            "courtyard_mean_h": summary["courtyard"]["mean_sun_h"],
            "facades_mean_h": round(sum(w[s]["mean_sun_h"] for s in w) / len(w), 2)}


def rate(before, after):
    d = after["courtyard_pct_2h"] - before["courtyard_pct_2h"]
    df = after["facades_mean_h"] - before["facades_mean_h"]
    if d > 1 or (abs(d) <= 1 and df > 0.1):
        return "helped"
    if d < -1 or df < -0.1:
        return "hurt"
    return "no effect"


def log_pair(path, summary, advice, checks, model, applied=None, after=None, extra=None):
    row = {"ts": datetime.datetime.now().isoformat(timespec="seconds"), "model": model,
           "input": summary, "advice": advice, "checks": checks}
    if applied:
        before = key_numbers(summary)
        row.update(applied=applied, before=before, after=after, rating=rate(before, after))
    if extra:
        row.update(extra)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row
