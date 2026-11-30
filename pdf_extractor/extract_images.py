"""Image extraction with PyMuPDF (pymupdf / fitz) + Pillow.

Every page is visited and every embedded image is taken out at its original resolution and format (JPEG stays JPEG,
PNG stays PNG; formats browsers cannot show, like JPX/JBIG2/CMYK, are converted to PNG with Pillow). Images with a soft
mask (transparency) are rebuilt with their alpha channel. Each image is linked to its source PDF, the pages it appears on
and where on the page (bbox, share of the page).

Duplicates are skipped twice over: the same image object used on several pages is saved once (with all its pages), and
identical or near-identical pictures stored as different objects are recognised by content hash and a perceptual hash.
Pages that have no images but a lot of vector drawing (line-art floor plans are often drawn, not embedded) can also be
rendered as a page picture, flagged kind="page_render".

PyMuPDF is AGPL-3.0 (or Artifex commercial licence)."""
import hashlib, io
from pathlib import Path

from PIL import Image

from .common import log

try:
    import pymupdf as fitz            # PyMuPDF >= 1.24
except ImportError:                   # older releases
    import fitz

WEB_FORMATS = {"jpeg": "jpg", "jpg": "jpg", "png": "png", "webp": "webp", "gif": "gif"}

def ahash(img, size=8):
    g = img.convert("L").resize((size, size))
    px = list(g.getdata()); m = sum(px) / len(px)
    return int("".join("1" if v > m else "0" for v in px), 2)

def near(a, b, bits=5): return bin(a ^ b).count("1") <= bits

def kind_hint(img):
    """'plan' for drawings (floor plans, maps, site plans): mostly white, little colour, and either a clean white sheet
    or sharp lines rather than soft gradients (so bright white interiors stay 'photo'). 3D / colour plans look like
    photos here: the page text decides those (see the brochure importer)."""
    from PIL import ImageFilter
    t = img.convert("RGB"); t.thumbnail((160, 160)); px = list(t.getdata()); n = len(px) or 1
    hsv = list(t.convert("HSV").getdata())
    sat = sum(p[1] for p in hsv) / n / 255
    white = sum(1 for p in hsv if p[2] > 215 and p[1] < 40) / n
    if not (sat < 0.22 and white > 0.40): return "photo"
    if sum(1 for r, g, b in px if min(r, g, b) >= 248) / n >= 0.25: return "plan"
    ev = list(t.convert("L").filter(ImageFilter.FIND_EDGES).getdata())
    strong = sum(1 for v in ev if v > 60); soft = sum(1 for v in ev if 8 < v <= 60)
    return "plan" if strong >= 1.6 * soft else "photo"

def _pixmap_bytes(doc, xref, smask):
    """An image that needs PyMuPDF to rebuild it (soft mask, CMYK, unusual colour space) as PNG bytes."""
    pix = fitz.Pixmap(doc, xref)
    if smask:
        try: pix = fitz.Pixmap(pix, fitz.Pixmap(doc, smask))
        except Exception: pass
    if pix.colorspace and pix.colorspace.n not in (1, 3):
        pix = fitz.Pixmap(fitz.csRGB, pix)
    return pix.tobytes("png")

def extract_images(pdf_path, out_dir, source=None, min_px=80, min_bytes=1500, render_vector_pages=True, dpi=130):
    """Saves the images of one PDF into out_dir; returns [{file, source_pdf, pages:[{page, bbox, share}], width, height,
    format, bytes, sha1, ahash, kind}]. Never raises for a single bad image: it is logged and skipped."""
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    source = source or Path(pdf_path).name
    stem = Path(out_dir).name
    doc = fitz.open(str(pdf_path))
    by_xref, by_sha, records = {}, {}, []
    hashes = []
    try:
        for pno in range(doc.page_count):
            page = doc[pno]; area = abs(page.rect.width * page.rect.height) or 1
            imgs = page.get_images(full=True)
            for info in imgs:
                xref, smask = info[0], info[1]
                try: rects = [r & page.rect for r in page.get_image_rects(xref)]   # only the part on the page
                except Exception: rects = []
                rects = [r for r in rects if r.width > 1 and r.height > 1]
                place = [{"page": pno + 1, "bbox": [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)],
                          "share": round(r.width * r.height / area, 4)} for r in rects] or [{"page": pno + 1, "bbox": None, "share": None}]
                if xref in by_xref:                       # the same picture again on another page
                    by_xref[xref]["pages"].extend(p for p in place if p not in by_xref[xref]["pages"]); continue
                try:
                    base = doc.extract_image(xref)
                    data, ext = base["image"], (base.get("ext") or "png").lower()
                    if smask or ext not in WEB_FORMATS or base.get("colorspace", 3) not in (1, 3):
                        data, ext = _pixmap_bytes(doc, xref, smask), "png"
                    img = Image.open(io.BytesIO(data)); img.load()
                except Exception as e:
                    log.warning("%s p%d: image %d skipped (%s)", source, pno + 1, xref, e); continue
                w, h = img.size
                if w < min_px or h < min_px or len(data) < min_bytes:   # icons, bullets, separators
                    continue
                sha = hashlib.sha1(data).hexdigest()
                if sha in by_sha:                          # identical bytes stored as another object
                    by_sha[sha]["pages"].extend(place); by_xref[xref] = by_sha[sha]; continue
                ah = ahash(img)
                dup = next((r for r, hh in hashes if near(hh, ah) and abs(r["width"] / r["height"] - w / h) < 0.05), None)
                if dup and dup["width"] * dup["height"] >= w * h:   # a smaller copy of a picture we already have
                    dup["pages"].extend(place); by_xref[xref] = dup; continue
                fmt = WEB_FORMATS.get(ext, "png")
                if fmt == "png" and ext != "png":
                    buf = io.BytesIO(); img.save(buf, "PNG"); data = buf.getvalue()
                name = f"{stem}_p{pno + 1:03d}_x{xref}.{fmt}"
                (out_dir / name).write_bytes(data)
                rec = {"file": name, "source_pdf": source, "pages": place, "width": w, "height": h, "format": fmt,
                       "bytes": len(data), "sha1": sha, "ahash": f"{ah:016x}", "kind": kind_hint(img), "xref": xref}
                if dup:   # bigger version of a picture saved before: keep both, link them
                    rec["near_duplicate_of"] = dup["file"]
                records.append(rec); by_xref[xref] = rec; by_sha[sha] = rec; hashes.append((rec, ah))
            # line-art pages: drawn with vectors, no embedded picture
            if render_vector_pages and not imgs:
                try: n_draw = len(page.get_drawings())
                except Exception: n_draw = 0
                if n_draw > 150:
                    pix = page.get_pixmap(dpi=dpi); name = f"{stem}_p{pno + 1:03d}_page.png"
                    pix.save(str(out_dir / name))
                    records.append({"file": name, "source_pdf": source, "pages": [{"page": pno + 1, "bbox": [0, 0, round(page.rect.width, 1), round(page.rect.height, 1)], "share": 1.0}],
                                    "width": pix.width, "height": pix.height, "format": "png", "bytes": (out_dir / name).stat().st_size,
                                    "kind": "page_render", "vector_items": n_draw})
    finally:
        doc.close()
    log.debug("images: %d saved", len(records))
    return records
