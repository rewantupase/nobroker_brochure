# pdf_extractor

Extracts **text, images and tables** from web-scraped PDFs, organised in folders and traceable to the source PDF and page.
It is also what the NoBroker Brochure desktop apps (Windows, macOS) use to read builder brochures: original embedded
pictures with their place on the page, and real tables (room sizes, configurations) for the brochure importer.

| Part | Library | Module |
|---|---|---|
| Text, whole document and page by page with layout | pdfminer.six (`extract_text`, `extract_pages`), `re` | `extract_text.py` |
| Embedded images, original format, per page, no duplicates | PyMuPDF (`pymupdf`/`fitz`) + Pillow | `extract_images.py` |
| Tables to DataFrames, CSV and Excel | PyMuPDF `find_tables` + pdfplumber + pandas (tabula-py optional: `--table-engine tabula`, needs Java) | `extract_tables.py` |
| Discovery, checks, per-PDF summary, manifest, logging | standard library | `pipeline.py` |

## Install

```bash
pip install -r pdf_extractor/requirements.txt
```

Tables come from PyMuPDF's own table finder (in-process, no Java) with pdfplumber as a second opinion. tabula-py is optional
(`pip install tabula-py`, a **Java** runtime on the PATH, `--table-engine tabula`): it starts a Java process per page, which is slow
and opens console windows on Windows, so it is never used automatically.

**Licence note:** PyMuPDF is AGPL-3.0, or a commercial licence from Artifex. Fine for internal use; check with legal
before giving the software to anyone outside the company.

## Use

```bash
python -m pdf_extractor.pipeline pdf_extractor/input_pdfs --out pdf_extractor/output
python -m pdf_extractor.pipeline a.pdf b.pdf more_pdfs/ --out out --no-tables --min-image-px 150 -v
```

```python
from pdf_extractor import run, process_pdf
manifest = run(["input_pdfs"], "output")            # files and/or folders (searched recursively)
summary = process_pdf("brochure.pdf", "output")     # one PDF
```

## Output

```
output/
  text/<id>/<id>.txt            whole document, with [page N] markers
  text/<id>/<id>.pages.json     per page: text, blocks with position and font size, needs_ocr, patterns found
  text/<id>/<id>.chunks.jsonl   page-aware chunks for search engines / RAG ({id, source, page, chunk, text, doc_id})
  images/<id>/<id>_p004_x18.jpg original images (JPEG stays JPEG; CMYK, JPX, masks become PNG)
  images/<id>/<id>.images.json  per image: pages and position (bbox, share of the page), size, format, hashes, kind (plan/photo)
  tables/<id>/<id>_p007_t1.csv  each table; tables/<id>/<id>_tables.xlsx one sheet per table; <id>.tables.json with rows
  metadata/<id>.json            per PDF: source, SHA-256, PDF info, status of each step, counts, timings, errors
  metadata/manifest.json        the whole run;  pipeline.log  the log
```
`<id>` is the file name plus the first 8 characters of its SHA-256: the same PDF downloaded twice is processed once.

## What it handles

- **Not every PDF has text:** pages without selectable text (scans, outlined text) are listed in `pages_needing_ocr`;
  nothing is guessed. Line-art pages without embedded pictures are rendered as `page_render` images.
- **Broken downloads:** empty files, web pages saved as `.pdf`, truncated, password-protected or corrupted PDFs are
  skipped with the reason in the manifest. One failing step (say, tables) never stops the others (`status: partial`).
- **Duplicates:** identical files (SHA-256), the same image object on several pages (saved once, all pages listed),
  identical or near-identical images (content hash + perceptual hash; the larger copy is kept).
- **Tables:** every page is tried with PyMuPDF (ruled lines, then word alignment) and pdfplumber (ruled lines, word alignment).
  A candidate is kept only if it looks like a table: at least 2x2, enough filled cells, no whole table squashed into one
  cell, no prose cut into columns, and a numeric column for word-aligned finds. Overlapping finds keep the most complete.
  Headers are found and normalised (snake_case, unique), whitespace and missing values cleaned.
- **Image kind:** `plan` for drawings (floor plans, site plans, maps: mostly white, little colour, sharp lines or a
  clean white sheet), `photo` otherwise. Bright white interiors stay photos.
