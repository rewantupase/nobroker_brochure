"""Hybrid (keyword + fuzzy + semantic) ranking of web search results for the brochure importer.

Search engines give a list of {title, url, snippet}. Which of them is about THE building? Exact word matching fails on
"Ten X" / "TenX" / "10x", "L&T" / "L and T", or titles that put the developer first ("Crown by Lodha"). So every result
gets three independent scores, and they are fused with Reciprocal Rank Fusion (RRF), the usual way to combine rankings
that live on different scales:

  1. BM25        classic keyword ranking of the result text for the query words (title + words of the address + snippet)
  2. fuzzy       how much of the building name is present, tolerant to spelling, spacing and numerals (fuzzy token match
                 + containment of the name's character 4-grams)
  3. semantic    cosine similarity of sentence embeddings (all-MiniLM-L6-v2, ONNX, runs on the CPU in this app)

The semantic part is optional: if the model files are not there (or onnxruntime is missing) the ranking is keyword +
fuzzy only, and the answer says so. Nothing here calls the internet except the one-time model download fallback.
"""
import difflib, math, os, re, sys, tarfile, threading, urllib.parse, urllib.request
from pathlib import Path

MODEL_URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"   # all-MiniLM-L6-v2 (Apache-2.0), ONNX
STOP = {"the", "of", "by", "and", "at", "in", "a", "an", "for", "to", "on", "phase", "project", "residency", "residences", "homes", "apartments", "flats", "bhk"}
NUM = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12"}

_NUMX = re.compile(r"\b(" + "|".join(NUM) + r")x\b")
def norm(text):
    """lower case, '&' -> 'and', number words -> digits ('ten x' / 'tenx' / '10x' all become '10x'), 'L&T' -> larsen toubro,
    punctuation -> spaces."""
    t = str(text or "").lower().replace("&", " and ")
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = re.sub(r"\bl (?:and )?t\b", "larsen toubro", t)
    t = _NUMX.sub(lambda m: NUM[m.group(1)] + "x", t)
    t = " ".join(NUM.get(w, w) for w in t.split())
    return re.sub(r"\b(\d+) x\b", r"\1x", t)

def toks(text, drop_stop=True):
    return [w for w in norm(text).split() if not (drop_stop and w in STOP)]

def url_words(url):
    try: u = urllib.parse.unquote(url)
    except Exception: u = url
    u = re.sub(r"^https?://(www\.)?", "", u)
    return re.sub(r"[-_/.+=%?&]+", " ", u)

def doc_text(r):
    return " ".join(x for x in (r.get("title", ""), url_words(r.get("url", "")), r.get("snippet", "")) if x)

# ----------------------------------------------------------------------------- keyword (BM25)
def bm25(query_tokens, docs_tokens, k1=1.4, b=0.75):
    n = len(docs_tokens) or 1
    avg = sum(len(d) for d in docs_tokens) / n or 1
    df = {}
    for d in docs_tokens:
        for w in set(d): df[w] = df.get(w, 0) + 1
    out = []
    for d in docs_tokens:
        tf = {}
        for w in d: tf[w] = tf.get(w, 0) + 1
        s = 0.0
        for q in set(query_tokens):
            if q not in tf: continue
            idf = math.log(1 + (n - df[q] + 0.5) / (df[q] + 0.5))
            s += idf * tf[q] * (k1 + 1) / (tf[q] + k1 * (1 - b + b * len(d) / avg))
        out.append(s)
    return out

# ----------------------------------------------------------------------------- fuzzy
def _grams(s, n=4):
    s = s.replace(" ", "")
    return {s[i:i + n] for i in range(max(1, len(s) - n + 1))} if s else set()

def fuzzy(name_tokens, doc):
    """(coverage, containment). coverage: share of the name's words found in the text, allowing spelling slips and
    words written apart or together ('ten x' / 'tenx'). containment: share of the name's character 4-grams in the text."""
    dt = toks(doc, drop_stop=False); dset = set(dt)
    joined2 = {dt[i] + dt[i + 1] for i in range(len(dt) - 1)}
    cov = []
    for w in name_tokens:
        if w in dset or w in joined2: cov.append(1.0); continue
        best = max((difflib.SequenceMatcher(None, w, x).ratio() for x in (dset | joined2) if abs(len(x) - len(w)) <= 3), default=0.0)
        # a short word ("x", "10") must match exactly, longer ones may be a typo away
        cov.append(best if (len(w) >= 4 and best >= 0.82) else 0.0)
    coverage = sum(cov) / len(cov) if cov else 0.0
    ng = _grams("".join(name_tokens)); contain = len(ng & _grams("".join(dt))) / len(ng) if ng else 0.0
    return coverage, contain

# ----------------------------------------------------------------------------- semantic (ONNX MiniLM)
class Embedder:
    """all-MiniLM-L6-v2 via onnxruntime + tokenizers. Looks for the model in: $NB_MODEL_DIR, the app bundle, the app's
    data folder; downloads it once into the data folder if it is nowhere (in a background thread, never blocking)."""
    def __init__(self, data_dir=None):
        self.data_dir = Path(data_dir) if data_dir else None
        self.sess = None; self.tok = None; self.lock = threading.Lock(); self.err = ""; self.downloading = False

    def _dirs(self):
        d = []
        if os.environ.get("NB_MODEL_DIR"): d.append(Path(os.environ["NB_MODEL_DIR"]))
        base = getattr(sys, "_MEIPASS", None)
        if base: d.append(Path(base) / "models" / "minilm")
        d.append(Path(__file__).resolve().parent / "models" / "minilm")
        if self.data_dir: d.append(self.data_dir / "models" / "minilm")
        return d

    def _find(self):
        for d in self._dirs():
            if (d / "model.onnx").is_file() and (d / "tokenizer.json").is_file(): return d
        return None

    def download(self):
        """One-time fallback when the model was not bundled: into <data>/models/minilm."""
        if not self.data_dir or self.downloading: return
        self.downloading = True
        def run():
            try:
                out = self.data_dir / "models" / "minilm"; out.mkdir(parents=True, exist_ok=True)
                tmp = out / "onnx.tar.gz"; urllib.request.urlretrieve(MODEL_URL, tmp)
                with tarfile.open(tmp) as t:
                    for m in t.getmembers():
                        if m.name.endswith(("model.onnx", "tokenizer.json")) and m.isfile():
                            m.name = os.path.basename(m.name); t.extract(m, out)   # no paths from the archive
                tmp.unlink(missing_ok=True)
            except Exception as e: self.err = f"model download failed: {e}"
            finally: self.downloading = False
        threading.Thread(target=run, daemon=True).start()

    def ready(self):
        if self.sess is not None: return True
        with self.lock:
            if self.sess is not None: return True
            d = self._find()
            if d is None:
                if not self.err: self.err = "model files not found"
                self.download(); return False
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer
                so = ort.SessionOptions(); so.intra_op_num_threads = 2; so.log_severity_level = 3
                self.sess = ort.InferenceSession(str(d / "model.onnx"), so, providers=["CPUExecutionProvider"])
                self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
                self.tok.enable_truncation(max_length=128); self.tok.enable_padding(length=None)
                self.names = {i.name for i in self.sess.get_inputs()}; self.err = ""
                return True
            except Exception as e:
                self.err = f"semantic model not available: {e}"; self.sess = None; return False

    def encode(self, texts):
        """L2-normalised sentence vectors (mean pooling over the attention mask)."""
        import numpy as np
        enc = self.tok.encode_batch([str(t)[:600] for t in texts])
        ids = np.array([e.ids for e in enc], dtype=np.int64); mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self.names: feed["token_type_ids"] = np.zeros_like(ids)
        out = self.sess.run(None, feed)[0]                      # (batch, tokens, 384)
        m = mask[..., None].astype(np.float32)
        v = (out * m).sum(1) / np.clip(m.sum(1), 1e-9, None)
        return v / np.clip(np.linalg.norm(v, axis=1, keepdims=True), 1e-9, None)

EMB = Embedder()

# ----------------------------------------------------------------------------- fusion
def _ranks(scores):
    order = sorted(range(len(scores)), key=lambda i: -scores[i]); r = [0] * len(scores)
    for pos, i in enumerate(order): r[i] = pos + 1
    return r

def rank_results(name, city, results, mode="pdf", embedder=None):
    """results: [{url, title, snippet?}] -> {ranked: [{..., score, about, maybe, signals}], semantic: bool, note: str}.
    about: confidently this building. maybe: not sure, but the closest of what was found (shown as a fallback)."""
    emb = embedder or EMB
    nt = toks(name); ct = toks(city)
    if not results: return {"ranked": [], "semantic": False, "note": ""}
    docs = [doc_text(r) for r in results]
    bm = bm25(nt + ct, [toks(d) for d in docs])
    fz = [fuzzy(nt, d) if nt else (1.0, 1.0) for d in docs]
    lex = [0.6 * c + 0.4 * k for c, k in fz]
    dense = [0.0] * len(results); sem = False; note = ""
    try:
        if emb.ready():
            q = f"{name} {city} residential project" + (" brochure" if mode == "pdf" else "")
            vecs = emb.encode([q] + docs); dense = [float(vecs[0] @ v) for v in vecs[1:]]; sem = True
        else: note = emb.err
    except Exception as e: note = f"semantic ranking failed: {e}"; dense = [0.0] * len(results)
    # Reciprocal Rank Fusion of the three rankings (semantic only when available)
    lists = [bm, lex] + ([dense] if sem else []); weights = [0.7, 1.3] + ([1.0] if sem else [])
    rr = [_ranks(l) for l in lists]
    fused = [sum(w / (60 + r[i]) for w, r in zip(weights, rr)) for i in range(len(results))]
    out = []
    for i, r in enumerate(results):
        cov, con = fz[i]; is_pdf = bool(re.search(r"\.pdf(\?|#|$)", r.get("url", ""), re.I))
        # the building name is present (fuzzy), or the meaning is clearly the same and most of the name is there
        about = (cov >= 0.75 and con >= 0.5) or (sem and dense[i] >= 0.55 and cov >= 0.6 and con >= 0.4) or (not nt)
        bonus = (0.004 if is_pdf and mode == "pdf" else 0) + (0.002 if "brochure" in docs[i].lower() else 0)
        out.append({**r, "score": round(fused[i] + bonus, 5), "about": bool(about),
                    "signals": {"bm25": round(bm[i], 2), "coverage": round(cov, 2), "ngram": round(con, 2), "semantic": round(dense[i], 2) if sem else None}})
    out.sort(key=lambda x: (not x["about"], -x["score"]))      # sure ones first, each group by fused score
    if not any(x["about"] for x in out):                      # nothing sure: mark the closest few as maybe
        for x in out[:5]:
            if x["signals"]["coverage"] >= 0.4 or (x["signals"]["semantic"] or 0) >= 0.45: x["maybe"] = True
    return {"ranked": out, "semantic": sem, "note": note}
