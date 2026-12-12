"""Ask the building code: retrieve the passages, answer only from them, cite the pages.

    .venv/bin/python rag.py "minimum stair width in housing?"

1. Rewrite.   The code is in Spanish and nomic-embed-text matches Spanish to Spanish far better than
              English to Spanish, so the question is first rewritten as a Spanish search query in
              the code's own vocabulary ("anchura útil mínima de tramo de escalera, uso Residencial Vivienda").
2. Retrieve.  Both the original and the rewritten query are embedded; the closest chunks of either
              are merged (best distance wins).
3. Answer.    The local LLM gets only those numbered passages and must cite [p. N] after each claim,
              or say the document doesn't cover it.
"""
import re
import sys
from pathlib import Path

import chromadb
import ollama

HERE = Path(__file__).resolve().parent
EMBED = "nomic-embed-text"
LLM = "qwen2.5:14b"
REWRITER = "qwen2.5:14b"                       # same model as the answer: one model in memory, knows the terms
K = 8
CTX = 8192                                      # Ollama defaults to 2048 tokens and silently drops the start
MARGIN = 0.06                                  # cosine distance

REWRITE_PROMPT = """You turn questions into search queries for the Spanish building code CTE DB-SUA
(Documento Básico de Seguridad de utilización y accesibilidad).
Write search queries in Spanish using the code's own terms. Glossary (English → code):
  riser → contrahuella · tread, going → huella · step → peldaño · flight → tramo · landing → meseta
  stair → escalera · handrail → pasamanos · guard rail, balustrade, railing → barrera de protección
  width → anchura útil · height → altura · ramp → rampa · slope → pendiente · door → puerta
  housing, dwelling, flat → vivienda, uso Residencial Vivienda · public → uso público
  slip resistance → resbaladicidad · lighting → alumbrado · accessible → accesible
The code often has two rules for the same element: uso general (common areas, public buildings) and
uso restringido (inside a single dwelling). If the question could fall under either, write TWO
queries, one per line, one for each. Otherwise write ONE.
Reply with the queries only, one per line, no numbering, quotes or asterisks."""

ANSWER_PROMPT = """You answer questions about the Spanish building code CTE DB-SUA from the passages given.
Reply in exactly this format:
QUOTE: the sentence from the passages that answers the question, copied word for word in Spanish, then its page, e.g. [p. 11]
ANSWER: the direct answer in {lang}: the general rule first (value, unit, the condition it applies to), then at most one exception, ending with the page, e.g. [p. 11]. One or two sentences. Don't mention *uso restringido*.
Terms: contrahuella = riser, huella = tread, peldaño = step, tramo = flight, meseta = landing,
pasamanos = handrail, barrera de protección = guard rail, anchura útil = clear width, pendiente = slope.
Use only the passages. If none of them answers the question, reply exactly:
QUOTE: none
ANSWER: The document doesn't say."""

RESTRICTED_PROMPT = """Below is one passage of the Spanish building code, about *uso restringido*
(inside a single dwelling). Does it give a value that answers the question? Reply with only that
value and its unit, copied as written (e.g. 0,80 m), or the single word none."""

_col = None


def col():
    global _col
    if _col is None:
        _col = chromadb.PersistentClient(str(HERE / "db")).get_collection("code")
    return _col


def rewrite(q):
    r = ollama.chat(model=REWRITER, messages=[{"role": "system", "content": REWRITE_PROMPT},
                                              {"role": "user", "content": q}],
                    options={"temperature": 0, "num_ctx": CTX})
    lines = [ln.strip().strip('"*').lstrip("-•0123456789. ").replace("*", "") for ln in r["message"]["content"].splitlines()]
    return [ln for ln in lines if ln][:2]


def retrieve(q, k=K):
    """Returns (spanish queries, passages). Each passage: text, page, part, section, kind, dist."""
    es = rewrite(q)
    emb = ollama.embed(model=EMBED, input=[f"search_query: {x}" for x in [q, *es]])["embeddings"]
    r = col().query(query_embeddings=emb, n_results=k)
    best = {}
    for ids, docs, metas, dists in zip(r["ids"], r["documents"], r["metadatas"], r["distances"]):
        for i, d, m, dist in zip(ids, docs, metas, dists):
            if i not in best or dist < best[i]["dist"]:
                best[i] = {"id": i, "text": d, "dist": dist, **m}
    ps = sorted(best.values(), key=lambda p: p["dist"])[:k]
    # keep only passages close to the best match: weak ones are where wrong numbers come from
    return es, [p for i, p in enumerate(ps) if i < 3 or p["dist"] <= ps[0]["dist"] + MARGIN]


def context(passages):
    out = []
    for n, p in enumerate(passages, 1):
        where = " · ".join(x for x in (p["part"], p["section"]) if x)
        out.append(f"[Passage {n} | p. {p['page']} | {where}]\n{p['text']}")
    return "\n\n".join(out)


def language(q):
    """English unless the question looks Spanish: the passages are Spanish, so the model needs telling."""
    es = len(re.findall(r"[ñáéíóú¿¡]|\b(el|la|los|las|de|del|qué|cuál|cuánto|mínima?|altura|anchura)\b", q.lower()))
    return "Spanish" if es >= 2 else "English"


def answer(q, passages, stream=False):
    """The raw reply, 'QUOTE: … ANSWER: …' (a generator of pieces if stream). split() separates them.
    Asking for the quote first makes the model find its evidence before it answers."""
    msgs = [{"role": "system", "content": ANSWER_PROMPT.format(lang=language(q))},
            {"role": "user", "content": f"Passages:\n\n{context(passages)}\n\nQuestion: {q}"}]
    r = ollama.chat(model=LLM, messages=msgs, options={"temperature": 0, "num_ctx": CTX}, stream=stream)
    if stream:
        return (chunk["message"]["content"] for chunk in r)
    return r["message"]["content"].strip()


def nums(text):
    """Numbers as the code writes them: 1.00 and 1,00 → '1,00'."""
    return {n.replace(".", ",") for n in re.findall(r"\d+(?:[.,]\d+)?", text)}


def split(reply):
    """'QUOTE: … ANSWER: …' → (quote or '', answer)."""
    m = re.search(r"QUOTE:\s*(.*?)\s*ANSWER:\s*(.*)", reply, re.S)
    if not m:
        return "", reply.strip()
    quote = m[1].strip()
    return ("" if quote.lower().startswith("none") else quote), m[2].strip()


def restricted(q, passages, lang="English"):
    """The *uso restringido* value, as a sentence to append, or ''.

    Asked separately, one passage at a time: in the main answer the model kept skipping it, or
    reading the *Residencial Vivienda* row as 'inside a dwelling'. The value is kept only if the
    passage really contains it."""
    for p in passages:
        if "restringido" not in p["section"].lower():
            continue
        r = ollama.chat(model=LLM, options={"temperature": 0, "num_ctx": CTX}, messages=[
            {"role": "system", "content": RESTRICTED_PROMPT},
            {"role": "user", "content": f"Passage (p. {p['page']}, {p['section']}):\n{p['text']}\n\nQuestion: {q}"}])
        v = r["message"]["content"].strip().strip(".")
        if v.lower().startswith("none") or not nums(v) or not nums(v) <= nums(p["text"]) or len(v) > 40:
            continue
        if lang != "Spanish":
            v = re.sub(r"(\d),(\d)", r"\1.\2", v)                     # match the answer's 1.00, not 1,00
        lead = "Dentro de una vivienda" if lang == "Spanish" else "Inside a single dwelling"
        return f" {lead} (*uso restringido*): {v} [p. {p['page']}]."
    return ""


def unverified(answer, passages):
    """Numbers in the answer that no passage on a page it cites contains. Empty = every number checks out."""
    pages = cited_pages(answer)
    pool = set().union(*(nums(p["text"]) for p in passages if p["page"] in pages)) if pages else set()
    said = nums(re.sub(r"\[[^\]]*\]", "", answer))
    return sorted(n for n in said if n not in pool)


def cited_pages(text):
    return sorted({int(n) for n in re.findall(r"p\.\s*(\d+)", text)})


def ask(q):
    es, ps = retrieve(q)
    quote, a = split(answer(q, ps))
    if "doesn't say" not in a and "no dice" not in a:
        a += restricted(q, ps, language(q))
    return {"question": q, "query_es": es, "answer": a, "quote": quote, "pages": cited_pages(a),
            "unverified": unverified(a, ps), "passages": ps}


if __name__ == "__main__":
    r = ask(" ".join(sys.argv[1:]) or "minimum stair width in housing?")
    print("search:", " / ".join(r["query_es"]))
    for p in r["passages"]:
        print(f"  {p['dist']:.3f}  p.{p['page']:<3} {p['kind']:6} {p['section'][:40]}")
    print("\n" + r["answer"])
    if r["unverified"]:
        print("not found in the cited pages:", r["unverified"])
    if r["quote"]:
        print("\n«" + r["quote"] + "»")
