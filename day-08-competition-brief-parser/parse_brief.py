"""Day 08 · Competition Brief Parser
Turn a competition brief PDF into an area schedule (CSV) and a programme chart,
using a local LLM (Ollama).

    .venv/bin/python parse_brief.py briefs/brief_01.pdf
    .venv/bin/python parse_brief.py briefs/brief_01.pdf --model qwen2.5:7b --out out/
    .venv/bin/python parse_brief.py briefs/brief_01.pdf --pages 12-14     # skip page detection

Writes out/<brief>/programme.csv, programme.json, programme.png and before_after.png.
"""
import argparse
import json
import re
from pathlib import Path

import ollama
import pandas as pd
from pydantic import ValidationError
from pypdf import PdfReader

from chart import before_after, programme_chart
from schema import CATEGORIES, Programme

MODEL = "qwen2.5:14b"
HERE = Path(__file__).parent

# A page is a candidate if it mentions areas or the programme.
AREA_RE = re.compile(r"\b(m²|m2|sqm|sq\.?\s?m|sq\.?\s?ft|square (metres|meters|feet))\b|programme|program|schedule of accommodation|area schedule|superficie", re.I)
SQFT_TO_M2 = 0.092903

SYSTEM = """You read architecture competition briefs and extract the area schedule
(the list of spaces the building must contain).

Rules:
- List every space that has an area. Skip spaces with no area.
- area_m2 is the area of ONE unit. If the brief says "4 studios, 120 m² total", use area_m2=30, count=4.
- If the brief gives a range like "80-100 m²", use the midpoint.
- If areas are in square feet, convert to m² (1 sq ft = 0.0929 m²).
- Do not list a group total AND its sub-spaces. If a group has sub-spaces with areas, list only the sub-spaces.
- quote must be copied exactly from the page text, short (under 15 words), and MUST include the area number
  and its unit, e.g. "Main reading room ...... 400 m2" or "Offices: 3 x 20 m2".
- Count carefully: "6 rooms, 120 m2 in total" means count=6, area_m2=20. "3 x 20 m2" means count=3, area_m2=20.
- source_page is the number after "=== PAGE" above the text you quote.
- category is one of: """ + ", ".join(CATEGORIES) + """.
Reply with JSON only."""


# ------------------------------------------------------------------ pdf
def read_pages(pdf: Path) -> dict[int, str]:
    """Text per page. pypdf first; pypdfium2 for pages pypdf chokes on
    (huge drawing streams, odd encodings)."""
    reader = PdfReader(pdf)
    out, fallback = {}, None
    for i, p in enumerate(reader.pages):
        try:
            out[i + 1] = p.extract_text() or ""
        except Exception as e:
            if fallback is None:
                import pypdfium2 as pdfium
                fallback = pdfium.PdfDocument(str(pdf))
            print(f"  page {i + 1}: pypdf failed ({type(e).__name__}), using pdfium")
            out[i + 1] = fallback[i].get_textpage().get_text_range()
    return out


def parse_range(spec: str) -> list[int]:
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


TOTAL_RE = re.compile(r"(total|gross)[^\n]{0,40}?area[^\n\d]{0,60}?([\d][\d.,]*)\s*(m²|m2|sqm)", re.I)


def stated_total(pages: dict[int, str], numbers: list[int]) -> tuple[float, str] | None:
    """Regex for the brief's stated total, on the programme pages only.
    Room schedules list NET areas, so a 'net' total wins over a 'gross' one."""
    found = []
    for n in numbers:
        for m in TOTAL_RE.finditer(pages[n]):
            kind = "net" if re.search(r"\bnet\b", m.group(0), re.I) else "gross"
            found.append((float(m.group(2).replace(",", "")), kind))
    return next((f for f in found if f[1] == "net"), None) or (found[0] if found else None)


def candidate_pages(pages: dict[int, str]) -> list[int]:
    """Pages that mention areas, plus the page after each (tables split across pages)."""
    hits = {n for n, t in pages.items() if len(AREA_RE.findall(t)) >= 2}
    hits |= {n + 1 for n in hits if n + 1 in pages and AREA_RE.search(pages[n + 1])}
    return sorted(hits)


def chunks(pages: dict[int, str], numbers: list[int], max_chars: int = 9000) -> list[str]:
    """Group neighbouring candidate pages so a split table stays in one prompt."""
    groups, cur = [], ""
    for n in numbers:
        block = f"=== PAGE {n} ===\n{pages[n].strip()}\n"
        if cur and len(cur) + len(block) > max_chars:
            groups.append(cur)
            cur = ""
        cur += block
    if cur:
        groups.append(cur)
    return groups


# ------------------------------------------------------------------ llm
def ask(text: str, model: str, retries: int = 2) -> Programme:
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": text}]
    for attempt in range(retries + 1):
        reply = ollama.chat(model=model, messages=messages,
                            format=Programme.model_json_schema(),
                            options={"temperature": 0})
        raw = reply["message"]["content"]
        try:
            return Programme.model_validate_json(raw)
        except ValidationError as e:
            print(f"  ! invalid JSON (attempt {attempt + 1}): {e.error_count()} errors, retrying")
            messages += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"That JSON was invalid:\n{e}\nFix it and reply with JSON only."}]
    raise RuntimeError("model never returned valid JSON")


# ------------------------------------------------------------------ checks
def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def numbers(s: str) -> list[float]:
    """'1,500 m2' → [1500.0], '80-100' → [80.0, 100.0], '2.5' → [2.5]."""
    return [float(n.replace(",", "")) for n in re.findall(r"\d+(?:,\d{3})*(?:\.\d+)?", s)]


def quote_found(quote: str, page_text: str) -> bool:
    """The quote must really be on that page and contain a number. Loose on whitespace."""
    q, t = norm(quote), norm(page_text)
    if not re.search(r"\d", q):
        return False                      # a bare room name proves nothing
    if q.replace("m²", "m2") in t.replace("m²", "m2"):
        return True
    # pypdf often breaks table cells into odd spacing: fall back to "all numbers in the quote are on the page"
    page_nums = set(numbers(t))
    return all(n in page_nums for n in numbers(q))


def numbers_agree(area: float, count: int, quote: str) -> bool:
    """area_m2 or area_m2 × count must be explainable by a number in the quote."""
    nums = numbers(quote)
    targets = {round(area, 1), round(area * count, 1)}
    for n in nums:
        cands = {round(n, 1), round(n * SQFT_TO_M2, 1)}
        if cands & targets:
            return True
    if len(nums) >= 2:                    # range → midpoint
        mid = round((nums[0] + nums[1]) / 2, 1)
        if mid in targets or round(mid * SQFT_TO_M2, 1) in targets:
            return True
    return False


def to_table(progs: list[Programme], pages: dict[int, str]) -> pd.DataFrame:
    rows = []
    for prog in progs:
        for s in prog.spaces:
            note = []
            if s.category not in CATEGORIES:
                note.append(f"category '{s.category}' → other")
                s.category = "other"
            if re.search(r"sq\.?\s?ft|square feet", s.quote, re.I):
                note.append("converted from sq ft")
            if re.search(r"\d\s*[-–]\s*\d", s.quote):
                note.append("range → midpoint")
            ok = quote_found(s.quote, pages.get(s.source_page, ""))
            if not ok:
                note.append("QUOTE NOT FOUND on page")
            elif not numbers_agree(s.area_m2, s.count, s.quote):
                ok = False
                note.append("area/count don't match the quote")
            if re.search(r"\b(\d+)\s*(rooms|units|x|×)", s.quote, re.I) and s.count == 1:
                ok = False
                note.append("quote mentions several units but count=1")
            rows.append({**s.model_dump(), "total_m2": round(s.area_m2 * s.count, 1),
                         "verified": ok, "note": "; ".join(note)})
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    # Same space found in two overlapping chunks → keep one.
    df["_key"] = df["name"].map(norm) + "|" + df["area_m2"].round(1).astype(str)
    df = df.drop_duplicates("_key").drop(columns="_key")
    cols = ["name", "category", "area_m2", "count", "total_m2", "source_page", "verified", "quote", "note"]
    return df[cols].sort_values("total_m2", ascending=False).reset_index(drop=True)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--pages", help="pages to read, e.g. 12-14,20 (default: auto-detect)")
    ap.add_argument("--out", type=Path, default=HERE / "out")
    args = ap.parse_args()

    pages = read_pages(args.pdf)
    numbers = parse_range(args.pages) if args.pages else candidate_pages(pages)
    if not numbers:
        raise SystemExit("No pages mention areas. Is the PDF a scan? Try --pages.")
    print(f"{args.pdf.name}: {len(pages)} pages, reading {numbers}")

    progs = []
    for i, text in enumerate(chunks(pages, numbers), 1):
        print(f"  chunk {i}: asking {args.model} …")
        progs.append(ask(text, args.model))

    df = to_table(progs, pages)
    if df.empty:
        raise SystemExit("The model found no spaces with areas.")

    project = next((p.project for p in progs if p.project), args.pdf.stem)
    llm_total = next((p.stated_total_m2 for p in progs if p.stated_total_m2), None)
    regex_total = stated_total(pages, numbers)
    if regex_total and (regex_total[1] == "net" or not llm_total):
        stated, stated_kind = regex_total
    else:
        stated, stated_kind = llm_total, "stated"
    parsed = df["total_m2"].sum()

    out = args.out / args.pdf.stem
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "programme.csv", index=False)
    (out / "programme.json").write_text(json.dumps(
        {"project": project, "stated_total_m2": stated, "parsed_total_m2": round(parsed, 1),
         "pages_read": numbers, "model": args.model, "spaces": df.to_dict("records")},
        indent=2, ensure_ascii=False))
    programme_chart(df, project, out / "programme.png")
    before_after(args.pdf, numbers[0], out / "programme.png", out / "before_after.png")

    print(f"\n{len(df)} spaces · parsed total {parsed:,.0f} m²", end="")
    if stated:
        print(f" · brief says {stated:,.0f} m² {stated_kind} ({(parsed - stated) / stated:+.0%})")
    else:
        print(" · brief states no total")
    bad = (~df["verified"]).sum()
    if bad:
        print(f"{bad} rows have a quote that is not on its page: check them in programme.csv")
    print(f"→ {out}/")


if __name__ == "__main__":
    main()
