"""The extraction pipeline: one or many PDFs in, organised and traceable text, images and tables out.

    python -m pdf_extractor.pipeline input_pdfs/ more.pdf --out output
    python -m pdf_extractor.pipeline input_pdfs --no-tables --min-image-px 150

output/
  text/<id>/       <id>.txt (whole document), <id>.pages.json (page by page, blocks with positions, patterns),
                   <id>.chunks.jsonl (page-aware chunks for search / RAG)
  images/<id>/     <id>_p003_x41.jpg ... (original format), with pages and position in the metadata
  tables/<id>/     <id>_p007_t1.csv ... and <id>_tables.xlsx
  metadata/<id>.json   everything about one PDF: source, hash, PDF info, per-step status, counts, timings, errors
  metadata/manifest.json   all PDFs of the run;  pipeline.log   the log
<id> = file name + the first 8 characters of its SHA-256, so the same PDF downloaded twice is processed once."""
import argparse, json, sys, time
from pathlib import Path

if __package__ in (None, ""):   # run as a script: python pdf_extractor/pipeline.py
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); __package__ = "pdf_extractor"

from .common import doc_id, log, setup_logging, sha256_file, write_json

STEPS = ("text", "images", "tables")

def discover(inputs):
    """PDF files from files and folders (recursive). Returns unique paths in input order."""
    seen, out = set(), []
    for item in inputs:
        p = Path(item)
        found = sorted(p.rglob("*.pdf")) + sorted(p.rglob("*.PDF")) if p.is_dir() else [p]
        for f in found:
            r = f.resolve()
            if r not in seen: seen.add(r); out.append(f)
    return out

def check_pdf(path):
    """(ok, info or reason). Catches files that are not PDFs (HTML error pages saved as .pdf are common when scraping),
    empty or truncated downloads, password-protected and unreadable files."""
    p = Path(path)
    if not p.is_file(): return False, "file not found"
    with open(p, "rb") as f: head = f.read(1024)
    if not head.strip(): return False, "file is empty"
    if b"%PDF" not in head:
        return False, "not a PDF (the download was a web page)" if b"<html" in head.lower() or b"<!doctype" in head.lower() else "not a PDF"
    if p.stat().st_size < 200: return False, "file is truncated"
    try:
        from .extract_images import fitz
        d = fitz.open(str(p))
        try:
            if d.needs_pass: return False, "password protected"
            info = {"pages": d.page_count, "pdf_metadata": {k: v for k, v in (d.metadata or {}).items() if v}}
        finally: d.close()
        if info["pages"] == 0: return False, "no pages"
        return True, info
    except ImportError:
        import pdfplumber
        try:
            with pdfplumber.open(str(p)) as pdf: return True, {"pages": len(pdf.pages), "pdf_metadata": {k: str(v) for k, v in (pdf.metadata or {}).items()}}
        except Exception as e: return False, f"cannot be read: {e}"
    except Exception as e:
        return False, f"corrupted or unreadable: {e}"

def process_pdf(path, out="output", steps=STEPS, min_image_px=80, table_engine="auto", ids_done=None):
    """Runs every step on one PDF; one failing step never stops the others. Returns the summary dict."""
    from . import extract_images, extract_tables, extract_text
    out = Path(out); t0 = time.time(); path = Path(path)
    summary = {"source_pdf": str(path), "file": path.name, "status": "ok", "steps": {}, "errors": []}
    ok, info = check_pdf(path)
    if not ok:
        summary.update(status="skipped", reason=info); log.warning("%s: skipped (%s)", path.name, info); return summary
    sha = sha256_file(path); did = doc_id(path, sha)
    summary.update(id=did, sha256=sha, size_bytes=path.stat().st_size, **info)
    if ids_done is not None:
        if sha in ids_done:
            summary.update(status="duplicate", duplicate_of=ids_done[sha]); log.info("%s: same file as %s, skipped", path.name, ids_done[sha]); return summary
        ids_done[sha] = did
    log.info("%s: %d pages", path.name, info["pages"])

    def step(name, fn):
        s = time.time()
        try:
            res = fn(); summary["steps"][name] = {"status": "ok", "seconds": round(time.time() - s, 2), **res}
        except Exception as e:
            summary["steps"][name] = {"status": "failed", "error": str(e), "seconds": round(time.time() - s, 2)}
            summary["errors"].append(f"{name}: {e}"); log.exception("%s: %s failed", path.name, name)

    if "text" in steps:
        def do_text():
            d = out / "text" / did; d.mkdir(parents=True, exist_ok=True)
            pages = extract_text.extract_page_texts(path)
            full = "\n\n".join(f"[page {p['page']}]\n{p['text']}" for p in pages)
            (d / f"{did}.txt").write_text(full, encoding="utf-8")
            write_json(d / f"{did}.pages.json", {"source_pdf": path.name, "id": did, "pages": pages})
            ch = extract_text.chunks(pages, path.name)
            with open(d / f"{did}.chunks.jsonl", "w", encoding="utf-8") as f:
                for c in ch: f.write(json.dumps({**c, "doc_id": did}, ensure_ascii=False) + "\n")
            no_text = [p["page"] for p in pages if p["needs_ocr"]]
            pats = {}
            for p in pages:
                for k, v in p["patterns"].items(): pats.setdefault(k, []).extend(x for x in v if x not in pats.get(k, []))
            return {"characters": sum(len(p["text"]) for p in pages), "pages_with_text": len(pages) - len(no_text),
                    "pages_needing_ocr": no_text, "chunks": len(ch), "patterns": {k: v[:20] for k, v in pats.items()},
                    "files": [f"text/{did}/{did}.txt", f"text/{did}/{did}.pages.json", f"text/{did}/{did}.chunks.jsonl"]}
        step("text", do_text)
    if "images" in steps:
        def do_images():
            recs = extract_images.extract_images(path, out / "images" / did, source=path.name, min_px=min_image_px)
            write_json(out / "images" / did / f"{did}.images.json", recs)
            return {"count": len(recs), "by_kind": {k: sum(1 for r in recs if r["kind"] == k) for k in {r["kind"] for r in recs}},
                    "files": [f"images/{did}/{r['file']}" for r in recs]}
        step("images", do_images)
    if "tables" in steps:
        def do_tables():
            recs = extract_tables.extract_tables(path, out / "tables" / did, source=path.name, engine=table_engine)
            write_json(out / "tables" / did / f"{did}.tables.json", recs)
            return {"count": len(recs), "engine": sorted({r["engine"] for r in recs}), "java": (extract_tables.java_available() if table_engine == "tabula" else None),
                    "files": [f"tables/{did}/{r['csv']}" for r in recs]}
        step("tables", do_tables)

    if summary["errors"]: summary["status"] = "partial" if len(summary["errors"]) < len(steps) else "failed"
    summary["seconds"] = round(time.time() - t0, 2)
    write_json(out / "metadata" / f"{did}.json", summary)
    log.info("%s: %s in %.1fs (text %s, images %s, tables %s)", path.name, summary["status"], summary["seconds"],
             summary["steps"].get("text", {}).get("pages_with_text", "-"), summary["steps"].get("images", {}).get("count", "-"),
             summary["steps"].get("tables", {}).get("count", "-"))
    return summary

def run(inputs, out="output", steps=STEPS, **kw):
    """Processes every PDF found in inputs; writes metadata/manifest.json and returns it."""
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    if not log.handlers: setup_logging(out / "pipeline.log")
    files = discover(inputs); done, results = {}, []
    log.info("%d PDF file(s)", len(files))
    for f in files: results.append(process_pdf(f, out, steps, ids_done=done, **kw))
    manifest = {"output": str(out), "pdfs": len(results), "ok": sum(r["status"] == "ok" for r in results),
                "partial": sum(r["status"] == "partial" for r in results), "skipped": sum(r["status"] == "skipped" for r in results),
                "duplicates": sum(r["status"] == "duplicate" for r in results), "failed": sum(r["status"] == "failed" for r in results),
                "results": results}
    write_json(out / "metadata" / "manifest.json", manifest)
    return manifest

def analyze(path, out, min_image_px=120, table_engine="auto", ocr=True):
    """In-memory view for the brochure apps: images (with page placements) and tables, files written under out."""
    s = process_pdf(path, out, steps=("images", "tables"), min_image_px=min_image_px, table_engine=table_engine)
    did = s.get("id"); res = {"summary": s, "images": [], "tables": [], "text": []}
    try:
        from .pymupdf_text import document_pages
        res["text"] = document_pages(path)            # page text laid out for the importer (TABs = column gaps)
        res["ocr_pages"] = []
        if ocr:                                        # pages whose text is flattened / in pictures: read them with OCR
            from .ocr_text import ocr_document, engine, error
            res["text"], res["ocr_pages"] = ocr_document(path, res["text"])
            res["ocr"] = bool(engine()); res["ocr_error"] = error()
    except Exception as e:
        log.warning("%s: PyMuPDF text failed (%s)", path, e)
    if did:
        for name in ("images", "tables"):
            f = Path(out) / name / did / f"{did}.{name}.json"
            if f.exists(): res[name] = json.loads(f.read_text(encoding="utf-8"))
        res["dir"] = str(Path(out) / "images" / did)
    return res

def main(argv=None):
    ap = argparse.ArgumentParser(description="Extract text, images and tables from PDFs (pdfminer.six, PyMuPDF + Pillow, tabula-py + pandas).")
    ap.add_argument("inputs", nargs="+", help="PDF files and/or folders (searched recursively)")
    ap.add_argument("--out", default="output", help="output folder (default: output)")
    ap.add_argument("--no-text", action="store_true"); ap.add_argument("--no-images", action="store_true"); ap.add_argument("--no-tables", action="store_true")
    ap.add_argument("--min-image-px", type=int, default=80, help="skip images smaller than this on either side (icons, bullets)")
    ap.add_argument("--table-engine", choices=["auto", "tabula", "pdfplumber"], default="auto")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    steps = tuple(s for s in STEPS if not getattr(a, f"no_{s}"))
    setup_logging(Path(a.out) / "pipeline.log", 10 if a.verbose else 20)
    m = run(a.inputs, a.out, steps, min_image_px=a.min_image_px, table_engine=a.table_engine)
    print(f"\n{m['pdfs']} PDF(s): {m['ok']} ok, {m['partial']} partial, {m['failed']} failed, {m['skipped']} skipped, {m['duplicates']} duplicates")
    print(f"Results in {Path(a.out).resolve()} (summary: metadata/manifest.json)")
    return 0 if m["failed"] == 0 else 1

if __name__ == "__main__":
    sys.exit(main())
