"""pdf_extractor: text, images and tables from web-scraped PDFs, with page-level traceability.

    from pdf_extractor import process_pdf, run
    summary = process_pdf("brochure.pdf", "output")        # one PDF
    manifest = run(["input_pdfs"], "output")                # files and/or folders

or from the command line:  python -m pdf_extractor.pipeline input_pdfs --out output
"""
from .pipeline import process_pdf, run, analyze  # noqa: F401

__version__ = "1.1.0"
