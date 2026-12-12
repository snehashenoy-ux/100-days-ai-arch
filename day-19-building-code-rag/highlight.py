"""Render a cited PDF page with the evidence marked: the passage outlined, the cited number highlighted.

Each sentence of the answer is tied to the pages it cites, so a page only gets the numbers that were
cited *to it*. In a table, only the rows that share a word with that sentence are marked
("residential" → the *Residencial Vivienda* row), not every cell that happens to read 1,00.
Positions come from the word list (get_text("words")): page.search_for returns shifted boxes on
this PDF, so it is only used for whole phrases, never for the numbers.
"""
import re
import unicodedata

import pymupdf

from rag import HERE

PDF = str(HERE / "source" / "DBSUA.pdf")
GREEN = (0.33, 0.84, 0.43)


def fold(s):
    return unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()


def stems(s):
    """Word stems (first 6 letters, no accents) for loose English/Spanish matching:
    residential ~ residencial, accessible ~ accesible."""
    return {fold(w)[:6] for w in re.findall(r"[A-Za-zÀ-ÿ]{5,}", s)}


def claims(answer, pno):
    """The sentences of the answer that cite page pno."""
    out = []
    for sent in re.split(r"(?<=[.\]])\s+(?=[A-Z*])", answer):
        if pno in {int(n) for n in re.findall(r"p\.\s*(\d+)", sent)}:
            out.append(re.sub(r"\[[^\]]*\]", "", sent))
    return out


def numbers(text):
    """'1.00 m' or '1,00 m' → the code's spelling '1,00'; also whole numbers like 28 or 110."""
    return {n.replace(".", ",") for n in re.findall(r"\d+[.,]\d+|\b\d{2,3}\b", text)}


def regions(page, passages, pno):
    """(rect, table or None) for each retrieved passage on this page."""
    out, tables = [], page.find_tables().tables
    for p in passages:
        if p["page"] != pno:
            continue
        if p["kind"] == "table":
            cap = page.search_for(p["text"].split("\n")[0][:50])
            for t in tables:
                if not cap or 0 <= t.bbox[1] - cap[0].y1 < 40:
                    out.append((pymupdf.Rect(t.bbox), t))
                    break
            continue
        body = " ".join(p["text"].split())
        if p["section"] and body.startswith(p["section"] + "."):
            body = body[len(p["section"]) + 1:].strip()          # heading added at ingest, not on the page
        body = re.sub(r"^\d+\s+", "", body)                      # paragraph number
        words = body.split()
        head = page.search_for(" ".join(words[:6]))
        tail = page.search_for(" ".join(words[-5:]))
        if head:
            y1 = max([r.y1 for r in tail if r.y1 > head[0].y0] or [head[0].y0 + 60])
            out.append((pymupdf.Rect(48, head[0].y0, page.rect.width - 48, y1), None))
    return out


def find_number(page, n):
    """Word boxes whose text is the number (allowing a trailing unit or punctuation)."""
    return [pymupdf.Rect(w[:4]) for w in page.get_text("words") if re.fullmatch(re.escape(n) + r"[a-z%.,;)]*", w[4])]


def norm_word(w):
    """Lower case, no accents or punctuation; a decimal comma (1,00) stays, a trailing one goes."""
    return re.sub(r"[^\w,]", "", fold(w)).strip(",")


def find_quote(page, quote):
    """Word boxes of the quoted sentence on the page, matched word by word (needs 4 words in a row)."""
    q = [norm_word(w) for w in re.sub(r"\[[^\]]*\]", "", quote).split()]
    q = [w for w in q if w]
    words = [w for w in page.get_text("words") if norm_word(w[4])]
    flat = [norm_word(w[4]) for w in words]
    best = []
    for start in range(len(q) - 3):                # the quote may begin mid-sentence or after a table cell
        key = q[start:start + 4]
        for i in range(len(flat) - 3):
            if flat[i:i + 4] != key:
                continue
            j, k = i, start
            while j < len(flat) and k < len(q):
                if flat[j] == q[k]:
                    j, k = j + 1, k + 1
                elif flat[j].rstrip("-") and q[k].startswith(flat[j].rstrip("-")):   # 'es-' + 'ta' = 'esta'
                    j, k = j + 2, k + 1
                else:
                    break
            if j - i > len(best):
                best = words[i:j]
        if best:
            break
    return [pymupdf.Rect(w[:4]) for w in best]


def quote_row(page, quote):
    """For a quoted table row ('Residencial Vivienda, … | 1,00 (1) | …'): (table rect, row rect)."""
    first = norm_word(quote.split("|")[0])[:25]
    for t in page.find_tables().tables:
        for i, row in enumerate(t.extract()):
            if row[0] and norm_word(row[0])[:25] == first:
                return pymupdf.Rect(t.bbox), pymupdf.Rect(t.rows[i].bbox)
    return None, None


def page_image(pno, passages, answer, quote="", zoom=1.6):
    doc = pymupdf.open(PDF)
    page = doc[pno - 1]
    said = claims(answer, pno)
    nums = set().union(*map(numbers, said)) if said else set()

    # 1. The model's own quote, if it is on this page: mark exactly that sentence or table row.
    if quote and pno in {int(n) for n in re.findall(r"p\.\s*(\d+)", quote)}:
        if "|" in quote:
            table, row = quote_row(page, quote)
            hits = [r for n in nums for r in find_number(page, n) if row and row.intersects(r)]
            if hits:                                               # trust the quote only if it holds the number
                page.draw_rect(table + (-6, -4, 6, 4), color=GREEN, width=1.4, overlay=True)
                page.draw_rect(row, color=None, fill=GREEN, fill_opacity=0.14, overlay=True)
                for r in hits:
                    page.draw_rect(r + (-2, -1, 2, 1), color=None, fill=GREEN, fill_opacity=0.45, overlay=True)
                return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
        else:
            boxes = find_quote(page, quote)
            hits = [r for n in nums for r in find_number(page, n) if any(b.intersects(r) for b in boxes)]
            if len(boxes) >= 4 and hits:                           # trust the quote only if it holds the number
                for r in boxes:
                    page.draw_rect(r + (-1, -1, 1, 1), color=None, fill=GREEN, fill_opacity=0.16, overlay=True)
                for r in hits:
                    page.draw_rect(r + (-2, -1, 2, 1), color=None, fill=GREEN, fill_opacity=0.45, overlay=True)
                return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")

    # 2. Otherwise: the retrieved passage on this page that holds the cited number.
    words = set().union(*map(stems, said)) if said else set()
    regs = regions(page, passages, pno)
    # 1. A table row that names what the claim is about, and holds its number, is the evidence.
    marked = []
    for rect, table in regs:
        if table is None:
            continue
        rows = [pymupdf.Rect(table.rows[i].bbox) for i, row in enumerate(table.extract())
                if stems(" ".join(c or "" for c in row)) & words and any(n in " ".join(c or "" for c in row) for n in nums)]
        if rows:
            marked.append((rect, rows))
    # 2. Otherwise, the text passages that contain the cited number.
    if not marked:
        marked = [(rect, [rect]) for rect, table in regs if table is None]
    for rect, area in marked:
        found = [r for n in nums for r in find_number(page, n) if any(a.intersects(r) for a in area)]
        if not found:
            continue                                               # not the passage this page was cited for
        page.draw_rect(rect + (-6, -4, 6, 4), color=GREEN, width=1.4, overlay=True)
        for r in area:
            if r != rect:                                          # the matching table row, faintly
                page.draw_rect(r, color=None, fill=GREEN, fill_opacity=0.12, overlay=True)
        for r in found:
            page.draw_rect(r + (-2, -1, 2, 1), color=None, fill=GREEN, fill_opacity=0.45, overlay=True)
        if area != [rect]:
            break                                                  # one table row is enough
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
