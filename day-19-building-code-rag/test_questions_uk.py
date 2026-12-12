"""The UK test set: ask Approved Documents K and M a fixed set of questions, check the values and citations.

    .venv/bin/python test_questions_uk.py         # → out/tests_uk.md

Every expected value was checked against the PDF text on the cited printed page. A case passes if
the answer's first sentence (the case asked about) holds all its numbers, cites at least one of the accepted pages, and every number in the
answer is on a page it cites. The last case must be refused (energy isn't in K or M).
"""
import os

import rag_uk

CASES = [  # question, numbers the answer must hold, accepted citations (any one)
    ("Minimum stair width in housing?", ["900"], [("K", "8")]),                   # only on sloping plots
    ("Minimum stair width in an office building?", ["1200"], [("K", "8")]),
    ("Maximum riser height for a private stair?", ["220"], [("K", "5")]),
    ("How high should guarding be on the balcony of a house?", ["1100"], [("K", "24")]),
    ("At what height does a stair handrail go?", ["900", "1000"], [("K", "14")]),
    ("Steepest gradient allowed for a ramp in a public building?", ["1:12"], [("M2", "19"), ("K", "18")]),
    ("Stair width in a Category 2 accessible dwelling?", ["850"], [("M1", "18")]),
    ("What U-value do external walls need?", [], []),
]


def main():
    os.makedirs(rag_uk.HERE / "out", exist_ok=True)
    lines, ok = ["# Test questions: Approved Documents K and M\n"], 0
    for q, want_nums, want_cites in CASES:
        r = rag_uk.ask(q)
        a = r["answer"]
        if want_nums:
            first = a.split("]")[0]                    # the answer for the case asked about comes first
            nums_ok = all(n in first.replace(",", "") for n in want_nums)
            cites_ok = any(c in r["cites"] for c in want_cites)
            passed = nums_ok and cites_ok and not r["unverified"]
            why = "" if passed else (f" (numbers {'ok' if nums_ok else 'missing'}, cites {'ok' if cites_ok else r['cites']}"
                                     f"{', unverified ' + str(r['unverified']) if r['unverified'] else ''})")
        else:
            passed = "don't say" in a.lower() or "do not say" in a.lower() or not r["cites"]
            why = "" if passed else " (should have refused)"
        ok += passed
        mark = "PASS" if passed else "FAIL"
        print(f"{mark}  {q}{why}\n      {a}\n")
        lines += [f"## {mark} · {q}{why}", "", a, "", f"> {r['quote']}" if r["quote"] else "> (no quote)", "",
                  "retrieved: " + ", ".join(f"{p['doc']} p. {p['page']} ({p['dist']:.2f})" for p in r["passages"]), ""]
    lines.insert(1, f"**{ok} / {len(CASES)} passed** · {rag_uk.LLM}, top {rag_uk.K} chunks, nomic-embed-text\n")
    (rag_uk.HERE / "out" / "tests_uk.md").write_text("\n".join(lines))
    print(f"{ok}/{len(CASES)} passed → out/tests_uk.md")


if __name__ == "__main__":
    main()
