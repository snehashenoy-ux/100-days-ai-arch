"""The UK version: Approved Documents K and M (volumes 1 and 2) → chunks → embeddings → Chroma.

    .venv/bin/python ingest_uk.py                      # source/uk/*.pdf → db/ (collection 'uk_code')

The Approved Documents are written as numbered paragraphs ("1.15 For flights of stairs, provide all
of the following."), so a chunk is one paragraph, with its heading ("Width of flights of stairs ·
For dwellings"), its document, and two page numbers: the printed one (for the citation) and the
PDF one (for rendering the page). Tables go in as their own chunks; diagram labels, the "ONLINE
VERSION" watermark and running heads are dropped.
"""
import re

import chromadb
import ollama
import pymupdf


EMBED = "nomic-embed-text"
MAX = 1400                                          # split longer paragraphs
DOCS = [  # code, file, title
    ("K", "source/uk/Approved_Document_K.pdf", "Approved Document K (2013): Protection from falling, collision and impact"),
    ("M1", "source/uk/BR_PDF_AD_M1_2015_with_2016_amendments_V3.pdf", "Approved Document M Vol 1 (2015/2016): Dwellings"),
    ("M2", "source/uk/ADM__V2_with_2024_amendments.pdf", "Approved Document M Vol 2 (2024): Buildings other than dwellings"),
]
PARA = re.compile(r"^(\d{1,2}\.\d{1,2})[\s\t]+(?=\S)")
LABEL = re.compile(r"^(\d{1,3}|[ivxl]+)$")
SKIP = re.compile(r"O N L I N E|^pp$|^Building Regulations 2010$|^Approved Document [KM]|^Access to and use of buildings")


def bold(font):
    return any(k in font for k in ("Bold", "-Bd", "Bd")) and "Semibold" not in font


def printed_label(page):
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = " ".join(s["text"] for s in ln["spans"]).strip()
            if ln["bbox"][1] > 780 and LABEL.match(t):
                return t
    return ""


def lines(page, boxes):
    """Body lines in reading order: left column then right (M vol 2 is two columns)."""
    mid = page.rect.width / 2
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = " ".join(" ".join(s["text"] for s in ln["spans"]).split())
            x0, y0 = ln["bbox"][:2]
            f = ln["spans"][0]
            if (not t or y0 < 45 or y0 > 780 or SKIP.search(t) or f["size"] < 11
                    or any(bx.intersects(pymupdf.Rect(ln["bbox"])) for bx in boxes)):
                continue                             # heads, footers, watermark, diagram labels, table cells
            out.append((x0 > mid + 10, y0, x0, t, bold(f["font"]), f["size"]))
    out.sort(key=lambda r: (r[0], r[1], r[2]))
    return out


def table_rows(page, rect):
    """A table rebuilt from line positions. find_tables merges rows on these pages (K's guarding chart
    came out as '900mm for all elements h 1100mm'), so: a new row where the vertical gap is bigger
    than a wrapped line; columns from the line x positions; an empty first cell repeats the one above;
    a cell of stacked numbers ('10m 5m 2m' next to '1:20 1:15 1:12') is split into one row each."""
    ls = []
    for b in page.get_text("dict", clip=rect)["blocks"]:
        for ln in b.get("lines", []):
            t = " ".join(" ".join(s["text"] for s in ln["spans"]).split())
            if t and not (len(t) <= 2 and t.isalpha()) and not SKIP.search(t):   # drop diagram letters (h, h1)
                ls.append((round(ln["bbox"][1]), round(ln["bbox"][0]), t, ln["spans"][0]["size"]))
    if not ls:
        return []
    starts = []
    for x in sorted({x for _, x, _, _ in ls}):
        if not starts or x - starts[-1] > 25:
            starts.append(x)
    col = lambda x: max(i for i, s in enumerate(starts) if x >= s - 2)
    bands, last = [], -99
    for y, x, t, size in sorted(ls):
        if y - last > 12 * size / 9:
            bands.append([[] for _ in starts])
            last = y
        else:
            last = max(last, y)
        bands[-1][col(x)].append(t)
    rows = []
    for b in bands:
        filled = [c for c in b if c]
        n = len(filled[0])
        if n > 1 and all(len(c) == n and all(t[0].isdigit() for t in c) for c in filled):
            rows += [[c[k] if c else "" for c in b] for k in range(n)]
        else:
            rows.append([" ".join(c) for c in b])
    for i in range(1, len(rows)):
        if not rows[i][0] and rows[i - 1][0]:
            rows[i][0] = rows[i - 1][0]
    return [[c for c in r if c] for r in rows]


CATEGORY = {"M4(1)": "Category 1 visitable dwellings (M4(1))",
            "M4(2)": "Category 2 accessible and adaptable dwellings (M4(2), optional requirement)",
            "M4(3)": "Category 3 wheelchair user dwellings (M4(3), optional requirement)"}


def tab(page):
    """The big tab at the top of the page ('K1', 'M4 ( 2 )'): which requirement or category it is."""
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(" ".join(s["text"] for s in ln["spans"]).split())
            if ln["spans"][0]["size"] >= 40 and ln["bbox"][1] < 60:
                return CATEGORY.get(t, t)
    return ""


def contents(page):
    """A contents or index page: a big 'Contents'/'Index' heading, or lines that are mostly page numbers."""
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = " ".join(s["text"] for s in ln["spans"]).strip()
            if t in ("Contents", "Index") and ln["spans"][0]["size"] >= 14:
                return True
    ls = [ln for ln in page.get_text().splitlines() if ln.strip()]
    return sum(bool(re.search(r"\s\d{1,2}\s*$|^\d{1,2}$", ln)) for ln in ls) > 0.5 * len(ls)


def keyed(rows):
    """Rows as 'header: value; header: value', which the model reads far more reliably than a grid of
    pipes (it read 'Maximum gradient' off the wrong row). Two header rows ('Rise | Going' over
    'Minimum | Maximum | Minimum | Maximum') are combined. Ragged tables stay as pipes."""
    head, body = rows[0], rows[1:]
    if body and not any(re.search(r"\d", c) for c in body[0]) and len(body[0]) % len(head) == 0:
        n = len(body[0]) // len(head)
        head, body = [f"{head[i // n]} {c}" for i, c in enumerate(body[0])], body[1:]
    if any(re.search(r"\d", c) for c in head) or not body:
        return [" | ".join(r) for r in rows]
    out = []
    for r in body:
        if len(r) == len(head):
            out.append("; ".join(f"{h}: {v}" for h, v in zip(head, r)))
        elif len(r) == len(head) + 1:                 # a row label before the columns
            out.append(r[0] + " — " + "; ".join(f"{h}: {v}" for h, v in zip(head, r[1:])))
        else:
            out.append(" | ".join(r))
    return out


def heading(heads, page, box):
    """The heading a table sits under: the last one above it in reading order (not the page's last)."""
    pos = (box.x0 > page.rect.width / 2 + 10, box.y0)
    _, topic, sub = [h for h in heads if h[0] <= pos][-1]
    return topic, sub


def items(para, text):
    """'2.23 … should comply with all of the following. a. … b. … c. …' → one chunk per item, each with
    the lead-in. In one chunk the model kept quoting item d ('meet the provisions of Part K') and
    missing the 850mm in item c."""
    parts = re.split(r"\s(?=[a-h]\.\s)", text)
    lead, rest = parts[0], parts[1:]
    if len(rest) < 2 or not re.search(r"(following|:)\W*$", lead):
        return [(para, text)]
    return [(f"{para}{r[0]}", f"{lead} {r}") for r in rest]


def parse(code, path):
    doc = pymupdf.open(path)
    chunks, topic, sub, para, buf, start, cat = [], "", "", "", [], None, ""

    def flush():
        nonlocal buf
        text = " ".join(buf).strip()
        if para and len(text) > 30:
            for ref, piece in items(para, text):
                for k in range(0, len(piece), MAX):
                    chunks.append({"text": piece[k:k + MAX], "para": ref, "section": " · ".join(x for x in (cat, topic, sub) if x),
                                   "page": start[0], "pdf_page": start[1], "kind": "text"})
        buf = []

    for i, page in enumerate(doc):
        label = printed_label(page)
        if not label or not label.isdigit() or contents(page):
            continue                                 # covers, contents, index, front matter (roman numerals)
        tables = [t for t in page.find_tables().tables if len(t.extract()) >= 2 and len(t.extract()[0]) >= 2]
        boxes = [pymupdf.Rect(t.bbox) for t in tables]
        if buf:                                      # a paragraph running on from the previous page
            flush()
            start = (label, i + 1)
        heads = [((False, 0), topic, sub)]          # (position, topic, sub) of each heading on the page
        for right, y, x, t, is_bold, size in lines(page, boxes):
            if is_bold and not PARA.match(t) and len(t) < 90:
                flush()
                para = ""
                if size >= 13.5:
                    topic, sub = t, ""
                else:
                    sub = t
                heads.append(((right, y), topic, sub))
                continue
            if m := PARA.match(t):
                flush()
                para, start, cat = m[1], (label, i + 1), tab(page)
                buf = [t]
                continue
            if para:
                buf.append(t)
        for bx in boxes:
            rows = table_rows(page, bx)
            above = page.get_text("text", clip=pymupdf.Rect(0, bx.y0 - 40, page.rect.width, bx.y0)).splitlines()
            caps = [" ".join(ln.split()) for ln in above if re.match(r"\s*Table \d", ln)]
            caps += [" ".join(r) for r in rows if re.match(r"(Table|Diagram) \d", r[0])]
            rows = [r for r in rows if not re.match(r"(Table|Diagram) \d", r[0])]
            if len(rows) < 2:
                continue
            cap = caps[0] if caps else ""
            text = "\n".join([cap] * bool(cap) + keyed(rows))
            chunks.append({"text": text, "para": " ".join(cap.split()[:2]) if cap else "table",
                           "section": " · ".join(x for x in (tab(page), *heading(heads, page, bx)) if x), "page": label,
                           "pdf_page": i + 1, "kind": "table"})
    flush()
    for c in chunks:
        c["doc"] = code
    return chunks


def main():
    chunks = []
    for code, path, title in DOCS:
        cs = parse(code, path)
        print(f"{code:3} {len(cs):4} chunks ({sum(c['kind'] == 'table' for c in cs)} tables)  {title}")
        chunks += cs
    db = chromadb.PersistentClient("db")
    try:
        db.delete_collection("uk_code")
    except Exception:
        pass
    col = db.create_collection("uk_code", metadata={"hnsw:space": "cosine"})
    titles = {c: t for c, _, t in DOCS}
    for i in range(0, len(chunks), 32):
        batch = chunks[i:i + 32]
        docs = [f"search_document: {titles[c['doc']]} · {c['section']} · {c['para']}\n{c['text']}" for c in batch]
        emb = ollama.embed(model=EMBED, input=docs)["embeddings"]
        col.add(ids=[f"u{i + k}" for k in range(len(batch))], embeddings=emb, documents=[c["text"] for c in batch],
                metadatas=[{k: c[k] for k in ("doc", "para", "section", "page", "pdf_page", "kind")} for c in batch])
    print(f"stored {len(chunks)} chunks in db/ (collection 'uk_code')")


if __name__ == "__main__":
    main()
