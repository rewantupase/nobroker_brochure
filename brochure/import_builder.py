#!/usr/bin/env python3
"""Import a society's details and pictures from a builder (or other company) brochure PDF.

Three ways in:
  1. By name:   python3 brochure/import_builder.py --name "Raymond Ten X Habitat" --city Thane
                finds brochure PDFs on the web, downloads the best match, imports it.
  2. By link:   python3 brochure/import_builder.py --url https://builder.com/brochure.pdf --name "..."
  3. By file:   python3 brochure/import_builder.py --pdf brochure.pdf --name "..."

Partial import ("our own supply, their floor plans and layout"):
  python3 brochure/import_builder.py --pdf brochure.pdf --only plans --into our_society.xlsx
  copies only the floor plans, their carpet areas and the masterplan into the workbook the team already
  filled (units, prices, amenities stay ours). The original workbook is never overwritten.

Result: a workbook in the same format as input_template/NoBroker_brochure_input.xlsx plus an images/ folder
next to it, and an `import_report` sheet that says what was found, on which page, and what is still missing.
Add `--build` to produce the brochure PDF straight away.

Everything here is free. Web search uses DuckDuckGo with no key and no sign up (or your own free SearXNG via SEARXNG_URL).
--url also takes a builder's project web page: the PDF links on it are tried.
Optional, only if you set them: SERPER_API_KEY, GOOGLE_API_KEY + GOOGLE_CX, BRAVE_API_KEY (free tiers).
Google's own results page cannot be scraped (it shows a CAPTCHA), so this tool does not try to.
Brochures are the builder's copyrighted material: use them with permission."""
import warnings; warnings.filterwarnings("ignore", category=DeprecationWarning)
import logging; logging.getLogger("pdfminer").setLevel(logging.ERROR)
import argparse, hashlib, io, os, re, shutil, subprocess, sys, tempfile, urllib.parse
from collections import OrderedDict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
STOP = {"the", "of", "by", "and", "at", "in", "a", "an"}

def slug(t): return re.sub(r"[^a-z0-9]+", "", str(t).lower()) or "type"
def tokens(name): return [t for t in re.findall(r"[a-z0-9]+", name.lower()) if len(t) > 1 and t not in STOP]
def say(*a): print(*a, flush=True)

# =========================================================================== web search
def _http():
    import requests
    s = requests.Session(); s.headers["User-Agent"] = UA; return s

def browser_like_get(url, timeout=20, headers=None, method="GET", data=None):
    """A request that looks like Chrome's: curl_cffi (curl-impersonate) sends Chrome's TLS handshake, HTTP/2 settings and
    header set. Plain `requests` is recognised as a script by search engines and builder sites. No browser window, ~0.3 s.
    Raises ImportError when curl_cffi is not installed (the callers then use the older routes)."""
    from curl_cffi import requests as cr
    return cr.request(method, url, impersonate="chrome", timeout=timeout, headers=headers, data=data, allow_redirects=True)

HTML_FETCH = None   # set by the desktop app: url -> page HTML read through the real Edge/Chrome (search engines block plain Python requests)

def _parse_ddg(html, n):
    from bs4 import BeautifulSoup
    out = []; soup = BeautifulSoup(html, "html.parser")
    for a in soup.select("a.result__a, a.result-link"):
        u = a.get("href", "")
        if "uddg=" in u: u = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(u).query).get("uddg", [u])[0])
        if u.startswith("//"): u = "https:" + u
        if not (u.startswith("http") and "duckduckgo.com" not in u): continue
        box = a.find_parent(class_=re.compile(r"\bresult\b")); sn = box.select_one(".result__snippet") if box else None
        if sn is None:   # lite: the snippet is in the next table row
            tr = a.find_parent("tr"); nxt = tr.find_next_sibling("tr") if tr else None; sn = nxt.select_one("td.result-snippet") if nxt else None
        out.append({"title": a.get_text(" ", strip=True), "url": u, "snippet": sn.get_text(" ", strip=True) if sn else ""})
    return out[:n]

def _parse_bing_html(html, n):
    from bs4 import BeautifulSoup
    out = []
    for li in BeautifulSoup(html, "html.parser").select("li.b_algo, .b_algo"):
        a = li.select_one("h2 a")
        if a is None: continue
        u = _real_url(a.get("href", ""))
        if u.startswith("http") and "bing.com" not in u and "microsoft.com/en-us/bing" not in u:
            sn = li.select_one(".b_caption p, .b_lineclamp2, .b_lineclamp3, p")
            out.append({"title": a.get_text(" ", strip=True), "url": u, "snippet": sn.get_text(" ", strip=True) if sn else ""})
    return out[:n]

def _ddg(s, endpoint, query, n):
    from bs4 import BeautifulSoup
    r = s.post(endpoint, data={"q": query}, timeout=20); r.raise_for_status(); out = []
    for a in BeautifulSoup(r.text, "html.parser").select("a.result__a, a.result-link"):
        u = a.get("href", "")
        if "uddg=" in u: u = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(u).query).get("uddg", [u])[0])
        if u.startswith("//"): u = "https:" + u
        if u.startswith("http") and "duckduckgo.com" not in u: out.append({"title": a.get_text(" ", strip=True), "url": u})
    return out[:n]

NAMES = {"serper": "Serper", "google_cse": "Google", "brave": "Brave", "searxng": "SearXNG", "duckduckgo": "DuckDuckGo",
         "bing": "Bing", "mojeek": "Mojeek", "duckduckgo_lite": "DuckDuckGo Lite", "yahoo": "Yahoo"}

def _real_url(u):
    """The engines' redirect links -> the real address (DuckDuckGo uddg=, Bing ck/a u=a1<base64>, Yahoo /RU=)."""
    import base64
    m = re.search(r"[?&]uddg=([^&]+)", u)
    if m: u = urllib.parse.unquote(m.group(1))
    m = re.match(r"^https?://(?:www\.)?bing\.com/ck/a\?.*[?&]u=a1([^&]+)", u)
    if m:
        try: b = urllib.parse.unquote(m.group(1)); u = base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8", "ignore")
        except Exception: pass
    m = re.search(r"/RU=([^/]+)/R[KS]=", u)
    if m: u = urllib.parse.unquote(m.group(1))
    return "https:" + u if u.startswith("//") else u

def search_web(query, n=10, skip=()):
    """Returns ([{title,url}], provider_name).
    FREE by default: DuckDuckGo, Bing (RSS feed), Mojeek, DuckDuckGo Lite (no key, no sign up), plus your own SearXNG if SEARXNG_URL is set.
    Optional keys (free tiers) are used only if you set them: SERPER_API_KEY, GOOGLE_API_KEY + GOOGLE_CX, BRAVE_API_KEY."""
    s = _http(); errs = []
    if "serper" not in skip and os.getenv("SERPER_API_KEY"):
        try:
            r = s.post("https://google.serper.dev/search", json={"q": query, "num": n}, headers={"X-API-KEY": os.environ["SERPER_API_KEY"]}, timeout=20)
            r.raise_for_status()
            return [{"title": x.get("title", ""), "url": x["link"]} for x in r.json().get("organic", []) if x.get("link")], "serper"
        except Exception as e: errs.append(f"serper: {e}")
    if "google_cse" not in skip and os.getenv("GOOGLE_API_KEY") and os.getenv("GOOGLE_CX"):
        try:
            r = s.get("https://www.googleapis.com/customsearch/v1", params={"key": os.environ["GOOGLE_API_KEY"], "cx": os.environ["GOOGLE_CX"], "q": query, "num": min(n, 10)}, timeout=20)
            r.raise_for_status()
            return [{"title": x.get("title", ""), "url": x["link"]} for x in r.json().get("items", [])], "google_cse"
        except Exception as e: errs.append(f"google_cse: {e}")
    if "brave" not in skip and os.getenv("BRAVE_API_KEY"):
        try:
            r = s.get("https://api.search.brave.com/res/v1/web/search", params={"q": query, "count": n}, headers={"X-Subscription-Token": os.environ["BRAVE_API_KEY"], "Accept": "application/json"}, timeout=20)
            r.raise_for_status()
            return [{"title": x.get("title", ""), "url": x["url"]} for x in r.json().get("web", {}).get("results", [])], "brave"
        except Exception as e: errs.append(f"brave: {e}")
    if "searxng" not in skip and os.getenv("SEARXNG_URL"):   # free, open source, run it yourself (docker run -p 8888:8080 searxng/searxng)
        try:
            r = s.get(os.environ["SEARXNG_URL"].rstrip("/") + "/search", params={"q": query, "format": "json"}, timeout=20); r.raise_for_status()
            out = [{"title": x.get("title", ""), "url": x["url"]} for x in r.json().get("results", []) if x.get("url")]
            if out: return out[:n], "searxng"
            errs.append("searxng: no results")
        except Exception as e: errs.append(f"searxng: {e}")
    # free engines, no key, tried in turn (a busy or blocked one is skipped), then once more after a pause
    import time
    from bs4 import BeautifulSoup
    def page_html(url, params):
        """The page through the real browser when the app has one (Edge sends a genuine browser fingerprint), else plain requests."""
        full = url + "?" + urllib.parse.urlencode(params)
        if not os.environ.get("NB_NO_IMPERSONATE"):          # tier 1: Chrome-like request, no window
            try:
                r = browser_like_get(full, timeout=20)
                if r.status_code == 200 and len(r.text) > 800 and not re.search(r"unusual traffic|captcha|are you a (?:human|robot)|verify you are", r.text[:6000], re.I): return r.text
            except ImportError: pass
            except Exception as e: errs.append(f"chrome-like fetch: {str(e)[:90]}")
        if HTML_FETCH:                                        # tier 2: the real Edge / Chrome
            try:
                h = HTML_FETCH(full)
                if h and len(h) > 800 and not re.search(r"unusual traffic|captcha|are you a (?:human|robot)|verify you are", h[:6000], re.I): return h
            except Exception as e: errs.append(f"browser fetch: {e}")
        return None
    def ddg(lite):
        base = "https://lite.duckduckgo.com/lite/" if lite else "https://html.duckduckgo.com/html/"
        h = page_html(base, {"q": query, "kl": "in-en"})
        out = _parse_ddg(h, n) if h else []
        return out or _ddg(s, base, query, n)
    def bing():
        import xml.etree.ElementTree as ET
        h = page_html("https://www.bing.com/search", {"q": query, "count": 20, "setlang": "en", "cc": "IN", "mkt": "en-IN"})
        out = _parse_bing_html(h, n) if h else []
        if out: return out
        r = s.get("https://www.bing.com/search", params={"format": "rss", "count": 20, "q": query}, timeout=20); r.raise_for_status()
        root = ET.fromstring(r.content); out = []
        for it in root.iter("item"):
            u = _real_url((it.findtext("link") or "").strip())
            if u.startswith("http") and "bing.com" not in u: out.append({"title": (it.findtext("title") or "").strip(), "url": u, "snippet": re.sub(r"<[^>]+>", " ", it.findtext("description") or "").strip()})
        return out[:n]
    def mojeek():
        h = page_html("https://www.mojeek.com/search", {"q": query})
        if h is None:
            r = s.get("https://www.mojeek.com/search", params={"q": query}, timeout=20); r.raise_for_status(); h = r.text
        out = []
        for a in BeautifulSoup(h, "html.parser").select("ul.results-standard a.title, a.ob, h2 a.title"):
            u = a.get("href", ""); li = a.find_parent("li"); sn = li.select_one("p.s") if li else None
            if u.startswith("http") and "mojeek.com" not in u: out.append({"title": a.get_text(" ", strip=True), "url": u, "snippet": sn.get_text(" ", strip=True) if sn else ""})
        return out[:n]
    def yahoo():
        h = page_html("https://search.yahoo.com/search", {"p": query, "n": 20})
        if h is None:
            r = s.get("https://search.yahoo.com/search", params={"p": query, "n": 20}, timeout=20); r.raise_for_status(); h = r.text
        out = []
        for a in BeautifulSoup(h, "html.parser").select("div.algo h3 a, h3.title a, .compTitle a"):
            u = _real_url(a.get("href", ""))
            box = a.find_parent("div", class_=re.compile("algo|dd")); sn = box.select_one(".compText p, p") if box else None
            if u.startswith("http") and "yahoo.com" not in u and "bing.com" not in u: out.append({"title": a.get_text(" ", strip=True), "url": u, "snippet": sn.get_text(" ", strip=True) if sn else ""})
        return out[:n]
    engines = [(k, f) for k, f in (("duckduckgo", lambda: ddg(False)), ("bing", bing), ("mojeek", mojeek), ("duckduckgo_lite", lambda: ddg(True)), ("yahoo", yahoo)) if k not in skip]
    if not engines: raise RuntimeError("No more search engines to try.")
    for rnd in range(2):
        for nm, fn in engines:
            try:
                out = fn()
                if out: return out, nm
                errs.append(f"{nm}: no results (busy?)")
            except Exception as e: errs.append(f"{nm}: {e}")
        if rnd == 0: time.sleep(2.5)
    raise RuntimeError("web search failed (the free search engines may be busy). " + " | ".join(dict.fromkeys(errs)) + "  Try again in a minute, or paste the brochure link / builder project page with --url, or upload the PDF with --pdf.")

def _score(r, name):
    u, t = r["url"].lower(), r.get("title", "").lower(); sc = 0
    if u.split("?")[0].endswith(".pdf"): sc += 6
    if "brochure" in u or "brochure" in t: sc += 3
    sc += sum(1 for tk in tokens(name) if tk in u or tk in t)
    return sc

def pdf_links_from_page(url, name, session=None, max_links=4):
    """The builder's 'brochure' page is usually HTML with a download link: find the PDF links on it."""
    from bs4 import BeautifulSoup
    s = session or _http()
    try:
        r = s.get(url, timeout=15, stream=True)
        if "html" not in r.headers.get("Content-Type", "").lower(): return []
        html = r.raw.read(2_000_000, decode_content=True).decode("utf-8", "ignore")
    except Exception: return []
    found = []
    for a in BeautifulSoup(html, "html.parser").find_all("a", href=True):
        href = urllib.parse.urljoin(url, a["href"])
        if ".pdf" not in href.lower().split("?")[0] + "": continue
        txt = (a.get_text(" ", strip=True) + " " + href).lower()
        sc = (3 if "brochure" in txt else 0) + sum(1 for tk in tokens(name) if tk in txt)
        found.append((sc, href))
    found.sort(key=lambda x: -x[0]); return [h for _, h in found[:max_links]]

def find_candidates(name, city="", limit=6, log=say):
    queries = [f"{name} {city} brochure pdf".strip(), f"{name} {city} floor plan master plan brochure filetype:pdf".strip()]
    seen = OrderedDict(); provider = ""
    for q in queries:
        try: res, provider = search_web(q)
        except RuntimeError as e:
            if not seen: raise
            break
        for r in res: seen.setdefault(r["url"], r)
    ranked = sorted(seen.values(), key=lambda r: -_score(r, name))
    log(f"search ({provider}): {len(ranked)} results")
    cands, s = [], _http()
    for r in ranked[:limit + 4]:
        u = r["url"]
        if u.lower().split("?")[0].endswith(".pdf"): cands.append(u)
        else: cands += pdf_links_from_page(u, name, s)
        if len(cands) >= limit * 2: break
    out = list(OrderedDict.fromkeys(cands))[:limit]
    return out

def download_pdf(url, dest_dir, max_mb=80, session=None):
    s = session or _http(); dest_dir = Path(dest_dir); dest_dir.mkdir(parents=True, exist_ok=True)
    r = s.get(url, timeout=40, stream=True); r.raise_for_status()
    buf = io.BytesIO(); n = 0
    for chunk in r.iter_content(1 << 16):
        buf.write(chunk); n += len(chunk)
        if n > max_mb * 1_000_000: raise RuntimeError(f"larger than {max_mb} MB")
    data = buf.getvalue()
    if not data.startswith(b"%PDF"): raise RuntimeError("not a PDF file")
    f = dest_dir / (hashlib.sha1(url.encode()).hexdigest()[:10] + ".pdf"); f.write_bytes(data); return f

def relevance(pdf_path, name):
    """Share of the building name's words found on the first pages (0..1), so a wrong PDF is not imported."""
    import pdfplumber
    tk = tokens(name)
    if not tk: return 1.0
    try:
        with pdfplumber.open(pdf_path) as pdf:
            txt = " ".join((p.extract_text() or "") for p in pdf.pages[:8]).lower()
    except Exception: return 0.0
    return sum(1 for t in tk if t in txt) / len(tk)

def fetch_best_pdf(name, city="", url=None, cache=None, log=say):
    cache = Path(cache or os.getenv("NB_IMPORT_CACHE") or (ROOT / "output" / ".import_cache"))
    if url and not url.lower().split("?")[0].endswith(".pdf"):
        cands = [url] + pdf_links_from_page(url, name or "brochure", max_links=6)   # a project page: use the PDF links on it
        url_is_page = True
    else:
        cands = [url] if url else find_candidates(name, city, log=log); url_is_page = False
    if not cands: raise RuntimeError("no brochure PDF found. Try a different spelling, add the city, or pass --url / --pdf.")
    best = None; s = _http()
    for u in cands:
        try:
            f = download_pdf(u, cache, session=s)
        except Exception as e:
            log(f"  skip {u[:90]}: {e}"); continue
        rel = 1.0 if (url and not url_is_page) or not name else relevance(f, name)
        log(f"  {u[:90]}  match {rel:.0%}")
        if rel >= 0.6 and (best is None or rel > best[0]): best = (rel, f, u)
        if (url and not url_is_page) or rel == 1.0: break
    if not best: raise RuntimeError("downloaded PDFs did not mention the building name. Check the name, or pass --url / --pdf.")
    return best[1], best[2]

# =========================================================================== reading the PDF
AMEN_WORDS = ("gym", "pool", "club", "court", "track", "garden", "park", "play", "yoga", "library", "lounge", "theatre", "theater", "spa", "jogging", "cycl",
              "skate", "cricket", "tennis", "badminton", "basketball", "squash", "amphitheatre", "party", "banquet", "senior", "pet ", "creche", "meditation",
              "reflexology", "hammock", "butterfly", "steam", "sauna", "jacuzzi", "terrace", "deck", "lawn", "co-working", "coworking", "cafe", "café", "multipurpose",
              "football", "golf", "sports", "fitness", "walking", "plaza", "kids", "children", "pavilion", "barbecue", "bbq", "gazebo", "arena", "studio", "zone", "hall")
CATS = [("Sports", ("court", "cricket", "tennis", "badminton", "basketball", "squash", "skate", "cycl", "jogging", "track", "football", "swim", "pool", "golf", "sports", "arena")),
        ("Wellness", ("gym", "yoga", "meditation", "spa", "steam", "sauna", "jacuzzi", "reflexology", "wellness", "fitness", "walking", "hammock", "butterfly")),
        ("Kids", ("play", "creche", "kids", "children", "child"))]
LOC_CATS = [("Metro", ("metro", "station", "railway", "rail")), ("Malls", ("mall", "market", "plaza", "retail")), ("Schools", ("school", "college", "academy", "university", "institute")),
            ("Hospitals", ("hospital", "clinic", "medical", "nursing")), ("Highways", ("highway", "expressway", "road", "bridge", "nh ", "link")), ("Airport", ("airport",))]
BAD_AMEN = ("rera", "price", "call", "visit", "sq ", "sqft", "rs.", "₹", "disclaimer", "terms", "www", "@")

def cat_of(text, table, default):
    t = text.lower()
    for c, ws in table:
        if any(w in t for w in ws): return c
    return default

def _norm_ws(t): return re.sub(r"[ \t]+", " ", t or "")

class Pdf:
    """Page text, per-page pictures and cached page renders."""
    def __init__(self, path, dpi=140):
        import pdfplumber
        self.path = str(path); self.dpi = dpi; self.pl = pdfplumber.open(self.path); self.n = len(self.pl.pages)
        self.text = [_norm_ws(p.extract_text() or "") for p in self.pl.pages]
        self._render = {}; self._tmp = tempfile.mkdtemp(prefix="bimp_")
    def close(self):
        self.pl.close(); shutil.rmtree(self._tmp, ignore_errors=True)
        if hasattr(self, "_pdfium"): self._pdfium.close()
    def render(self, i):
        from PIL import Image
        if i not in self._render:
            try:   # pypdfium2 ships with pdfplumber and needs nothing installed (works in the Windows app)
                import pypdfium2 as pdfium
                if not hasattr(self, "_pdfium"): self._pdfium = pdfium.PdfDocument(self.path)
                self._render[i] = self._pdfium[i].render(scale=self.dpi / 72).to_pil().convert("RGB")
            except ImportError:
                base = Path(self._tmp) / f"p{i}"
                subprocess.run(["pdftoppm", "-r", str(self.dpi), "-f", str(i + 1), "-l", str(i + 1), "-png", "-singlefile", self.path, str(base)], check=True, capture_output=True)
                self._render[i] = Image.open(str(base) + ".png").convert("RGB")
        return self._render[i]
    def pictures(self, i):
        """[(area share of the page, PIL image)] for embedded pictures on page i, largest first."""
        page = self.pl.pages[i]; pw, ph = page.width, page.height; out = []
        try: imgs = page.images
        except Exception: imgs = []
        r = self.render(i); sx, sy = r.width / pw, r.height / ph
        for im in imgs:
            x0, x1, top, bot = max(0, im["x0"]), min(pw, im["x1"]), max(0, im["top"]), min(ph, im["bottom"])
            if x1 - x0 < 30 or bot - top < 30: continue
            share = ((x1 - x0) * (bot - top)) / (pw * ph)
            if share < 0.03: continue
            out.append((share, r.crop((int(x0 * sx), int(top * sy), int(x1 * sx), int(bot * sy)))))
        return sorted(out, key=lambda x: -x[0])

def trim(img, pad=10):
    from PIL import Image, ImageChops
    bg = Image.new("RGB", img.size, (255, 255, 255)); bb = ImageChops.difference(img, bg).convert("L").point(lambda v: 255 if v > 18 else 0).getbbox()
    if not bb: return img
    return img.crop((max(0, bb[0] - pad), max(0, bb[1] - pad), min(img.width, bb[2] + pad), min(img.height, bb[3] + pad)))

def looks_like_plan(img):
    """Floor plans are mostly white or pale with little colour; photos are not."""
    from PIL import Image
    t = img.copy(); t.thumbnail((120, 120)); px = list(t.convert("HSV").getdata())
    if not px: return False
    sat = sum(p[1] for p in px) / len(px) / 255; white = sum(1 for p in px if p[2] > 215 and p[1] < 40) / len(px)
    return sat < 0.22 and white > 0.40

def ahash(img):
    t = img.convert("L").resize((8, 8)); px = list(t.getdata()); m = sum(px) / 64; return sum(1 << i for i, v in enumerate(px) if v > m)
def same(a, b): return bin(a ^ b).count("1") <= 5

def parse_bhk(label):
    m = re.search(r"(\d(?:\.\d)?)", label); return float(m.group(1)) if m else 0
def bhk_label(b): return f"{int(b)} BHK" if float(b).is_integer() else f"{b} BHK"

AREA = r"(\d{3,4}(?:\.\d+)?)\s*(?:sq\.?\s*ft\.?|sqft|sft|sq\.?\s*feet)"
def find_configs(pdf):
    """{bhk: {"areas": [..], "pages": {page}}} from the whole brochure."""
    cfg = {}
    for pi, txt in enumerate(pdf.text):
        flat = txt.replace("\n", " ")
        bhks = []
        for m in re.finditer(r"(?<![\d.])(\d(?:\.\d)?)\s*(?:-|\s)?\s*(?:BHK|B\.H\.K|BR\b)", flat, re.I):
            b = float(m.group(1))
            if not (1 <= b <= 6): continue
            bhks.append(b); c = cfg.setdefault(b, {"areas": [], "pages": set(), "mentions": 0}); c["pages"].add(pi); c["mentions"] += 1
            ctx = flat[max(0, m.start() - 40): m.end() + 170]
            for a in re.finditer(AREA, ctx, re.I):
                v = float(a.group(1))
                if 250 <= v <= 9000: c["areas"].append(v)
        uniq = sorted(set(bhks))
        if len(uniq) == 1:   # one type on the page: "Carpet area 641.72" further away still belongs to it
            for a in re.finditer(r"carpet\s*area[^\d]{0,25}(\d{3,4}(?:\.\d+)?)", flat, re.I):
                v = float(a.group(1))
                if 250 <= v <= 9000: cfg[uniq[0]]["areas"].append(v)
    return {b: c for b, c in cfg.items() if c["areas"] or c["mentions"] >= 2}

def find_amenities(pdf, limit=24):
    pages = [i for i, t in enumerate(pdf.text) if re.search(r"amenit|lifestyle|facilit|club\s*house|clubhouse", t, re.I)]
    chunks = []
    for i in (pages or range(pdf.n)):
        chunks.append(pdf.text[i])
    seen, out = set(), []
    for chunk in chunks:
        for line in re.split(r"[\n•●▪■◆✓✔➢►▶|]+", chunk):
            for part in re.split(r",|;| & (?=[A-Z])", line):
                a = re.sub(r"^[\s\-–—*·.\d)]+", "", part).strip(" .:")
                if not (3 <= len(a) <= 42) or sum(ch.isdigit() for ch in a) > 3: continue
                al = a.lower()
                if any(b in al for b in BAD_AMEN) or not any(w in al for w in AMEN_WORDS): continue
                if al in seen: continue
                seen.add(al); out.append((a[:1].upper() + a[1:], cat_of(a, CATS, "Community")))
                if len(out) >= limit: return out
    return out

def find_locations(pdf, limit=30):
    out, seen = [], set()
    pat1 = re.compile(r"(?P<n>[A-Za-z][A-Za-z0-9&'.,/() \-]{2,55}?)\s*[:\-–—|]?\s*(?P<v>\d{1,2}(?:\.\d+)?)\s*(?P<u>mins?|minutes?|kms?|kilomet\w+)\b", re.I)
    pat2 = re.compile(r"(?P<v>\d{1,2}(?:\.\d+)?)\s*(?P<u>mins?|minutes?|kms?)\s*(?:to|from|drive to|away from)?\s+(?P<n>[A-Z][A-Za-z0-9&'.,/() \-]{2,50})", re.I)
    for txt in pdf.text:
        for line in txt.split("\n"):
            for pat in (pat1, pat2):
                for m in pat.finditer(line):
                    n = re.sub(r"\s+", " ", m.group("n")).strip(" -–—:|,.()")
                    n = re.sub(r"^(?:and|to|from|at|drive|approx\.?|approximately)\s+", "", n, flags=re.I)
                    if len(n) < 3 or not re.search(r"[A-Za-z]{3}", n) or n.lower() in seen: continue
                    if re.search(r"carpet|sq|floor|bhk|booking|possession|price|per month", n, re.I): continue
                    u = m.group("u").lower(); v = m.group("v")
                    t = f"{float(v):g} min" if u.startswith("min") else f"{float(v):g} km"
                    seen.add(n.lower()); out.append((cat_of(n, LOC_CATS, "Nearby"), n[:60], t))
                    if len(out) >= limit: return out
    return out

def find_highlights(pdf):
    full = "\n".join(pdf.text); out = []
    def add(v, label):
        if len(out) < 7 and not any(l == label for _, l in out): out.append((v, label))
    m = re.search(r"(\d+(?:\.\d+)?)\s*[- ]?\s*acres?\b", full, re.I)
    if m and float(m.group(1)) >= 1: add(f"{float(m.group(1)):g}", "acres of land")
    m = re.search(r"(\d+)\s*(?:towers?|buildings?|wings?)\b", full, re.I)
    if m and 1 <= int(m.group(1)) <= 200: add(m.group(1), "towers")
    m = re.search(r"(\d[\d,]{1,6})\+?\s*(?:apartments?|homes|residences|units|flats|families)\b", full, re.I)
    if m: add(m.group(1), "homes in the project")
    m = re.search(r"(\d{2,3})\s*%\s*(?:open|green|landscap)", full, re.I)
    if m: add(m.group(1) + "%", "open space")
    m = re.search(r"(?:G\s*\+\s*|up to\s+)(\d{1,2})\s*(?:floors?|storeys?|stories)?", full, re.I)
    if m and 5 <= int(m.group(1)) <= 90: add(f"G+{m.group(1)}", "floors")
    m = re.search(r"(\d{2,3})\+?\s*(?:amenities|facilities)\b", full, re.I)
    if m: add(m.group(1) + "+", "amenities")
    return out

def find_text_facts(pdf, name):
    full = "\n".join(pdf.text[:6]); facts = {}
    m = re.search(r"\b(P\d{11})\b", "\n".join(pdf.text))
    if m: facts["rera"] = m.group(1)
    m = re.search(r"(?:developed by|developer|builder|a project by|presented by|brought to you by)\s*[:\-]?\s*([A-Z][A-Za-z&.\- ]{2,40})", full)
    if m: facts["developer"] = m.group(1).strip(" .-")
    m = re.search(r"(?:address|located (?:at|in|on)|site address)\s*[:\-]?\s*([^\n]{12,130})", full, re.I)
    if m: facts["address"] = m.group(1).strip(" .")
    tk = tokens(name); best = ""
    for para in re.split(r"\n\s*\n|(?<=\.)\s*\n(?=[A-Z])", "\n".join(pdf.text[:5])):
        p = re.sub(r"\s*\n\s*", " ", para).strip()
        if 180 <= len(p) <= 700 and (not tk or any(t in p.lower() for t in tk)) and len(p) > len(best) and p.count(".") >= 2: best = p
    if best: facts["about"] = best
    return facts

def find_title(pdf):
    """Largest text on the first page, when the user did not give a name."""
    try:
        chars = pdf.pl.pages[0].chars; size = max((c["size"] for c in chars), default=0)
        t = "".join(c["text"] for c in chars if c["size"] >= size * 0.97).strip()
        return re.sub(r"\s+", " ", t)[:60]
    except Exception: return ""

def plan_pages(pdf):
    """Pages that show floor plans, with the BHK types each one covers."""
    out = []
    for i, txt in enumerate(pdf.text):
        flat = txt.replace("\n", " ")
        if not re.search(r"floor\s*plans?|unit\s*plans?|typical\s*plans?|apartment\s*plans?|flat\s*plans?|unit\s*layouts?|carpet\s*area", flat, re.I): continue
        bhks = sorted({float(m.group(1)) for m in re.finditer(r"(?<![\d.])(\d(?:\.\d)?)\s*(?:-|\s)?\s*(?:BHK|BR\b)", flat, re.I) if 1 <= float(m.group(1)) <= 6})
        if bhks: out.append((i, bhks))
    return out

def pick_plan_image(pdf, i):
    pics = pdf.pictures(i)
    for share, img in pics:
        if share >= 0.08 and looks_like_plan(img): return img, f"page {i + 1}, embedded drawing"
    big = [im for sh, im in pics if sh >= 0.25]
    r = pdf.render(i)
    if not pics or not big:
        return trim(r), f"page {i + 1}, page picture (the drawing is vector art)"
    return big[0], f"page {i + 1}, largest picture"

# =========================================================================== extract
def extract(pdf_path, name="", only="all", log=say):
    pdf = Pdf(pdf_path); R = []   # report rows: (field, value, where/confidence)
    data = {"society": {}, "highlights": [], "amenities": [], "location": [], "plans": [], "images": {}, "report": R}
    try:
        if not name: name = find_title(pdf)
        data["society"]["name"] = name; R.append(("name", name, "from the name you gave" if name else "NOT FOUND"))
        used = []
        def keep(slot, img, where, kind="photo"):
            h = ahash(img)
            if any(same(h, u) for u in used) and slot not in ("cover", "society"): return False
            used.append(h); data["images"][slot] = (img, kind); R.append((f"image: {slot}", f"{img.width}x{img.height}", where)); return True
        # ---- floor plans and the masterplan (always)
        cfg = find_configs(pdf)
        for b in sorted(cfg):
            c = cfg[b]; ar = c["areas"]
            data["plans"].append({"type": bhk_label(b), "bhk": b, "carpet": (f"{int(min(ar))}-{int(max(ar))}" if ar and min(ar) != max(ar) else (f"{int(ar[0])}" if ar else "")), "image": None})
            R.append((f"layout {bhk_label(b)}", (f"carpet {data['plans'][-1]['carpet']} sq ft" if ar else "no carpet area found"), f"pages {', '.join(str(p + 1) for p in sorted(c['pages']))}"))
        pp = plan_pages(pdf); assigned = set()
        for i, bhks in pp:
            if i in assigned: continue
            img, where = pick_plan_image(pdf, i)
            types = [p for p in data["plans"] if p["bhk"] in bhks and p["image"] is None]
            if not types and bhks:
                data["plans"].append({"type": bhk_label(bhks[0]), "bhk": bhks[0], "carpet": "", "image": None}); types = [data["plans"][-1]]
            for p in types[:1] if len(bhks) == 1 else types:
                p["image"] = img; p["where"] = where; R.append((f"floor plan {p['type']}", f"{img.width}x{img.height}", where))
            assigned.add(i)
        for p in data["plans"]:
            if p["image"] is None: R.append((f"floor plan {p['type']}", "NOT FOUND", "add the picture by hand"))
        mp_page = next((i for i, t in enumerate(pdf.text) if re.search(r"master\s*plan|site\s*plan|layout\s*plan|project\s*layout", t, re.I) and not re.search(r"floor\s*plans?", t, re.I)), None)
        if mp_page is not None:
            img, where = pick_plan_image(pdf, mp_page)
            if not looks_like_plan(img):
                pics = pdf.pictures(mp_page)
                if pics: img, where = pics[0][1], f"page {mp_page + 1}, largest picture"
            keep("masterplan", img, where, "plan")
        else: R.append(("image: masterplan", "NOT FOUND", "no page mentions master plan or site plan"))
        if only == "plans":
            return data
        # ---- the rest: text and photos
        facts = find_text_facts(pdf, name); data["facts"] = facts
        for k in ("developer", "address", "about", "rera"):
            R.append((k, (facts.get(k, "")[:90] or "NOT FOUND"), "found in the text" if k in facts else "fill in by hand"))
        data["highlights"] = find_highlights(pdf); R.append(("highlights", ", ".join(f"{v} {l}" for v, l in data["highlights"]) or "NOT FOUND", "from the text"))
        data["amenities"] = find_amenities(pdf); R.append(("amenities", f"{len(data['amenities'])} found", "amenities pages"))
        data["location"] = find_locations(pdf); R.append(("connectivity", f"{len(data['location'])} places with distance/time", "location pages"))
        # photos: cover and society from the first pages, amenity photos from amenity pages
        early = []
        for i in range(min(pdf.n, 4)):
            for share, img in pdf.pictures(i):
                if share >= 0.12 and not looks_like_plan(img): early.append((share, i, img))
        early.sort(key=lambda x: -x[0])
        if early: keep("cover", early[0][2], f"page {early[0][1] + 1}, largest photo")
        elif pdf.n: keep("cover", pdf.render(0), "page 1 picture")
        soc = next(((sh, i, im) for sh, i, im in early[1:] if not same(ahash(im), ahash(early[0][2]))), None)
        if soc: keep("society", soc[2], f"page {soc[1] + 1}, second photo")
        am_pages = [i for i, t in enumerate(pdf.text) if re.search(r"amenit|lifestyle|club\s*house|facilit", t, re.I)]
        ph = []
        for i in am_pages:
            for share, img in pdf.pictures(i):
                if share >= 0.04 and not looks_like_plan(img): ph.append((share, i, img))
        ph.sort(key=lambda x: -x[0]); n = 0
        for share, i, img in ph:
            if n >= 3: break
            if keep(f"amenity_{n + 1}", img, f"page {i + 1}", "photo"): n += 1
        loc_pages = [i for i, t in enumerate(pdf.text) if re.search(r"location|connectivity|neighbourhood|neighborhood", t, re.I)]
        for i in loc_pages:
            pics = [p for p in pdf.pictures(i) if p[0] >= 0.06]
            if pics and keep("connectivity", pics[0][1], f"page {i + 1}", "photo"): break
        return data
    finally:
        pdf.close()

# =========================================================================== workbook
HEADS = {"society": ["key", "value", "what to enter"], "units": ["unit_id", "tower", "floor", "bhk", "floor_plan_type", "area_sqft", "facing", "parking", "price_lac", "status"],
         "floor_plans": ["floor_plan_type", "bhk", "carpet_sqft", "builtup_sqft", "vastu"], "amenities": ["name", "category"], "location": ["category", "name", "time"],
         "highlights": ["value", "label"], "nearby": ["name", "locality", "count_2bhk", "from_2bhk_lac", "count_3bhk", "from_3bhk_lac", "count_4bhk", "from_4bhk_lac"],
         "images": ["slot", "what to put", "page", "link_or_file"]}

def save_images(data, out_dir):
    """Writes the pictures and returns {slot: relative file name}."""
    img_dir = Path(out_dir) / "images"; img_dir.mkdir(parents=True, exist_ok=True); files = {}
    def put(slot, img, kind):
        im = img.convert("RGB"); im.thumbnail((2200, 2200))
        if kind == "photo": f = f"{slot}.jpg"; im.save(img_dir / f, quality=88)
        else: f = f"{slot}.png"; im.save(img_dir / f, optimize=True)
        files[slot] = "images/" + f
    for slot, (img, kind) in data["images"].items(): put(slot, img, kind)
    for p in data["plans"]:
        if p["image"] is not None: put(f"{slug(p['type'])}_layout", p["image"], "plan")
    return files

def write_workbook(data, files, out_xlsx, only="all"):
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook(); wb.remove(wb.active); red = PatternFill("solid", fgColor="FD3752")
    def sheet(name, rows):
        ws = wb.create_sheet(name); ws.append(HEADS[name]); ws.freeze_panes = "A2"
        for i, h in enumerate(HEADS[name], 1):
            c = ws.cell(1, i); c.font = Font(bold=True, color="FFFFFF"); c.fill = red; ws.column_dimensions[c.column_letter].width = 22 if i < 3 else 40
        for r in rows: ws.append(list(r))
        return ws
    soc = data["society"]; f = data.get("facts", {})
    rows = [("name", soc.get("name", ""), "Society name"), ("locality", "", "FILL IN: e.g. Thane West"), ("city", "", "FILL IN"),
            ("developer", f.get("developer", ""), "Builder"), ("tagline", "", "FILL IN: short line on the society photo"),
            ("about_society", f.get("about", ""), "2-4 sentences"), ("address", f.get("address", ""), ""), ("rera", f.get("rera", ""), "RERA number"),
            ("floors", next((v for v, l in data["highlights"] if l == "floors"), ""), ""), ("amenities_count", next((v for v, l in data["highlights"] if l == "amenities"), ""), ""), ("qr_url", "", "optional")]
    sheet("society", rows)
    sheet("units", [])
    sheet("floor_plans", [(p["type"], int(p["bhk"]) if float(p["bhk"]).is_integer() else p["bhk"], p["carpet"], "", "") for p in data["plans"]])
    sheet("amenities", [(a, c) for a, c in data["amenities"]])
    sheet("location", list(data["location"]))
    sheet("highlights", [(v, l) for v, l in data["highlights"]])
    sheet("nearby", [])
    sheet("images", [(slot, "", "", rel) for slot, rel in files.items()])
    ws = wb.create_sheet("import_report"); ws.append(["field", "value", "where / status"])
    for c in ws[1]: c.font = Font(bold=True)
    for r in data["report"]: ws.append(list(r))
    ws.column_dimensions["A"].width = 26; ws.column_dimensions["B"].width = 60; ws.column_dimensions["C"].width = 44
    out_xlsx = Path(out_xlsx); out_xlsx.parent.mkdir(parents=True, exist_ok=True); wb.save(out_xlsx); return out_xlsx

def merge_into(data, files, src_xlsx, out_dir):
    """Partial import: floor plans, their carpet areas and the masterplan go into the team's own workbook.
    Units, prices, amenities and everything else stay as they are. The original file is not touched."""
    import openpyxl
    src = Path(src_xlsx); out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.load_workbook(src); base_imgs = out_dir / "images"
    if (src.parent / "images").is_dir() and not base_imgs.exists(): shutil.copytree(src.parent / "images", base_imgs)   # keep the team's own pictures
    base_imgs.mkdir(exist_ok=True)
    def rows(name):
        if name not in wb.sheetnames: return [], {}
        ws = wb[name]; head = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]; return list(ws.iter_rows(min_row=2, values_only=True)), {h: i for i, h in enumerate(head)}
    # types the team already has (from units and floor_plans)
    ur, ui = rows("units"); types = OrderedDict()
    for r in ur:
        t = r[ui["floor_plan_type"]] if "floor_plan_type" in ui else None
        b = r[ui["bhk"]] if "bhk" in ui else None
        if t: types.setdefault(str(t), parse_bhk(str(b if b not in (None, "") else t)))
    fr, fi = rows("floor_plans")
    for r in fr:
        t = r[fi["floor_plan_type"]] if "floor_plan_type" in fi else None
        if t: types.setdefault(str(t), parse_bhk(str(r[fi["bhk"]]) if "bhk" in fi and r[fi["bhk"]] not in (None, "") else str(t)))
    if "floor_plans" not in wb.sheetnames:
        ws = wb.create_sheet("floor_plans"); ws.append(HEADS["floor_plans"]); fi = {h: i for i, h in enumerate(HEADS["floor_plans"])}
    ws = wb["floor_plans"]; head = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    col = {h: i + 1 for i, h in enumerate(head)}
    for h in ("floor_plan_type", "bhk", "carpet_sqft"):
        if h not in col: ws.cell(1, len(col) + 1, h); col[h] = len(col) + 1
    row_of = {str(ws.cell(r, col["floor_plan_type"]).value): r for r in range(2, ws.max_row + 1) if ws.cell(r, col["floor_plan_type"]).value}
    if "images" not in wb.sheetnames:
        wi = wb.create_sheet("images"); wi.append(HEADS["images"])
    wi = wb["images"]; ih = [str(c.value).strip() if c.value is not None else "" for c in wi[1]]
    ic = {h: i + 1 for i, h in enumerate(ih)}
    for h in ("slot", "link_or_file"):
        if h not in ic: wi.cell(1, len(ic) + 1, h); ic[h] = len(ic) + 1
    islot = {str(wi.cell(r, ic["slot"]).value): r for r in range(2, wi.max_row + 1) if wi.cell(r, ic["slot"]).value}
    changes = []
    def set_image(slot, rel):
        if slot in islot and wi.cell(islot[slot], ic["link_or_file"]).value: changes.append(f"kept your picture for {slot}"); return
        shutil.copy(Path(files_root) / rel, base_imgs / Path(rel).name)
        r = islot.get(slot) or (wi.max_row + 1); wi.cell(r, ic["slot"], slot); wi.cell(r, ic["link_or_file"], "images/" + Path(rel).name); islot[slot] = r
        changes.append(f"{slot}: {Path(rel).name}")
    files_root = out_dir / "_import_tmp"
    # the importer wrote its pictures to files_root: re-save from data
    save_images(data, files_root)
    for p in data["plans"]:
        targets = [t for t, b in types.items() if abs(b - p["bhk"]) < 0.01] or [p["type"]]
        for t in targets:
            if t not in row_of:
                r = ws.max_row + 1; ws.cell(r, col["floor_plan_type"], t); ws.cell(r, col["bhk"], int(p["bhk"]) if float(p["bhk"]).is_integer() else p["bhk"]); row_of[t] = r; changes.append(f"added layout type {t}")
            cell = ws.cell(row_of[t], col["carpet_sqft"])
            if not cell.value and p["carpet"]: cell.value = p["carpet"]; changes.append(f"{t}: carpet area {p['carpet']}")
            if p["image"] is not None: set_image(f"{slug(t)}_layout", f"images/{slug(p['type'])}_layout.png")
    if "masterplan" in data["images"]: set_image("masterplan", "images/masterplan.png")
    shutil.rmtree(files_root, ignore_errors=True)
    out = out_dir / (src.stem + "_imported.xlsx"); wb.save(out); return out, changes

# =========================================================================== driver
def run(name="", city="", pdf=None, url=None, only="all", into=None, out=None, log=say):
    if pdf: pdf_path, src = Path(pdf), str(pdf)
    else: pdf_path, src = fetch_best_pdf(name, city, url=url, log=log)
    log(f"reading {pdf_path.name} ...")
    data = extract(pdf_path, name, only, log)
    nm = data["society"].get("name") or name or Path(pdf_path).stem
    out_dir = Path(out) if out else (Path(into).resolve().parent / "import" if into else ROOT / "imports" / slug(nm))
    out_dir.mkdir(parents=True, exist_ok=True); shutil.copy(pdf_path, out_dir / "source.pdf")
    if into:
        files_root_tmp = out_dir
        xlsx, changes = merge_into(data, {}, into, out_dir)
        for c in changes: log("  " + c)
    else:
        files = save_images(data, out_dir); xlsx = write_workbook(data, files, out_dir / (slug(nm) + ".xlsx"), only)
    rep = out_dir / "import_report.txt"
    rep.write_text("Imported from: " + src + "\n\n" + "\n".join(f"{a:28} {b}   [{c}]" for a, b, c in data["report"]), encoding="utf-8")
    missing = [a for a, b, c in data["report"] if "NOT FOUND" in str(b) or "NOT FOUND" in str(c)]
    log(f"\nwrote {xlsx}"); log(f"report: {rep}")
    if missing: log("still to fill in by hand: " + ", ".join(missing))
    return xlsx, data, out_dir

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Import a builder brochure PDF (search by name, link or file).")
    ap.add_argument("--name", default="", help="building / society name (used to search and to check the PDF is the right one)")
    ap.add_argument("--city", default="")
    ap.add_argument("--pdf", help="a brochure PDF on this computer")
    ap.add_argument("--url", help="link to a brochure PDF, or to the builder's project page that has a brochure download link")
    ap.add_argument("--search-only", action="store_true", help="only list the brochure PDFs the search finds")
    ap.add_argument("--only", choices=["all", "plans"], default="all", help="plans = floor plans, carpet areas and masterplan only")
    ap.add_argument("--into", help="existing workbook to add the floor plans to (partial import); a copy is written")
    ap.add_argument("--out", help="folder for the result (default imports/<name>)")
    ap.add_argument("--build", action="store_true", help="also build the brochure PDF")
    ap.add_argument("--style", default="signature")
    a = ap.parse_args()
    if not (a.name or a.pdf): ap.error("give --name (to search) or --pdf")
    if a.search_only:
        for u in find_candidates(a.name, a.city): print(u)
        sys.exit(0)
    xlsx, data, out_dir = run(a.name, a.city, a.pdf, a.url, "plans" if a.into else a.only, a.into, a.out)
    if a.build:
        sys.path.insert(0, str(HERE)); import build as B
        B.build(xlsx, str(ROOT / "output" / (slug(data["society"].get("name") or a.name) + "_" + a.style)), a.style)
