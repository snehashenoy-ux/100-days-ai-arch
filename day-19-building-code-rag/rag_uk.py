"""The UK version: ask Approved Documents K and M, answer only from them, cite document and page.

    .venv/bin/python ingest_uk.py                                  # once
    .venv/bin/python rag_uk.py "minimum stair width in a dwelling?"

Same pipeline as rag.py, three differences:
- No rewrite step: the question and the documents are both English, so the question is embedded as is.
- Three documents, so a citation names the document as well as the printed page: [K p. 8], [M1 p. 12].
- Rules split by building type: K's headings say "For dwellings" / "For buildings other than dwellings",
  M has one volume for each. Every passage carries its heading, and the prompt tells the model to
  check which building type a rule is for, rather than the CTE's uso general / uso restringido.
"""
import re
import sys

import chromadb
import ollama

from ingest_uk import DOCS
from rag import CTX, EMBED, HERE, LLM

K = 8
MARGIN = 0.06
NAMES = {"K": "Approved Document K", "M1": "Approved Document M vol 1 (dwellings)",
         "M2": "Approved Document M vol 2 (buildings other than dwellings)"}
PDFS = {code: str(HERE / path) for code, path, _ in DOCS}

ANSWER_PROMPT = """You answer questions about the building regulations for England, Approved Documents K and M,
from the passages given. Each passage is labelled with its document and printed page:
K = Approved Document K (stairs, ramps, guarding), M1 = Approved Document M volume 1 (dwellings),
M2 = Approved Document M volume 2 (buildings other than dwellings).
Each passage's heading says which buildings it is for ("For dwellings", "For buildings other than
dwellings", "For all buildings"); M1 is for dwellings, M2 for other buildings. Check it.
A private stair (Table 1.1) is one used by a single dwelling. Gradients are ratios: 1:12 is steeper
than 1:15, which is steeper than 1:20 (the smaller the second number, the steeper). Answer first for the building type the
question asks about (housing, house, flat, home = dwellings). If a rule only applies in some cases ("in exceptional
circumstances", "where…"), say so. If a table gives the value case by case (one row per length, size
or type), give every row's value with its case, steepest or largest first.

Reply with exactly two lines and nothing else:
QUOTE: <the sentence or table row that answers the question, copied word for word> [<doc> p. <page>]
ANSWER: <one sentence: the value, unit and the buildings it is for> [<doc> p. <page>]

Example (for a question about lift doors):
QUOTE: a. The lift door has a minimum clear opening width of 800mm. [M1 p. 21]
ANSWER: In a Category M4(2) dwelling, a lift door needs a clear opening of at least 800mm [M1 p. 21].

For QUOTE, pick a sentence that states the value itself, not one that only refers to another
document ("meet the provisions of Part K"). Use only the passages. Let the citations say where a value comes from: don't write "Part K"
or "Part M" in the answer. If none of them answers the question, reply exactly:
QUOTE: none
ANSWER: The documents don't say."""

CITE = re.compile(r"\[(K|M1|M2),?\s*p\.\s*(\d+)\]")
_col = None


def col():
    global _col
    if _col is None:
        _col = chromadb.PersistentClient(str(HERE / "db")).get_collection("uk_code")
    return _col


def retrieve(q, k=K):
    emb = ollama.embed(model=EMBED, input=[f"search_query: {q}"])["embeddings"]
    r = col().query(query_embeddings=emb, n_results=k)
    ps = [{"id": i, "text": d, "dist": dist, **m}
          for i, d, m, dist in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0])]
    return [p for i, p in enumerate(ps) if i < 3 or p["dist"] <= ps[0]["dist"] + MARGIN]


def context(passages):
    return "\n\n".join(f"[Passage {n} | {p['doc']} p. {p['page']} | {p['section']} | para {p['para']}]\n{p['text']}"
                       for n, p in enumerate(passages, 1))


def answer(q, passages, stream=False):
    msgs = [{"role": "system", "content": ANSWER_PROMPT},
            {"role": "user", "content": f"Passages:\n\n{context(passages)}\n\nQuestion: {q}"}]
    r = ollama.chat(model=LLM, messages=msgs, options={"temperature": 0, "num_ctx": CTX}, stream=stream)
    if stream:
        return (chunk["message"]["content"] for chunk in r)
    return r["message"]["content"].strip()


def split(reply):
    """The first QUOTE and the first ANSWER, in either order; anything after a second QUOTE is dropped."""
    q = re.search(r"QUOTE:\s*(.*?)\s*(?=ANSWER:|$)", reply, re.S)
    a = re.search(r"ANSWER:\s*(.*?)\s*(?=QUOTE:|$)", reply, re.S)
    if q and a:
        quote = q[1].strip().strip('"')
        return ("" if quote.lower().startswith("none") else quote), a[1].strip()
    m = re.search(r"QUOTE:\s*(.*?)\s*ANSWER:\s*(.*)", reply, re.S)
    if not m:
        return "", reply.strip()
    quote = m[1].strip()
    return ("" if quote.lower().startswith("none") else quote), m[2].strip()


def cites(text):
    """[(doc, printed page)] in order of first mention."""
    out = []
    for d, p in CITE.findall(text):
        if (d, p) not in out:
            out.append((d, p))
    return out


def nums(text):
    return set(re.findall(r"\d+(?:\.\d+)?", text.replace(",", "")))


def unverified(answer, passages):
    """Numbers in the answer that no passage on a cited (document, page) contains."""
    cs = set(cites(answer))
    pool = set().union(*(nums(p["text"]) for p in passages if (p["doc"], p["page"]) in cs)) if cs else set()
    text = re.sub(r"M4\(\d\)|Category \d|Part [A-Z]", "", CITE.sub("", answer))     # names, not values
    return sorted(n for n in nums(text) if n not in pool)


def words(text):
    return re.findall(r"[a-z]{4,}|\d+", text.lower())


def quote_found(quote, passages):
    """Is the quote really in a passage on the page it cites? (Most of its words, in any order.)"""
    q = words(CITE.sub("", quote))
    for p in passages:
        if not q or (CITE.search(quote) and (p["doc"], p["page"]) not in set(cites(quote))):
            continue
        have = set(words(p["text"]))
        if sum(w in have for w in q) >= 0.85 * len(q):
            return True
    return False


def categories(answer, passages):
    """M1 rules each belong to one dwelling category; the model keeps leaving it out. For every M1
    citation in a sentence that doesn't name a category, add a sentence that does (from the passage
    heading, so it can't be wrong)."""
    notes = []
    for sent in re.split(r"(?<=[.\]])\s+(?=[A-Z])", answer):
        if re.search(r"Category|M4\(", sent):
            continue
        for d, page in cites(sent):
            sec = next((p["section"] for p in passages if (p["doc"], p["page"]) == (d, page)), "")
            if d == "M1" and sec.startswith("Category"):
                cat = sec.split(" · ")[0]
                note = f" That rule is for {cat[0].lower() + cat[1:]} [M1 p. {page}]."
                if note not in notes:
                    notes.append(note)
    return "".join(notes)


def pdf_page(doc, page, passages):
    """The PDF page index (1-based) of a printed page, from the passages (they carry both)."""
    for p in passages:
        if p["doc"] == doc and p["page"] == page:
            return p["pdf_page"]
    return None


def ask(q):
    ps = retrieve(q)
    quote, a = split(answer(q, ps))
    if quote and not quote_found(quote, ps):
        quote = ""                                    # a paraphrase posing as a quote: don't show it
    a += categories(a, ps)
    return {"question": q, "answer": a, "quote": quote, "cites": cites(a),
            "unverified": unverified(a, ps), "passages": ps}


if __name__ == "__main__":
    r = ask(" ".join(sys.argv[1:]) or "minimum stair width in a dwelling?")
    for p in r["passages"]:
        print(f"  {p['dist']:.3f}  {p['doc']:2} p.{p['page']:<3} {p['para'][:10]:10} {p['section'][:60]}")
    print("\n" + r["answer"])
    if r["unverified"]:
        print("not found in the cited pages:", r["unverified"])
    if r["quote"]:
        print("\n«" + r["quote"] + "»")
