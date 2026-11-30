"""OCR for pages whose text is not in the PDF's text layer (flattened / outlined headings, text inside pictures,
rotated titles such as a vertical "DEVELOPMENT PLAN").

RapidOCR = PaddleOCR's detection + recognition models run with onnxruntime: free, offline, ~14 MB of models inside the
package, CPU only (about 0.5 s per page). The result is rebuilt into lines (column gaps become TABs, like pymupdf_text)
and merged with the text layer: a page without text gets the OCR text, a page with text only gets the OCR lines the text
layer does not already contain.
"""
import re, threading
from .common import log

try:
    import pymupdf as fitz
except ImportError:
    import fitz

_ocr = None; _lock = threading.Lock(); _err = ""

def engine():
    """The OCR engine (created once) or None when RapidOCR / its dependencies are not installed."""
    global _ocr, _err
    if _ocr is not None or _err: return _ocr
    with _lock:
        if _ocr is None and not _err:
            try:
                from rapidocr_onnxruntime import RapidOCR
                _ocr = RapidOCR()
            except Exception as e:
                _err = f"OCR not available: {e}"; log.warning(_err)
    return _ocr

def error(): return _err

def _norm(s): return re.sub(r"[^a-z0-9]+", "", str(s).lower())

_FIX = [
    (re.compile(r"\b([A-Z]{2,})([A-Z][a-z])"), r"\1 \2"),                       # RERANo -> RERA No
    (re.compile(r"(?<=\d)(?=(?:BHK|Cr|Lakh|sq|sft|kms?|mins?)\b)", re.I), " "),  # 2BHK -> 2 BHK, 515sq -> 515 sq
    (re.compile(r"\b(BHK)(?=[A-Z][a-z])"), r"\1 "),                              # BHKEast -> BHK East
    (re.compile(r"(?i)\b(north|south|east|west)(facing)\b"), r"\1 \2"),          # Eastfacing -> East facing
    (re.compile(r"(?i)\b(north|south)(east|west)\b"), lambda m: m.group(1) + "-" + m.group(2)),
    (re.compile(r"(?i)\b(carpet|built|super)(area)\b"), r"\1 \2"),
    (re.compile(r"\bNo\.(?=[A-Z0-9])"), "No. "),
]
def repair(line):
    for rx, rep in _FIX: line = rx.sub(rep, line)
    return line

def _boxes_to_lines(items, scale):
    """items: [(x0, y0, x1, y1, text)] in pixels -> text lines, TAB between column gaps, blank line for big vertical gaps."""
    rows = []
    for x0, y0, x1, y1, t in items:
        h = max(1.0, y1 - y0); yc = (y0 + y1) / 2
        row = next((r for r in rows if abs(r["y"] - yc) < max(4, min(h, r["h"]) * 0.5)), None)
        if row is None: rows.append(row := {"y": yc, "h": h, "items": []})
        row["items"].append((x0, x1, h, t))
    rows.sort(key=lambda r: r["y"])
    out, prev = [], None
    for r in rows:
        line, end = "", None
        for x0, x1, h, t in sorted(r["items"]):
            if end is None: line = t
            else: line += ("\t" if x0 - end > max(18, h * 1.4) else " ") + t
            end = x1 if end is None else max(end, x1)
        line = repair("\t".join(c.strip() for c in line.split("\t") if c.strip()))
        if not line: continue
        if prev and r["y"] - prev["y"] > max(r["h"], prev["h"]) * 1.9: out.append("")
        out.append(line); prev = r
    return out

def _read(eng, img, rot):
    import numpy as np
    from PIL import Image
    im = Image.fromarray(img) if rot == 0 else Image.fromarray(img).rotate(rot, expand=True)
    res, _ = eng(np.array(im)); res = res or []
    items = []
    for box, text, conf in res:
        if float(conf) < 0.5 or not str(text).strip(): continue
        xs = [p[0] for p in box]; ys = [p[1] for p in box]
        items.append((min(xs), min(ys), max(xs), max(ys), str(text).strip()))
    return items

def ocr_page(page, dpi=170):
    """Lines of text read from the page picture ([] when there is nothing or OCR is unavailable)."""
    eng = engine()
    if eng is None: return []
    import numpy as np
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    items = _read(eng, img, 0)
    if sum(len(t) for *_, t in items) < 25:          # maybe the whole page is turned sideways
        best = items
        for rot in (90, 270):
            alt = _read(eng, img, rot)
            if sum(len(t) for *_, t in alt) > sum(len(t) for *_, t in best): best = alt
        items = best
    return _boxes_to_lines(items, dpi / 72)

def merge(text, ocr_lines):
    """Page text + OCR lines. Without text the OCR text is the page; with text only lines the text layer lacks are appended."""
    if not ocr_lines: return text, 0
    have = _norm(text)
    if len(have) < 30: return "\n".join(ocr_lines) + "\n", len([l for l in ocr_lines if l])
    new = []
    for l in ocr_lines:
        n = _norm(l.replace("\t", ""))
        words = l.replace("\t", " ").split()
        if len(n) < 4 or n in have: continue
        if len(words) == 1 and not re.search(r"\d", l) and not l.isupper(): continue   # a lone stray word is usually noise
        new.append(l)
    return (text + ("\n" + "\n".join(new) + "\n" if new else "")), len(new)

def ocr_document(path_or_doc, texts, max_pages=40, dpi=170):
    """texts: text-layer text per page. Returns (merged texts, [page numbers (1-based) that got OCR text])."""
    if engine() is None: return list(texts), []
    doc = path_or_doc if hasattr(path_or_doc, "page_count") else fitz.open(str(path_or_doc))
    out, hit = list(texts), []
    try:
        for i in range(min(doc.page_count, max_pages)):
            try: lines = ocr_page(doc[i], dpi)
            except Exception as e: log.warning("OCR page %d failed: %s", i + 1, e); continue
            out[i], n = merge(out[i] if i < len(out) else "", lines)
            if n: hit.append(i + 1)
    finally:
        if doc is not path_or_doc: doc.close()
    return out, hit
