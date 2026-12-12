# Day 19 · Ask the Building Code (RAG)

Ask Spain's building code, or England's Approved Documents K and M ([below](#the-uk-version-approved-documents-k-and-m)), a question in plain English and get the answer with its page, the sentence it came from, and the page itself with the evidence highlighted. Everything runs locally: the PDF never leaves the laptop.

![Minimum stair width in housing: 1.00 m (p. 13), and 0.80 m inside a single dwelling (p. 11)](media/answer.jpg)

The document is the **CTE DB-SUA** (*Documento Básico de Seguridad de utilización y accesibilidad*), the part of Spain's Código Técnico that sets stairs, ramps, guard rails, slip resistance, lighting and accessibility. 47 pages, in Spanish, with the key numbers in tables.

| question | answer | page |
|---|---|---|
| Minimum stair width in housing? | 1.00 m; inside a single dwelling (*uso restringido*) 0.80 m | 13, 11 |
| How high must a guard rail be? | 0.90 m up to a 6 m drop, 1.10 m above that | 9 |
| Maximum riser height on a public stair? | 17.5 cm | 11 |
| Steepest slope allowed for a ramp? | 12 %; 16 % for car-park ramps also used on foot | 14 |
| At what height do handrails go on a stair? | 90 to 110 cm | 14 |
| What U-value do external walls need? | "The document doesn't say." (energy is DB-HE, not this one) | – |
| ¿Huella mínima en escaleras de uso general? | 28 cm (answered in Spanish) | 11 |

7 / 7, checked by hand against the PDF ([out/tests.md](out/tests.md) after a run). About 40 s per question on an M-series Mac.

## How it works

```
DBSUA.pdf ──► ingest.py ──► 184 chunks (161 text + 23 tables), each with page + section
                                 │  nomic-embed-text (Ollama)
                                 ▼
                              Chroma (db/)
question ──► rewrite into the code's Spanish ──► embed ──► top 8 ──► qwen2.5:14b ──► QUOTE + ANSWER [p. N]
                                                                          │
                                   uso restringido check ◄────────────────┤
                                   every number in the answer found on its cited page? ◄──┘
                                                                          ▼
                                       app.py (Streamlit): answer, quote, highlighted pages
```

1. **Chunk** (`ingest.py`). PyMuPDF reads the PDF page by page. Headings are found by their font (bold, ≥ 10 pt, number on one line and title on the next), so every chunk knows its section: *SUA 1 · 4.2.2 Tramos*. The running head names the part; the table of contents is skipped. Text is cut into ~1000-character chunks with 200 of overlap, never across a page.
2. **Tables separately.** `find_tables()` pulls each table out as one chunk, rows written `Residencial Vivienda | 1,00`, with merged cells filled in. Plain text extraction reads a table cell by cell down the page and separates *Residencial Vivienda* from its 1,00. Tables without a caption get the sentence above them as a label.
3. **Embed.** `nomic-embed-text` via Ollama, with its `search_document:` / `search_query:` prefixes, into a local Chroma collection (cosine).
4. **Rewrite the question** (`rag.py`). The code is Spanish; the embedding model matches Spanish to Spanish far better than English to Spanish (the right table came back at distance 0.24 for the Spanish query, behind two irrelevant tables for the English one). So the LLM first rewrites the question as one or two Spanish searches with a glossary (riser → *contrahuella*, guard rail → *barrera de protección*). Two when it could fall under either *uso general* or *uso restringido*.
5. **Retrieve.** The original and rewritten queries are all searched; the best 8 chunks are kept, minus any much weaker than the best match.
6. **Answer.** `qwen2.5:14b` gets only those passages and replies `QUOTE:` (the sentence it is answering from, in Spanish) then `ANSWER:` with `[p. N]` after each claim, or *"The document doesn't say."* Quoting first makes it find its evidence before it answers.
7. **Check.**
   - *uso restringido*: if a passage from a *uso restringido* section was retrieved, a second short call asks only "what value does this passage give?", and the number is kept only if the passage really contains it.
   - Every number in the answer must appear in a retrieved passage on the page it cites; otherwise the app shows a warning instead of passing it off as fact.
8. **Show the evidence** (`highlight.py`). Each cited page is rendered with the quoted sentence or table row marked and the cited number highlighted. If the quote doesn't contain the number, it falls back to the passage that does.

## What broke (and the fix)

- **Ollama silently cut the prompt.** Its default context is 2048 tokens. Eight passages plus the rules didn't fit, so it dropped the start, the rules and the best passages, and the model answered from memory ("handrails 86–96 cm", not in the document). `num_ctx: 8192` fixed answers that no prompt change could.
- **Prompt whack-a-mole.** Each extra rule fixed one question and broke another. What worked was fewer rules and more structure: quote-then-answer, and one question per call (the *uso restringido* check is its own call).
- **"Housing" is two rules.** Common stairs in a residential building are 1.00 m (Tabla 4.1); stairs inside one dwelling are *uso restringido*, 0.80 m (4.1). The first versions answered only 1.00 m, which is wrong for a house. The model also kept reading *Residencial Vivienda* as "inside a dwelling".
- **Highlights in the wrong place.** `page.search_for()` returns shifted boxes on this PDF (searching "1,00" marked "Do" in *Docente*). Positions now come from the word list, `get_text("words")`.
- **Section labels.** A regex for headings labelled the stair table "2.2 Características"; reading the font fixed it.

## The UK version: Approved Documents K and M

The same app answers from England's building regulations guidance too: **Approved Document K**
(protection from falling: stairs, ramps, guarding) and **Approved Document M** volume 1 (dwellings)
and volume 2 (buildings other than dwellings), from gov.uk under the Open Government Licence.
Switch codes at the top of the app. Citations name the document and the printed page: `[K p. 8]`, `[M1 p. 18]`.

| Question | Answer | Cited |
|---|---|---|
| Minimum stair width in housing? | 900mm, only for flights in the entrance storey on severely sloping plots (K sets no general minimum for dwellings) | K p. 8 |
| Minimum stair width in an office building? | 1200mm between walls, strings or upstands | K p. 8 |
| Maximum riser for a private stair? | 220mm | K p. 5 |
| Guarding on a house balcony? | 1100mm | K p. 24 |
| Stair handrail height? | 900–1000mm above the pitch line | K p. 14 |
| Steepest ramp in a public building? | 1:12, for a flight with a going up to 2m | M2 p. 19 |
| Stair width in a Category 2 (M4(2)) dwelling? | 850mm, measured 450mm above the pitch line | M1 p. 18 |
| U-value of external walls? | refused: not in K or M | – |

**8 / 8** on two consecutive runs (`out/tests_uk.md`); every expected value checked against the PDF text.

What was different from the CTE:

- **No translation step.** English question, English documents: the question is embedded as is.
- **Numbered paragraphs, not sections.** A chunk is one paragraph (`1.15`), and a lettered list is split into one chunk per item with its lead-in. As one chunk, the model kept quoting item d ("meet the provisions of Part K") and missing the 850mm in item c.
- **Who a rule is for lives in the headings.** K's "For dwellings" / "For buildings other than dwellings", and the big M4(1)/M4(2)/M4(3) tab on each M1 page, are stored with every passage. If an M1 citation doesn't name its category, a sentence that does is added from the passage heading.
- **Tables rebuilt from positions.** `find_tables` merged two rows of K's guarding chart, so a house balcony came out as "900mm … 1100mm" and the model said 900. Rows are now split where the vertical gap is larger than a wrapped line, and written as `Going of a flight: 2m; Maximum gradient: 1:12; Maximum rise: 166mm`; with plain pipes the model read the gradient off the wrong row.
- **Ratios need explaining.** Asked for the steepest ramp, the model answered 1:15, then 1:20. The prompt now says 1:12 is steeper than 1:15, and to give every row when a table varies by case.
- **Quotes are checked.** A quote whose words aren't in a passage on the page it cites is dropped instead of shown.

```bash
mkdir -p source/uk && cd source/uk
curl -LO https://assets.publishing.service.gov.uk/media/60d5bdcde90e07716f516cfd/Approved_Document_K.pdf
curl -LO https://assets.publishing.service.gov.uk/media/5a7f8a82ed915d74e622b17b/BR_PDF_AD_M1_2015_with_2016_amendments_V3.pdf
curl -LO https://assets.publishing.service.gov.uk/media/66f6c5eec71e42688b65ee11/ADM__V2_with_2024_amendments.pdf
cd ../..
.venv/bin/python ingest_uk.py           # → db/ collection uk_code (714 chunks)
.venv/bin/python rag_uk.py "minimum stair width in housing?"
.venv/bin/python test_questions_uk.py   # → out/tests_uk.md
```

Limits: England only (Wales and Scotland have their own); the M vol 1 corrigenda are a separate PDF and not included; diagrams that carry values only as drawings (K Diagram 2.1) are not read.

## What it gets wrong

- **One document per code.** DB-SUA for Spain. Stair width also depends on evacuation (DB-SI), which the code itself points to and this doesn't follow.
- **Slow.** ~40 s per answer: three LLM calls on a 14B model. A smaller model was faster and worse at the Spanish.
- **Small test set.** Seven questions, written by me, checked by hand. Enough to catch the failures above, not to claim it's reliable. Don't use it instead of reading the code.
- **Figures are invisible.** Dimensions shown only in drawings (Figura 4.1: H ≥ 22 cm, C ≤ 20 cm) are text in the PDF but carry no context.

## Run it

```bash
ollama pull nomic-embed-text            # plus qwen2.5:14b
python3.12 -m venv .venv && .venv/bin/pip install pymupdf chromadb streamlit ollama
curl -L -o source/DBSUA.pdf https://www.codigotecnico.org/pdf/Documentos/SUA/DBSUA.pdf

.venv/bin/python ingest.py              # PDF → db/ (a few seconds)
.venv/bin/python rag.py "minimum stair width in housing?"
.venv/bin/python test_questions.py      # → out/tests.md
.venv/bin/streamlit run app.py          # the chat (Spain / England switch at the top)
.venv/bin/python make_media.py          # → media/answer.jpg
```

## Learnings

- **Chunking is most of the work.** Pages, sections and tables decide whether the right passage can be found at all; the embedding model only ranks what you give it.
- **Embeddings are language-shaped.** Rewriting the question into the document's own language and vocabulary did more for retrieval than any other change.
- **Check the plumbing before the prompt.** The worst answers came from a truncated context, not a bad prompt.
- **Make the model show its evidence, then check it in code.** A quote, a page and a number that must appear on that page turn "trust me" into something you can verify in one glance.
