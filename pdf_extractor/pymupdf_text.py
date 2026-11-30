"""Page text with PyMuPDF, laid out the way the brochure importer reads it.

Words are grouped into lines by their height on the page and read left to right; a wide gap between two words on the
same line (a column break, a table cell) becomes a TAB, and a large vertical gap becomes a blank line. This keeps side by
side lists, label/value rows and room-size tables apart, which plain text extraction often runs together.
PyMuPDF also reads many PDFs (unusual fonts, CID/CJK encodings, rotated pages) that browser PDF readers get wrong.
PyMuPDF is AGPL-3.0 (or Artifex commercial licence)."""
try:
    import pymupdf as fitz
except ImportError:
    import fitz

def page_text(page):
    """One page as text: lines top to bottom, TABs for column gaps, blank lines between blocks."""
    words = page.get_text("words")                       # (x0, y0, x1, y1, word, block, line, word_no)
    rows, seen = [], set()
    for x0, y0, x1, y1, w, *_ in words:
        if not w.strip(): continue
        key = (w, round(x0 / 4), round(y0 / 4))        # the same word drawn twice (shadow / outline layers)
        if key in seen: continue
        seen.add(key)
        h = max(1.0, y1 - y0); yc = (y0 + y1) / 2
        row = next((r for r in rows if abs(r["y"] - yc) < max(2.5, min(h, r["h"]) * 0.45)), None)
        if row is None: rows.append(row := {"y": yc, "h": h, "items": []})
        row["items"].append((x0, x1, h, w))
    rows.sort(key=lambda r: r["y"])
    out, prev = [], None
    for r in rows:
        line, end = "", None
        for x0, x1, h, w in sorted(r["items"]):
            if end is None: line = w
            else:
                gap = x0 - end
                line += ("\t" if gap > max(9, h * 1.1) else " ") + w
            end = x1 if end is None else max(end, x1)
        line = "\t".join(c.strip() for c in line.split("\t") if c.strip())
        if not line: continue
        if prev and r["y"] - prev["y"] > max(r["h"], prev["h"]) * 1.9: out.append("")
        out.append(line); prev = r
    return "\n".join(out) + ("\n" if out else "")

def document_pages(path_or_doc):
    """[text of page 1, text of page 2, ...]; a page without selectable text gives ''."""
    doc = path_or_doc if hasattr(path_or_doc, "page_count") else fitz.open(str(path_or_doc))
    try: return [page_text(doc[i]) for i in range(doc.page_count)]
    finally:
        if doc is not path_or_doc: doc.close()

def render_page(path, page_no, dpi=110):
    """PNG bytes of one page (1-based), for apps that cannot render the PDF themselves."""
    doc = fitz.open(str(path))
    try: return doc[page_no - 1].get_pixmap(dpi=dpi, alpha=False).tobytes("png")
    finally: doc.close()
