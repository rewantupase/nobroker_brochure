"""Table extraction: PyMuPDF's table finder first (in-process, fast, no Java, no console windows), pdfplumber as a second
opinion, tabula-py only when asked for (engine="tabula").

tabula-py runs Tabula, a Java program: every call starts a Java process (slow, and on Windows it flashes a console window
for each page), so it is never used automatically any more. When a method fails on a page the others still run, so the
pipeline never stops on tables.
Each table is read page by page (so it keeps its page number), cleaned (empty rows/columns dropped, header row found,
header names normalised, whitespace and missing values normalised, duplicate tables dropped) and exported as CSV and
into one Excel workbook per PDF (one sheet per table)."""
import re, shutil, subprocess
from pathlib import Path

import pandas as pd

from .common import log

_java = None
def java_available():
    """True when a Java runtime answers (tabula-py needs it)."""
    global _java
    if _java is None:
        exe = shutil.which("java")
        try: _java = bool(exe) and subprocess.run([exe, "-version"], capture_output=True, timeout=15).returncode == 0
        except Exception: _java = False
    return _java

def _snake(s):
    s = re.sub(r"[^0-9A-Za-z]+", "_", str(s).strip().lower()).strip("_")
    return s or "col"

def clean_table(df):
    """Normalised DataFrame or None when nothing useful is left."""
    if df is None or df.empty: return None
    df = df.copy()
    df = df.map(lambda v: re.sub(r"\s+", " ", str(v)).strip() if pd.notna(v) else "")
    df = df.replace({"": pd.NA, "nan": pd.NA, "None": pd.NA, "-": pd.NA, "–": pd.NA})
    df = df.dropna(how="all").dropna(axis=1, how="all")
    if df.empty or df.shape[0] < 1 or df.shape[1] < 2: return None
    cols = [str(c) for c in df.columns]
    generic = all(re.match(r"^(unnamed|\d+$|col)", c, re.I) for c in cols)
    first = df.iloc[0].tolist()
    if generic and all(isinstance(v, str) and not re.fullmatch(r"[\d,.\s₹%]+", v) for v in first if pd.notna(v)) and df.shape[0] > 1:
        df.columns = [v if pd.notna(v) else f"col_{i}" for i, v in enumerate(first)]   # first row is the header
        df = df.iloc[1:]
    names, seen = [], {}
    for c in df.columns:
        n = _snake(c); seen[n] = seen.get(n, 0) + 1
        names.append(n if seen[n] == 1 else f"{n}_{seen[n]}")
    df.columns = names
    df = df.fillna("").reset_index(drop=True)
    if df.shape[0] < 1 or (df.shape[0] == 1 and df.shape[1] < 3): return None
    return df

NUMISH = re.compile(r"^[₹$]?\s*[\d,.]+\s*(%|cr|crore|l|lakh|lac|k|sq\.?\s*ft|sqft|sft|mins?|kms?|km|m)?\.?$", re.I)

def table_quality(raw, needs_numbers):
    """0 when the candidate is not a real table, else a score (bigger = more complete).
    Rejects: a whole table squashed into one cell (common with ruled boxes), prose cut into columns (word-spacing
    detection on paragraphs), nearly empty grids; word-aligned candidates must have a numeric column (sizes, prices)."""
    if raw is None or raw.empty or raw.shape[0] < 2 or raw.shape[1] < 2: return 0
    cells = [[("" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)) for v in row] for row in raw.values.tolist()]
    flat = [c for r in cells for c in r]
    filled = [c.strip() for c in flat if c.strip()]
    if not filled or len(filled) / len(flat) < 0.35: return 0
    if any(c.count("\r") + c.count("\n") >= 3 for c in filled): return 0
    if sum(len(c) for c in filled) / len(filled) > 45: return 0
    cut = sum(1 for r in cells for a, b in zip(r, r[1:]) if re.search(r"[a-z]$", a.strip()) and re.match(r"[a-z]", b.strip()))
    if cut / max(1, len(cells)) > 0.3: return 0                       # words broken across columns: prose, not a table
    cols = list(zip(*cells))
    numeric = sum(1 for col in cols if (lambda v: v and sum(bool(NUMISH.match(x)) for x in v) / len(v) >= 0.6)([x.strip() for x in col if x.strip()]))
    if needs_numbers and not numeric: return 0
    return len(filled) + 5 * numeric

def _mu_tables(mu_page):
    """PyMuPDF's own table finder: ruled tables (lines) and word-aligned tables (text) -> [(engine, DataFrame)]."""
    out = []
    for name, kw in (("pymupdf-lines", {"strategy": "lines"}), ("pymupdf-text", {"strategy": "text"})):
        try:
            for t in mu_page.find_tables(**kw).tables:
                rows = [[("" if c is None else str(c)) for c in r] for r in t.extract()]
                rows = [r for r in rows if any(c.strip() for c in r)]
                if rows: out.append((name, pd.DataFrame(rows, dtype=str)))
        except Exception as e:
            log.debug("pymupdf tables p%s: %s", mu_page.number + 1, e)
    return out

def _candidates(pdf_path, pno, pl_page, use_tabula, mu_page=None):
    """[(engine, raw DataFrame)] from every method that is available."""
    out = _mu_tables(mu_page) if mu_page is not None else []
    if use_tabula:
        import tabula
        for lattice in (True, False):
            try:
                for d in tabula.read_pdf(str(pdf_path), pages=pno, lattice=lattice, stream=not lattice, multiple_tables=True, silent=True,
                                         pandas_options={"header": None, "dtype": str}) or []:
                    out.append(("tabula-" + ("lattice" if lattice else "stream"), d))
            except Exception as e:
                log.debug("tabula p%d: %s", pno, e)
    for name, settings in (("pdfplumber-lines", None), ("pdfplumber-text", {"vertical_strategy": "text", "horizontal_strategy": "text"})):
        try:
            for t in (pl_page.extract_tables(settings) if settings else pl_page.extract_tables()) or []:
                rows = [r for r in t if r and any(c not in (None, "") for c in r)]
                if rows: out.append((name, pd.DataFrame(rows, dtype=str)))
        except Exception as e:
            log.debug("pdfplumber p%d: %s", pno, e)
    return out

def _overlap(a, b):
    sa = {x for x in a.values.ravel().tolist() if x}; sb = {x for x in b.values.ravel().tolist() if x}
    return len(sa & sb) / max(1, min(len(sa), len(sb)))

def extract_tables(pdf_path, out_dir, source=None, pages=None, engine="auto", max_pages=120):
    """Returns [{table, source_pdf, page, engine, rows, cols, columns, csv, sheet, data}] and writes CSV files plus
    <id>_tables.xlsx into out_dir. engine: 'auto' (PyMuPDF + pdfplumber, no Java), 'tabula' (adds Java tabula), 'pdfplumber' (pdfplumber only)."""
    import logging, pdfplumber
    logging.getLogger("tabula").setLevel(logging.ERROR)   # tabula prints Java's start-up notices as warnings
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    source = source or Path(pdf_path).name; stem = out_dir.name
    use_tabula = engine == "tabula"          # never automatic: Java starts a process per page (slow, flashing windows on Windows)
    if engine == "tabula" and not java_available(): raise RuntimeError("tabula-py needs Java: install a Java runtime (java on the PATH)")
    records, sigs = [], set()
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    mu = fitz.open(str(pdf_path)) if engine != "pdfplumber" else None
    with pdfplumber.open(str(pdf_path)) as pdf:
        nums = pages or list(range(1, min(len(pdf.pages), max_pages) + 1))
        for pno in nums:
            try: cands = _candidates(pdf_path, pno, pdf.pages[pno - 1], use_tabula, mu[pno - 1] if mu is not None else None)
            except Exception as e: log.warning("%s p%d: tables skipped (%s)", source, pno, e); continue
            scored = []
            for used, raw in cands:
                q = table_quality(raw, needs_numbers=used in ("tabula-stream", "pdfplumber-text", "pymupdf-text"))
                df = clean_table(raw) if q else None
                if df is not None: scored.append((q, used, df))
            kept = []
            for q, used, df in sorted(scored, key=lambda x: -x[0]):   # best first; overlapping finds of the same table dropped
                if any(_overlap(df, k[2]) > 0.6 for k in kept): continue
                kept.append((q, used, df))
            for k, (q, used, df) in enumerate(kept):
                sig = hash(df.to_csv(index=False))
                if sig in sigs: continue
                sigs.add(sig)
                n = len(records) + 1; name = f"{stem}_p{pno:03d}_t{k + 1}"
                df.to_csv(out_dir / f"{name}.csv", index=False, encoding="utf-8")
                records.append({"table": n, "source_pdf": source, "page": pno, "engine": used, "quality": q, "rows": int(df.shape[0]), "cols": int(df.shape[1]),
                                "columns": list(df.columns), "csv": f"{name}.csv", "sheet": f"p{pno}_t{k + 1}"[:31],
                                "data": df.values.tolist(), "_df": df})
    if mu is not None: mu.close()
    if records:
        with pd.ExcelWriter(out_dir / f"{stem}_tables.xlsx", engine="openpyxl") as xw:
            for r in records: r["_df"].to_excel(xw, sheet_name=r["sheet"], index=False)
    for r in records: r.pop("_df", None)
    log.debug("tables: %d", len(records))
    return records
