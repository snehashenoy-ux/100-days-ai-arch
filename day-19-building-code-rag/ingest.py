"""Read the building code PDF, cut it into chunks, embed them, store them in Chroma.

    .venv/bin/python ingest.py                         # source/DBSUA.pdf → db/

Every chunk keeps the page it came from and the section it sits in, so answers can cite them.
Tables are pulled out separately (PyMuPDF find_tables) and stored as one chunk each: plain text
extraction reads a table cell by cell down the page, which separates a use from its number.
"""
import re
import sys

import chromadb
import ollama
import pymupdf

PDF = sys.argv[1] if len(sys.argv) > 1 else "source/DBSUA.pdf"
DOC = "CTE DB-SUA"
EMBED = "nomic-embed-text"
SIZE, OVERLAP = 1000, 200                       # characters

HEADER = re.compile(r"^Documento Básico SUA.*$|^Seguridad de utilización y accesibilidad\s*$")
PART = re.compile(r"^(SUA \d+)\.? (.+)$")      # running head, e.g. "SUA 1. Seguridad frente al riesgo de caídas"


def table_text(tb, caption):
    """A table as rows of 'a | b | c', merged cells filled in from the left."""
    rows = []
    for row in tb.extract():
        cells, last = [], ""
        for i, c in enumerate(row):
            c = " ".join((c or "").split())
            if not c and i > 0:
                c = last                         # a value spanning several columns
            cells.append(c)
            last = c
        if any(cells):
            rows.append(" | ".join(cells))
    return (caption + "\n" if caption else "") + "\n".join(rows)


NUM = re.compile(r"^\d+(?:\.\d+){0,3}$")


def pages(path):
    """Yield (page number, part, [(section, text)], [(section, table text)]).

    Headings are found by their font: bold, 10 pt or more, the number on one line and the
    title on the next ("4.2.2" / "Tramos"). Tables are slotted in at their height on the page,
    so each gets the section it physically sits in.
    """
    doc = pymupdf.open(path)
    part, section = "Portada", ""
    for pno, page in enumerate(doc, 1):
        tables = page.find_tables().tables
        boxes = [pymupdf.Rect(t.bbox) for t in tables]
        items = []                               # (y, kind, payload)
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                s = " ".join(" ".join(sp["text"] for sp in ln["spans"]).split())
                r = pymupdf.Rect(ln["bbox"])
                if not s or any(bx.intersects(r) for bx in boxes):
                    continue                     # table text goes in its own chunk
                f = ln["spans"][0]
                big_bold = "Bold" in f["font"] and f["size"] >= 9.9
                head = "Bold" in f["font"] and f["size"] < 8.5 and r.y0 < 80     # the running head
                items.append((r.y0, "line", (s, big_bold, head)))
        for t, bx in zip(tables, boxes):
            items.append((bx.y0, "table", t))
        items.sort(key=lambda x: x[0])

        blocks, tabs, buf, pending_num = [], [], [], None
        for y, kind, p in items:
            if kind == "table":
                cap = ""
                above = [" ".join(ln.split()) for ln in
                         page.get_text("text", clip=pymupdf.Rect(0, y - 60, page.rect.width, y)).splitlines()]
                above = [ln for ln in above if ln and not ln.replace(" ", "").startswith("DocumentoBásicoSUA")
                         and ln != part and not ln.startswith("Anejo ")]
                for ln in above:
                    if ln.startswith("Tabla"):
                        cap = ln
                if not cap and above:            # no caption: label it with the sentence that introduces it
                    cap = "(Tabla sin título) " + " ".join(above[-2:])
                tabs.append((section, table_text(p, cap)))
                continue
            s, big_bold, head = p
            if HEADER.match(s) or s.replace(" ", "").startswith("DocumentoBásicoSUA") or s == str(pno):
                continue
            if head and pno > 1:                 # page 1 is the cover                             # "SUA 1. Seguridad…", "Anejo A. Terminología", "ÍNDICE"
                m = PART.match(s)
                name = f"{m[1]} {m[2]}" if m else s.capitalize() if s.isupper() else s
                if name != part:
                    section = ""                 # a new part starts its numbering again
                part = name
                continue
            if big_bold and NUM.match(s):
                pending_num = s
                continue
            if pending_num and big_bold:
                if buf:
                    blocks.append((section, " ".join(buf)))
                    buf = []
                section = f"{pending_num} {s}"
                pending_num = None
                buf.append(f"{section}.")
                continue
            if pending_num:                      # a bold number with no title: keep it as text
                buf.append(pending_num)
                pending_num = None
            buf.append(s)
        if buf:
            blocks.append((section, " ".join(buf)))
        if part == "Índice":                     # the table of contents only repeats headings
            continue
        yield pno, part, blocks, tabs


def split(text):
    out, i = [], 0
    while i < len(text):
        j = min(len(text), i + SIZE)
        if j < len(text):                        # end on a sentence if there is one nearby
            k = text.rfind(". ", i + SIZE // 2, j)
            j = k + 1 if k > 0 else j
        out.append(text[i:j].strip())
        if j >= len(text):
            break
        i = max(j - OVERLAP, i + 1)
    return out


def main():
    chunks = []
    for pno, part, blocks, tabs in pages(PDF):
        for section, text in blocks:
            for piece in split(text):
                if len(piece) > 40:
                    chunks.append({"text": piece, "page": pno, "part": part, "section": section, "kind": "text"})
        for section, text in tabs:
            chunks.append({"text": text, "page": pno, "part": part, "section": section, "kind": "table"})
    print(f"{len(chunks)} chunks ({sum(c['kind'] == 'table' for c in chunks)} tables) from {PDF}")

    db = chromadb.PersistentClient("db")
    try:
        db.delete_collection("code")
    except Exception:
        pass
    col = db.create_collection("code", metadata={"hnsw:space": "cosine"})
    for i in range(0, len(chunks), 32):
        batch = chunks[i:i + 32]
        # nomic-embed wants a task prefix; the section heading goes in too so it's searchable
        docs = [f"search_document: {c['part']} · {c['section']}\n{c['text']}" for c in batch]
        emb = ollama.embed(model=EMBED, input=docs)["embeddings"]
        col.add(ids=[f"c{i + k}" for k in range(len(batch))], embeddings=emb,
                documents=[c["text"] for c in batch],
                metadatas=[{k: c[k] for k in ("page", "part", "section", "kind")} | {"doc": DOC} for c in batch])
        print(f"  embedded {min(i + 32, len(chunks))}/{len(chunks)}", end="\r")
    print(f"\nstored in db/ (collection 'code')")


if __name__ == "__main__":
    main()
