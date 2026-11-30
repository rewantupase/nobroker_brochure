"""Text extraction with pdfminer.six.

- extract_document_text(): the whole document as one string (pdfminer.high_level.extract_text).
- extract_page_texts(): page by page with layout (pdfminer.high_level.extract_pages): text blocks with their
  position, read top-to-bottom / left-to-right, so headings, columns and table-like rows stay recognisable.
- clean_text() / find_patterns(): re-based cleaning and pattern matching (BHK, areas, prices, RERA, phones, e-mails,
  PIN codes, distances).
- chunks(): page-aware chunks for search / RAG, every chunk carries its source PDF and page.
Pages without selectable text (scanned pages, text drawn as outlines) are flagged as needs_ocr: nothing is invented."""
import re
from pdfminer.high_level import extract_pages, extract_text
from pdfminer.layout import LAParams, LTTextContainer, LTTextLine, LTChar

from .common import log

LA = LAParams(line_margin=0.5, word_margin=0.1, char_margin=2.0, boxes_flow=0.5)

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
def clean_text(t):
    """Normalise extracted text without losing structure: control characters out, hyphenated line breaks joined,
    runs of spaces collapsed, at most one blank line between paragraphs."""
    t = _CTRL.sub("", t or "").replace(" ", " ").replace("ﬁ", "fi").replace("ﬂ", "fl")
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", t)            # hyphenation at line ends
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()

PATTERNS = {
    "bhk": r"\b\d(?:\.\d)?\s*-?\s*BHK\b",
    "area_sqft": r"\b\d{1,2},?\d{3}(?:\.\d+)?(?:\s*(?:–|-|to)\s*\d{1,2},?\d{3}(?:\.\d+)?)?\s*(?:sq\.?\s*ft\.?|sqft|sft|square\s*feet)|\b\d{3}(?:\.\d+)?(?:\s*(?:–|-|to)\s*\d{3,4})?\s*(?:sq\.?\s*ft\.?|sqft|sft)",
    "price_inr": r"₹\s?\d[\d,]*(?:\.\d+)?\s*(?:Cr|Crore|L|Lakh|Lac|K)?\.?",
    "rera": r"\bP5\d{10}\b|\b(?:PRM|PR)/[A-Z]{2}/[A-Z0-9/]+\b",
    "phone": r"(?:\+91[\s-]?)?\b[6-9]\d{4}[\s-]?\d{5}\b",
    "email": r"\b[\w.+-]+@[\w-]+\.[\w.]+\b",
    "pincode": r"\b[1-9]\d{5}\b",
    "distance": r"\b\d{1,3}(?:\.\d+)?\s*(?:mins?|minutes|kms?|km)\b",
}
def find_patterns(text):
    out = {}
    for k, p in PATTERNS.items():
        hits = list(dict.fromkeys(m.group(0).strip() for m in re.finditer(p, text or "", re.I)))
        if hits: out[k] = hits
    return out

def extract_document_text(path, password=""):
    """The whole document as one cleaned string."""
    return clean_text(extract_text(str(path), password=password, laparams=LA))

def _font_size(box):
    for line in box:
        if isinstance(line, LTTextLine):
            for ch in line:
                if isinstance(ch, LTChar): return round(ch.size, 1)
    return None

def extract_page_texts(path, password=""):
    """[{page, text, blocks:[{text, bbox, font_size}], width, height, needs_ocr, patterns}] in reading order."""
    pages = []
    for no, layout in enumerate(extract_pages(str(path), password=password, laparams=LA), 1):
        blocks = []
        for el in layout:
            if isinstance(el, LTTextContainer):
                t = clean_text(el.get_text())
                if t: blocks.append({"text": t, "bbox": [round(v, 1) for v in el.bbox], "font_size": _font_size(el)})
        # reading order: top to bottom (PDF y grows upwards), then left to right
        blocks.sort(key=lambda b: (-round(b["bbox"][3] / 6), b["bbox"][0]))
        text = "\n\n".join(b["text"] for b in blocks)
        pages.append({"page": no, "text": text, "blocks": blocks, "width": round(layout.width, 1), "height": round(layout.height, 1),
                      "needs_ocr": len(re.sub(r"\s", "", text)) < 20, "patterns": find_patterns(text)})
    log.debug("text: %d pages", len(pages))
    return pages

def chunks(pages, source, size=1200, overlap=150):
    """Page-aware chunks for search engines / RAG: never cross a page, each one traceable to its PDF and page."""
    out = []
    for p in pages:
        t = p["text"]
        if not t: continue
        start, n = 0, 0
        while start < len(t):
            end = min(len(t), start + size)
            if end < len(t):   # cut at a paragraph or sentence end when possible
                cut = max(t.rfind("\n\n", start, end), t.rfind(". ", start, end))
                if cut > start + size // 2: end = cut + 1
            out.append({"id": f"{source}#p{p['page']}c{n}", "source": source, "page": p["page"], "chunk": n, "text": t[start:end].strip()})
            n += 1
            start = end if end >= len(t) else max(end - overlap, start + 1)
    return out
