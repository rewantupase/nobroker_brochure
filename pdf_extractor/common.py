"""Shared helpers: logging, hashing, safe names, JSON writing."""
import hashlib, json, logging, re
from pathlib import Path

log = logging.getLogger("pdf_extractor")

def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""): h.update(b)
    return h.hexdigest()

def doc_id(path, sha):
    """Stable id for one PDF: readable stem + short content hash (two different files with the same name never collide)."""
    stem = re.sub(r"[^A-Za-z0-9]+", "_", Path(path).stem).strip("_")[:60] or "document"
    return f"{stem}_{sha[:8]}"

def write_json(path, data):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return path

def setup_logging(log_file=None, level=logging.INFO):
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S")
    log.setLevel(level); log.handlers.clear()
    sh = logging.StreamHandler(); sh.setFormatter(fmt); log.addHandler(sh)
    if log_file:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8"); fh.setFormatter(fmt); log.addHandler(fh)
    return log
