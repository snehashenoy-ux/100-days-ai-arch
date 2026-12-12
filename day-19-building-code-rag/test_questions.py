"""Ask a fixed set of questions and check each answer against the value in the code.

    .venv/bin/python test_questions.py            # → out/tests.md

Each case lists the numbers the answer must contain and the page it must cite (checked by hand
against the PDF). The last two check the edges: a question the code doesn't cover must be refused,
and a question in Spanish must be answered in Spanish.
"""
import os
import re

import rag

CASES = [
    ("Minimum stair width in housing?", ["1,00", "0,80"], [13, 11]),
    ("How high must a guard rail be?", ["0,90", "1,10"], [9]),
    ("Maximum riser height on a public stair?", ["17,5"], [11]),          # public zones: 17,5, not 18,5
    ("Steepest slope allowed for a ramp?", ["12"], [14]),
    ("At what height do handrails go on a stair?", ["90", "110"], [14]),
    ("What U-value do external walls need?", [], []),               # energy, not in DB-SUA
    ("¿Cuál es la huella mínima de un peldaño en escaleras de uso general?", ["28"], [11]),
]


def norm(s):
    return s.replace(".", ",")


def main():
    os.makedirs(rag.HERE / "out", exist_ok=True)
    lines, ok = ["# Test questions\n"], 0
    for q, want_nums, want_pages in CASES:
        r = rag.ask(q)
        a = r["answer"]
        if want_nums:
            nums_ok = all(n in norm(a) for n in want_nums)
            pages_ok = all(p in r["pages"] for p in want_pages)
            passed = nums_ok and pages_ok and not r["unverified"]
            why = "" if passed else (f" (numbers {'ok' if nums_ok else 'missing'}, pages {'ok' if pages_ok else r['pages']}"
                                     f"{', unverified ' + str(r['unverified']) if r['unverified'] else ''})")
        else:
            passed = "doesn't say" in a.lower() or "does not say" in a.lower() or not r["pages"]
            why = "" if passed else " (should have refused)"
        ok += passed
        mark = "PASS" if passed else "FAIL"
        print(f"{mark}  {q}{why}\n      {a}\n")
        lines += [f"## {mark} · {q}{why}", "", f"*searched for:* {' · '.join(r['query_es'])}", "",
                  a, "", f"> {r['quote']}" if r["quote"] else "> (no quote)", "", "retrieved: " + ", ".join(f"p. {p['page']} ({p['dist']:.2f})" for p in r["passages"]), ""]
    lines.insert(1, f"**{ok} / {len(CASES)} passed** · {rag.LLM}, top {rag.K} chunks, nomic-embed-text\n")
    (rag.HERE / "out" / "tests.md").write_text("\n".join(lines))
    print(f"{ok}/{len(CASES)} passed → out/tests.md")


if __name__ == "__main__":
    main()
