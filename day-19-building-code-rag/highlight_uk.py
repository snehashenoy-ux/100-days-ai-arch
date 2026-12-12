"""Render a cited page of an Approved Document with the evidence marked, as highlight.py does for the CTE.

A citation is (document, printed page); the passages carry the PDF page for it. On the page:
1. the quoted sentence, if it is there and holds a number the answer cites to this page;
2. a quoted table row (keyed 'Going of a flight: 2m; Maximum gradient: 1:12'): the cited numbers on
   that row's line of the table;
3. otherwise the retrieved passages on that page that hold the cited number.
"""
import re

import pymupdf

from highlight import GREEN, find_quote
from rag_uk import CITE, PDFS, pdf_page


def claims(answer, doc, page):
    """The sentences of the answer that cite (doc, page), without their citations."""
    out = []
    for sent in re.split(r"(?<=[.\]])\s+(?=[A-Z])", answer):
        if (doc, page) in [(d, p) for d, p in CITE.findall(sent)]:
            out.append(CITE.sub("", sent))
    return out


def numbers(text):
    """'1:12', '1200', '0.9' (not 'M4(2)')."""
    text = re.sub(r"M4\(\d\)|Category \d", "", text)
    return set(re.findall(r"\d+:\d+|\d+(?:\.\d+)?", text))


def find_number(page, n):
    return [pymupdf.Rect(w[:4]) for w in page.get_text("words")
            if re.fullmatch(re.escape(n) + r"(mm|m|%)?[.,;)]*", w[4])]


def mark(page, boxes, hits, outline=None):
    if outline is not None:
        page.draw_rect(outline + (-6, -4, 6, 4), color=GREEN, width=1.4, overlay=True)
    for r in boxes:
        page.draw_rect(r + (-1, -1, 1, 1), color=None, fill=GREEN, fill_opacity=0.16, overlay=True)
    for r in hits:
        page.draw_rect(r + (-2, -1, 2, 1), color=None, fill=GREEN, fill_opacity=0.45, overlay=True)


def table_hits(page, quote, nums):
    """For a quoted table row: (table rect, cited numbers on that row)."""
    tables = [pymupdf.Rect(t.bbox) for t in page.find_tables().tables]
    first = re.split(r" — |;", quote)[0]
    anchor = first.split(":")[-1].strip() if ":" in first else first          # '2m', or 'Private stair 1, 2'
    for t in tables:
        rows = [r for r in find_quote(page, anchor + " x x x")[:3] if t.intersects(r)] if len(anchor.split()) > 1 else \
               [r for r in find_number(page, re.sub(r"[a-z]+$", "", anchor)) if t.intersects(r)]
        if not rows:
            continue
        y0, y1 = rows[0].y0 - 3, rows[0].y1 + 3
        hits = [r for n in nums for r in find_number(page, n) if t.intersects(r) and r.y0 < y1 and r.y1 > y0]
        if hits:
            return t, hits
    return None, []


def page_image(doc, page_no, passages, answer, quote="", zoom=1.6):
    pno = pdf_page(doc, page_no, passages)
    pdf = pymupdf.open(PDFS[doc])
    page = pdf[pno - 1]
    nums = set().union(*map(numbers, claims(answer, doc, page_no))) or numbers(answer)
    if quote and (doc, page_no) in [(d, p) for d, p in CITE.findall(quote)]:
        q = CITE.sub("", quote).strip()
        if ";" in q or " — " in q:
            table, hits = table_hits(page, q, nums)
            if hits:
                mark(page, [], hits, table)
                return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
        boxes = find_quote(page, q)
        hits = [r for n in nums for r in find_number(page, n) if any(b.intersects(r) for b in boxes)]
        if len(boxes) >= 4 and hits:
            mark(page, boxes, hits)
            return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
    for p in passages:                                    # fall back to the retrieved passages on this page
        if (p["doc"], p["page"]) != (doc, page_no):
            continue
        if p["kind"] == "table":
            for t in page.find_tables().tables:
                rect = pymupdf.Rect(t.bbox)
                hits = [r for n in nums for r in find_number(page, n) if rect.intersects(r)]
                if hits:
                    mark(page, [], hits, rect)
                    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
            continue
        body = re.sub(r"^\d+\.\d+[a-h]?\s+", "", p["text"])
        boxes = find_quote(page, " ".join(body.split()[:40]))
        hits = [r for n in nums for r in find_number(page, n) if any(b.intersects(r) for b in boxes)]
        if hits:
            mark(page, boxes, hits)
            break
    return page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).tobytes("png")
