#!/usr/bin/env python3
"""Convert an (edited) brochure HTML file to PDF with the same renderer the generator uses.
Usage: python3 brochure/html_to_pdf.py output/<name>_html/brochure.html [out.pdf]"""
import subprocess, sys
from pathlib import Path
html = Path(sys.argv[1]).resolve()
pdf = Path(sys.argv[2]) if len(sys.argv) > 2 else html.with_suffix(".pdf")
subprocess.run(["node", str(Path(__file__).parent / "render_pdf.js"), str(html), str(pdf)], check=True)
print("wrote", pdf)
