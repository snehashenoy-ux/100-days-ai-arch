"""Chat with the building code: Spain's CTE DB-SUA, or England's Approved Documents K and M. Every
answer cites pages; the cited pages are shown with the passages and numbers highlighted, so you can
check the answer against the PDF.

    .venv/bin/streamlit run app.py
"""
import re

import streamlit as st

import highlight_uk
import rag
import rag_uk
from highlight import page_image

SPAIN, UK = "Spain · CTE DB-SUA", "England · Approved Documents K + M"
EXAMPLES = {SPAIN: ["Minimum stair width in housing?", "How high must a guard rail be?",
                    "Maximum riser height on a public stair?", "Steepest slope allowed for a ramp?"],
            UK: ["Minimum stair width in housing?", "How high should guarding be on the balcony of a house?",
                 "Maximum riser height for a private stair?", "Steepest gradient for a ramp in a public building?"]}

st.set_page_config(page_title="Ask the Building Code", page_icon="📐", layout="wide")
st.markdown("""<style>
.block-container{padding-top:2rem;max-width:1200px}
.cite{display:inline-block;background:#203a2a;color:#7ee2a0;border-radius:6px;padding:1px 7px;
      margin:0 2px;font-size:.85em;font-weight:600}
.src{color:#9a958d;font-size:.82em}
.quote{border-left:3px solid #54d66e;padding:.35rem .8rem;margin:.6rem 0;color:#cfc9bf;font-style:italic;
       background:#161513;border-radius:0 6px 6px 0}
.warn{color:#ffb35c;font-size:.85em}
</style>""", unsafe_allow_html=True)


def render_answer(text):
    text = re.sub(r"\[((?:K|M1|M2),?\s*p\.\s*\d+)\]", r'<span class="cite">\1</span>', text)
    return re.sub(r"\[(p\.\s*\d+(?:\s*[,;–-]\s*\d+)*)\]", r'<span class="cite">\1</span>', text)


def tidy(quote):
    """A table row quoted as 'a | 1,00 | 1,00 | 1,00' → 'a · 1,00'."""
    if " | " not in quote:
        return quote
    cells = [c.strip() for c in quote.split(" | ")]
    return " · ".join(c for i, c in enumerate(cells) if c and (i == 0 or c != cells[i - 1]))


def show_uk(turn):
    st.markdown(render_answer(turn["answer"]), unsafe_allow_html=True)
    if turn["quote"]:
        st.markdown(f'<div class="quote">«{render_answer(tidy(turn["quote"]))}»</div>', unsafe_allow_html=True)
    if turn["unverified"]:
        st.markdown(f'<div class="warn">⚠ not found on the cited pages: {", ".join(turn["unverified"])}. '
                    "Check before relying on it.</div>", unsafe_allow_html=True)
    cites = turn["cites"][:3]
    if cites:
        cols = st.columns(max(2, len(cites)))
        for c, (d, pg) in zip(cols, cites):
            with c:
                st.image(highlight_uk.page_image(d, pg, turn["passages"], turn["answer"], turn["quote"]),
                         caption=f"{rag_uk.NAMES[d]}, page {pg}", use_container_width=True)
    with st.expander(f"{len(turn['passages'])} passages retrieved"):
        for p in turn["passages"]:
            st.markdown(f"**{p['doc']} p. {p['page']}** · para {p['para']} · {p['section']} · `{p['kind']}` · "
                        f"distance {p['dist']:.3f}")
            st.text(p["text"][:900])


def show(turn):
    if turn.get("code") == UK:
        return show_uk(turn)
    st.markdown(render_answer(turn["answer"]), unsafe_allow_html=True)
    if turn["quote"]:
        st.markdown(f'<div class="quote">«{render_answer(tidy(turn["quote"]))}»</div>', unsafe_allow_html=True)
    if turn["unverified"]:
        st.markdown(f'<div class="warn">⚠ not found on the cited pages: {", ".join(turn["unverified"])}. '
                    "Check before relying on it.</div>", unsafe_allow_html=True)
    st.markdown(f'<div class="src">searched for: {" · ".join(turn["query_es"])}</div>', unsafe_allow_html=True)
    pages = turn["pages"] or sorted({p["page"] for p in turn["passages"][:1]})
    if pages:
        cols = st.columns(max(2, min(len(pages), 3)))          # one page: half width, not full
        for c, pno in zip(cols, pages[:3]):
            with c:
                st.image(page_image(pno, turn["passages"], turn["answer"], turn["quote"]),
                         caption=f"CTE DB-SUA, page {pno}", use_container_width=True)
    with st.expander(f"{len(turn['passages'])} passages retrieved"):
        for p in turn["passages"]:
            where = " · ".join(x for x in (p["part"], p["section"]) if x)
            st.markdown(f"**p. {p['page']}** · {where} · `{p['kind']}` · distance {p['dist']:.3f}")
            st.text(p["text"][:900])


st.title("Ask the Building Code")
code = st.segmented_control("Code", [SPAIN, UK], default=SPAIN, label_visibility="collapsed") or SPAIN
if code == SPAIN:
    st.caption("CTE DB-SUA (Spain, *Seguridad de utilización y accesibilidad*) · local: nomic-embed-text + "
               f"Chroma + {rag.LLM} via Ollama · answers only from the document, with page citations")
else:
    st.caption("Approved Document K (stairs, ramps, guarding) and M vols 1–2 (access; dwellings / other buildings), "
               f"England · local: nomic-embed-text + Chroma + {rag_uk.LLM} via Ollama · cites document and page")

key = f"history_{code}"
if key not in st.session_state:
    st.session_state[key] = []
history = st.session_state[key]

for turn in history:
    with st.chat_message("user"):
        st.write(turn["question"])
    with st.chat_message("assistant"):
        show(turn)

q = st.chat_input("Ask about stairs, ramps, guarding, handrails, accessibility…")
if not history and not q:
    cols = st.columns(len(EXAMPLES[code]))
    for c, ex in zip(cols, EXAMPLES[code]):
        if c.button(ex, use_container_width=True, key=f"{code}{ex}"):
            q = ex

if q and code == UK:
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        with st.status("Searching Approved Documents K and M…") as s:
            ps = rag_uk.retrieve(q)
            s.update(label=f"Found {len(ps)} passages · reading them", state="running")
            quote, a = rag_uk.split("".join(rag_uk.answer(q, ps, stream=True)))
            if quote and not rag_uk.quote_found(quote, ps):
                quote = ""
            a += rag_uk.categories(a, ps)
            turn = {"code": UK, "question": q, "answer": a, "quote": quote, "cites": rag_uk.cites(a),
                    "unverified": rag_uk.unverified(a, ps), "passages": ps}
            s.update(label=f"{len(ps)} passages · cited " + (", ".join(f"{d} p. {p}" for d, p in turn["cites"]) or "–"),
                     state="complete")
    history.append(turn)
    st.rerun()
elif q:
    with st.chat_message("user"):
        st.write(q)
    with st.chat_message("assistant"):
        with st.status("Searching the code…") as s:
            es, ps = rag.retrieve(q)
            s.update(label=f"Found {len(ps)} passages on pages "
                           f"{', '.join(str(p) for p in sorted({p['page'] for p in ps}))} · reading them", state="running")
            reply = "".join(rag.answer(q, ps, stream=True))
            quote, a = rag.split(reply)
            if "doesn't say" not in a and "no dice" not in a:
                s.update(label="Checking for a separate *uso restringido* rule", state="running")
                a += rag.restricted(q, ps, rag.language(q))
            turn = {"question": q, "query_es": es, "answer": a, "quote": quote, "pages": rag.cited_pages(a),
                    "unverified": rag.unverified(a, ps), "passages": ps}
            s.update(label=f"{len(ps)} passages · cited pages {', '.join(map(str, turn['pages'])) or '–'}",
                     state="complete")
    history.append(turn)
    st.rerun()
