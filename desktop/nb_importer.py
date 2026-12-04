"""NoBroker Brochure Importer: the Windows app.

Finds a builder brochure PDF on the web (or takes a link or a PDF file), reads it, and gives back ONE .zip with
the brochure Excel + pictures. Upload that .zip on the brochure website (Vercel) to finish and download the PDF.

Runs as a small local server and opens in the default browser. Nothing leaves the computer except the web search
and the brochure download. Settings (search API keys, website address) are saved per user.

  python desktop/nb_importer.py          (development)
  NoBrokerImporter.exe                   (built by .github/workflows/windows-app.yml with PyInstaller)
"""
import urllib.parse, json, os, queue, re, shutil, socket, sys, threading, time, traceback, uuid, webbrowser, zipfile
from datetime import datetime
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE = Path(sys._MEIPASS)                      # files bundled into the exe
else:
    BASE = Path(__file__).resolve().parent
    sys.path.insert(0, str(BASE.parent / "brochure")); sys.path.insert(0, str(BASE.parent))   # import_builder, pdf_extractor
STATIC = BASE / "static"
WEB = BASE / "web" if (BASE / "web").is_dir() else BASE.parent / "web"   # the Brochure Studio (same as the website and the Android app)

from flask import Flask, request, redirect, url_for, send_file, abort, render_template_string  # noqa: E402
# Windows: the exe has no console of its own, so every helper program it starts (Java, the browser driver, ...) would open
# and close a black console window. Start all of them without one.
if sys.platform == "win32":
    import subprocess as _sp
    _popen_init = _sp.Popen.__init__
    def _popen_hidden(self, *a, **kw):
        kw["creationflags"] = kw.get("creationflags", 0) | 0x08000000   # CREATE_NO_WINDOW (GUI programs are not affected)
        _popen_init(self, *a, **kw)
    _sp.Popen.__init__ = _popen_hidden

import import_builder as IB                                                                      # noqa: E402

APP_NAME = "NoBroker Brochure Importer"
VERSION = "1.0.0"
WINDOW_ERROR = ""

# ------------------------------------------------------------------ where things are saved
def _appdata():
    if os.getenv("APPDATA"): root = os.environ["APPDATA"]                                   # Windows
    elif sys.platform == "darwin": root = str(Path.home() / "Library" / "Application Support")  # macOS
    else: root = str(Path.home() / ".config")
    d = Path(root) / APP_NAME; d.mkdir(parents=True, exist_ok=True); return d

def _documents():
    d = Path.home() / "Documents"
    d = (d if d.exists() else Path.home()) / "NoBroker Imports"; d.mkdir(parents=True, exist_ok=True); return d

SETTINGS_FILE = _appdata() / "settings.json"
OUT = _documents()
os.environ.setdefault("NB_IMPORT_CACHE", str(_appdata() / "cache"))

KEYS = [  # (setting, label, help, secret)
    ("website_url", "Brochure website", "Where the team finishes brochures, e.g. your Vercel address.", False),
    ("SERPER_API_KEY", "Serper API key", "Optional. Google results through serper.dev (2,500 free searches).", True),
    ("GOOGLE_API_KEY", "Google API key", "Optional. Google Programmable Search; needs the search engine ID below.", True),
    ("GOOGLE_CX", "Google search engine ID", "Optional. The cx value of your Programmable Search Engine.", False),
    ("BRAVE_API_KEY", "Brave Search API key", "Optional. brave.com/search/api.", True),
    ("SEARXNG_URL", "SearXNG address", "Optional. Your own free search server, e.g. http://localhost:8888.", False),
    ("GEMINI_API_KEY", "AI reading: Google Gemini key (free tier)", "Optional. Lets an AI model read brochure PDFs (text and page pictures). Free key: aistudio.google.com/apikey.", True),
    ("ANTHROPIC_API_KEY", "AI reading: Claude key", "Optional. Most accurate. console.anthropic.com (paid, a few cents per brochure).", True),
    ("OPENAI_API_KEY", "AI reading: other service key", "Optional. Any OpenAI-compatible service (Groq, OpenRouter, ...). Leave empty for a local one.", True),
    ("OPENAI_BASE_URL", "AI reading: other service address", "Optional, e.g. https://api.groq.com/openai/v1 or http://localhost:11434/v1 (Ollama).", False),
    ("OPENAI_MODEL", "AI reading: other service model", "Optional. A model that can see pictures, e.g. llama-3.2-90b-vision-preview.", False),
    ("AI_PROVIDER", "AI reading: which one", "Optional: anthropic, gemini or openai. Empty = the first key that is filled in.", False),
    ("AI_MODEL", "AI reading: model name", "Optional. Empty = Claude Sonnet / Gemini 2.5 Flash.", False),
    ("AI_READER", "AI reading: reader version", "v1 (previous) or v2 (real-estate reader). desktop/ai_eval.py picks the better one.", False),
]
DEFAULTS = {"website_url": "https://nobroker-brochure.pages.dev"}

def load_settings():
    try: s = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception: s = {}
    return {**DEFAULTS, **s}

def apply_settings(s):
    for k, *_ in KEYS:
        if k.isupper():
            if s.get(k): os.environ[k] = s[k]
            else: os.environ.pop(k, None)

def save_settings(s):
    SETTINGS_FILE.write_text(json.dumps(s, indent=1), encoding="utf-8"); apply_settings(s)

# ------------------------------------------------------------------ jobs
JOBS = {}   # id -> {"state", "log", "dir", "zip", "name", "error"}

def slugify(t): return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:50] or "society"

def make_zip(out_dir, xlsx):
    z = out_dir / (Path(xlsx).stem + "_import.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
        f.write(xlsx, Path(xlsx).name)
        img = out_dir / "images"
        if img.is_dir():
            for p in sorted(img.iterdir()):
                if p.is_file(): f.write(p, "images/" + p.name)
        if (out_dir / "import_report.txt").exists(): f.write(out_dir / "import_report.txt", "import_report.txt")
    return z

def run_job(jid, kw):
    J = JOBS[jid]; J["log"] = []
    log = lambda m: J["log"].append(str(m))
    try:
        apply_settings(load_settings())
        xlsx, data, out_dir = IB.run(log=log, **kw)
        J.update(state="done", dir=str(out_dir), xlsx=str(xlsx), zip=str(make_zip(out_dir, xlsx)), report=data["report"],
                 name=data["society"].get("name") or kw.get("name") or "Imported society")
    except Exception as e:
        J.update(state="error", error=str(e)); log(traceback.format_exc(limit=2))

def start_job(kw, label):
    jid = uuid.uuid4().hex[:10]
    out = OUT / f"{datetime.now():%Y-%m-%d %H%M} {slugify(label)}"
    kw = {**kw, "out": str(out)}
    JOBS[jid] = {"state": "running", "log": [], "label": label, "started": time.time()}
    threading.Thread(target=run_job, args=(jid, kw), daemon=True).start()
    return jid

# ------------------------------------------------------------------ pages
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 300 * 1024 * 1024
UPLOADS = _appdata() / "uploads"; UPLOADS.mkdir(exist_ok=True)

CSS = """
@font-face{font-family:B;src:url(/static/Bricolage-var.woff2) format("woff2");font-weight:200 800}
@font-face{font-family:S;src:url(/static/SourceSans3-var.woff2) format("woff2");font-weight:200 900}
:root{--paper:#FFFAF5;--ink:#1B1B1B;--red:#FD3753;--grey:#F2F2F2;--teal:#009587;--muted:#575757}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font:500 17px/1.5 B,system-ui,sans-serif}
nav{display:flex;align-items:center;gap:18px;padding:16px 32px;border-bottom:2px solid var(--ink)}
nav img{height:26px}nav b{font:800 15px/1 B;text-transform:uppercase;letter-spacing:.02em}nav .sp{flex:1}
nav a{font:800 14px/1 B;text-transform:uppercase;color:var(--ink);text-decoration:none;border:2px solid var(--ink);border-radius:999px;padding:9px 16px}
nav a.on,nav a:hover{background:var(--ink);color:var(--paper)}
.hero{background:var(--red);border-bottom:2px solid var(--ink);padding:36px 32px 30px}
.hero h1{margin:0;font:800 clamp(34px,5vw,58px)/.95 B;text-transform:uppercase;letter-spacing:-.02em}
.hero p{margin:12px 0 0;max-width:760px;font-size:18px}
main{max-width:1060px;margin:0 auto;padding:28px 32px 60px}
.grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px}
.card{border:2px solid var(--ink);border-radius:20px;padding:22px;background:var(--grey)}
.card.red{background:var(--red)}.card.pap{background:var(--paper)}
.num{font:800 18px/1 B;display:inline-block;border:2px solid var(--ink);border-radius:999px;padding:5px 12px;margin-bottom:12px}
h2{margin:0 0 8px;font:800 28px/1 B;text-transform:uppercase;letter-spacing:-.01em}
h3{margin:26px 0 10px;font:800 20px/1 B;text-transform:uppercase}
.lead{margin:0 0 14px;color:var(--muted);font-size:15.5px}.card.red .lead{color:var(--ink)}
label{display:block;font:700 13px/1.2 B;text-transform:uppercase;letter-spacing:.03em;margin:12px 0 6px}
input[type=text],input[type=password],input[type=url]{width:100%;border:2px solid var(--ink);border-radius:12px;padding:11px 12px;font:500 16px/1.3 B;background:var(--paper)}
input[type=file]{width:100%;font:500 14px B}
.pill{display:inline-flex;align-items:center;justify-content:center;border:2px solid var(--ink);border-radius:999px;padding:14px 24px;font:800 15px/1 B;text-transform:uppercase;background:var(--ink);color:var(--paper);cursor:pointer;text-decoration:none}
.pill:hover{background:var(--red);color:var(--ink)}.pill.sec{background:transparent;color:var(--ink)}.pill.sec:hover{background:var(--ink);color:var(--paper)}
.full{width:100%;margin-top:16px}.row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.opt{display:flex;gap:10px;align-items:flex-start;margin:10px 0;font-size:15px;text-transform:none;letter-spacing:0;font-weight:600}
.opt input{margin-top:4px;width:18px;height:18px;accent-color:var(--ink)}
.note{margin-top:22px;border:2px solid var(--ink);border-radius:16px;padding:14px 18px;font-size:14.5px;background:var(--paper)}
table{width:100%;border-collapse:collapse;font:500 14.5px/1.35 S,sans-serif;background:var(--paper);border:2px solid var(--ink);border-radius:14px;overflow:hidden}
td,th{padding:8px 12px;border-bottom:1px solid #ddd;text-align:left;vertical-align:top}th{font:800 13px B;text-transform:uppercase;background:var(--grey)}
td.miss{color:#b0001c;font-weight:700}td.ok{color:#006e63;font-weight:700}
.pics{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.pic{border:2px solid var(--ink);border-radius:14px;background:var(--paper);padding:8px;font:700 12.5px/1.2 B;text-transform:uppercase}
.pic img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:8px;border:2px solid var(--ink);display:block;margin-bottom:6px;background:var(--grey)}
.res{border:2px solid var(--ink);border-radius:14px;padding:12px 14px;margin:10px 0;background:var(--paper);display:flex;gap:14px;align-items:center}
.res div{flex:1;min-width:0}.res b{display:block}.res span{display:block;color:var(--muted);font-size:13px;overflow-wrap:anywhere}
pre{white-space:pre-wrap;background:var(--ink);color:var(--paper);border-radius:14px;padding:14px;font:13px/1.45 ui-monospace,Consolas,monospace;max-height:340px;overflow:auto}
.state{display:inline-block;border:2px solid var(--ink);border-radius:999px;padding:4px 12px;font:800 13px B;text-transform:uppercase}
.state.done{background:var(--teal)}.state.error{background:var(--ink);color:var(--paper)}.state.running{background:var(--red)}
.recent a{color:var(--ink)}
@media(max-width:900px){.grid{grid-template-columns:1fr}nav{flex-wrap:wrap}}
"""

PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{ title }} · NoBroker Brochure Importer</title><link rel="icon" href="/static/nobroker-icon.svg"><style>{{ css|safe }}</style>{{ head|safe }}</head><body>
<nav><img src="/static/nobroker-logo.svg" alt="NoBroker"><b>Brochure Importer</b><span class="sp"></span>
<a href="/">Brochure Studio</a><a href="/classic" class="{{ 'on' if tab == 'import' }}">Classic importer</a><a href="/settings" class="{{ 'on' if tab == 'settings' }}">Settings</a>
<a href="{{ site }}" target="_blank" rel="noopener">Open website</a></nav>{{ body|safe }}</body></html>"""

def page(title, body, tab="", head="", **kw):
    return render_template_string(PAGE, title=title, css=CSS, head=head, tab=tab, site=load_settings().get("website_url") or "#",
                                  body=render_template_string(body, **kw))

# ------------------------------------------------------------------ the Brochure Studio (web/), with web access for its importer
DESKTOP_BAR = """<script>window.NBDesktop = true;</script>
<style>#nbdesk a{white-space:nowrap}</style>"""
# Settings / Classic importer / Quit go into the studio's own top bar (and its phone menu), not floating over the page
DESKTOP_LINKS = """<script>(function(){
  var L = [['/settings','Settings'],['/classic','Importer'],['/quit','Quit']];
  function add(box){ if (!box) return; L.forEach(function(l){ var a = document.createElement('a'); a.href = l[0]; a.textContent = l[1]; a.style.whiteSpace = 'nowrap';
    if (l[0] === '/quit') a.onclick = function(){ return confirm('Quit the NoBroker Brochure app?'); };
    box.appendChild(a); }); }
  add(document.querySelector('header.nav nav.links')); var m = document.getElementById('menu'); if (m) { var c = document.getElementById('menuClose'); var d = document.createElement('div'); d.id = 'nbdesk'; d.style.display = 'contents'; add(d); m.insertBefore(d, c); }
})();</script>"""

@app.get("/")
def studio():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    html = DESKTOP_BAR + html + DESKTOP_LINKS   # index.html is a page body without <head>/<body> tags (same file as the website)
    return html, 200, {"Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store"}

@app.post("/api/http")
def api_http():
    """GET/POST any web address for the studio's importer (a web page cannot read other sites itself)."""
    j = request.get_json(force=True, silent=True) or {}
    url, method = str(j.get("url", "")), str(j.get("method", "GET")).upper()
    if not re.match(r"^https?://", url) or method not in ("GET", "POST"): return "only http(s) GET/POST", 400
    try:
        import time as _t
        t_in = max(3.0, min(float(j.get("timeout") or 45), 120.0)); t_end = _t.time() + t_in   # the caller's patience is the total for both routes
        host = re.sub(r"^https?://([^/:]+).*$", r"\1", url)
        mapish = host.endswith("openstreetmap.org") or "overpass" in host or host.endswith("project-osrm.org")
        if not mapish and not os.environ.get("NB_NO_IMPERSONATE"):
            # first a Chrome-like request (curl_cffi): builder sites and search engines treat plain Python as a bot
            try:
                body = j.get("body", "").encode("utf-8") if method == "POST" else None
                hdr = {"Content-Type": j.get("type") or "application/x-www-form-urlencoded"} if method == "POST" else None
                r = IB.browser_like_get(url, timeout=t_in, headers=hdr, method=method, data=body)
                if r.status_code < 400:
                    if len(r.content) > 80 * 1024 * 1024: return "larger than 80 MB", 413
                    return r.content, 200, {"Content-Type": "application/octet-stream", "X-Status": str(r.status_code), "X-Type": r.headers.get("content-type", ""), "X-Url": str(r.url)}
            except Exception as e:   # not installed, handshake refused, blocked ...: the plain route below tries
                print("chrome-like fetch failed:", str(e)[:120])
        s = IB._http()
        if host.endswith("openstreetmap.org") or "overpass" in host or host.endswith("project-osrm.org"):
            s.headers["User-Agent"] = f"NoBrokerBrochure/{VERSION} (Windows app; society brochure connectivity)"   # OpenStreetMap services ask apps to name themselves
        kw = {"timeout": 20 if ("overpass" in host or host.endswith("project-osrm.org")) else max(3.0, t_end - _t.time()), "stream": True, "allow_redirects": True}
        r = s.post(url, data=j.get("body", "").encode("utf-8"), headers={"Content-Type": j.get("type") or "application/x-www-form-urlencoded"}, **kw) if method == "POST" else s.get(url, **kw)
        buf = bytearray()
        for chunk in r.iter_content(1 << 16):
            buf += chunk
            if len(buf) > 80 * 1024 * 1024: return "larger than 80 MB", 413
        return bytes(buf), 200, {"Content-Type": "application/octet-stream", "X-Status": str(r.status_code), "X-Type": r.headers.get("Content-Type", ""), "X-Url": r.url}
    except Exception as e:
        return str(e), 502

# ------------------------------------------------------------------ the browser (Microsoft Edge, else Chrome, through Playwright)
# 1. background: open a page invisibly so its scripts run, for builder sites that are built by scripts
# 2. visible window the person uses (Google, any site, builder forms); "Send to NoBroker" or Import hands the page/PDF over
SEND_BUTTON = """(() => { if (window.top !== window) return;
  const add = () => { if (document.getElementById('__nbsend') || !document.body) return;
    const b = document.createElement('button'); b.id = '__nbsend'; b.textContent = 'Send to NoBroker';
    b.style.cssText = 'position:fixed;right:18px;bottom:18px;z-index:2147483647;background:#FD3753;color:#1B1B1B;border:2px solid #1B1B1B;border-radius:999px;padding:14px 22px;font:800 15px/1 system-ui,sans-serif;text-transform:uppercase;cursor:pointer;box-shadow:0 6px 18px rgba(0,0,0,.25)';
    b.onclick = () => { window.nbSend(); b.textContent = 'Sent \u2713 back in the studio'; setTimeout(() => { b.textContent = 'Send to NoBroker'; }, 4000); };
    document.body.appendChild(b); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', add); else add(); })();"""

class Browser:
    def __init__(self):
        self.q = queue.Queue(); self.t = None; self.pw = None; self.hb = None; self.ctx = None; self.sent = None; self.dl = None
    def call(self, fn, *a, timeout=120):
        if not (self.t and self.t.is_alive()):
            self.t = threading.Thread(target=self._run, daemon=True); self.t.start()
        ev, box = threading.Event(), {}
        self.q.put((fn, a, ev, box))
        if not ev.wait(timeout): raise RuntimeError("the browser did not answer in time")
        if "err" in box: raise box["err"]
        return box["res"]
    def _run(self):   # Playwright's sync API lives on one thread
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        while True:
            try: fn, a, ev, box = self.q.get(timeout=0.25)
            except queue.Empty:
                self._pump(); continue
            try: box["res"] = fn(*a)
            except Exception as e: box["err"] = e
            ev.set()
    def _pump(self):   # lets the visible window deliver "Send to NoBroker" clicks and downloads
        try:
            pages = [p for p in self.ctx.pages if not p.is_closed()] if self.ctx else []
            if pages: pages[-1].wait_for_timeout(40)
        except Exception: self.ctx = None
    def _launch(self, headless, profile=None):
        last = None
        for ch in ("msedge", "chrome", None):
            try:
                kw = {"headless": headless, **({"channel": ch} if ch else {})}
                if profile: return self.pw.chromium.launch_persistent_context(profile, no_viewport=True, accept_downloads=True, **kw)
                return self.pw.chromium.launch(**kw)
            except Exception as e: last = e
        raise RuntimeError("No browser found: install Google Chrome or Microsoft Edge (on a Mac, Safari cannot be used for this). " + str(last)[:200])
    def _render(self, url, fast=False):
        if not self.hb or not self.hb.is_connected(): self.hb = self._launch(True)
        pg = self.hb.new_page()
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=35000); pg.wait_for_timeout(900 if fast else 2500)
            if not fast: pg.evaluate("window.scrollTo(0, document.body ? document.body.scrollHeight : 0)"); pg.wait_for_timeout(1500)
            return pg.content(), pg.url
        finally: pg.close()
    def _browse(self, url):
        if self.ctx:
            try: self.ctx.pages
            except Exception: self.ctx = None
        if not self.ctx:
            self.ctx = self._launch(os.getenv("NB_BROWSER_HEADLESS") == "1", profile=str(_appdata() / "browser"))   # the env switch is for automated tests only
            self.ctx.expose_binding("nbSend", lambda source: setattr(self, "sent", source["page"]))
            self.ctx.add_init_script(SEND_BUTTON)
            def watch(p): p.on("download", self._on_download)
            for p in self.ctx.pages: watch(p)
            self.ctx.on("page", watch)
        pg = next((p for p in reversed(self.ctx.pages) if not p.is_closed()), None) or self.ctx.new_page()
        if url: pg.goto(url, wait_until="domcontentloaded", timeout=35000)
        pg.bring_to_front(); return True
    def _on_download(self, d):   # a brochure that downloads instead of opening
        d_dir = _appdata() / "downloads"; d_dir.mkdir(exist_ok=True)
        path = d_dir / (re.sub(r"[^A-Za-z0-9._-]+", "_", d.suggested_filename or "brochure.pdf"))
        d.save_as(str(path)); self.dl = (path, d.url); self.sent = "download"
    def _state(self):
        try:
            pages = [p for p in self.ctx.pages if not p.is_closed()] if self.ctx else []
        except Exception: pages = []
        if not pages: return {"open": False}
        p = pages[-1]
        try: title = p.title()
        except Exception: title = ""
        return {"open": True, "url": p.url, "title": title, "sent": bool(self.sent)}
    def _take(self):
        if self.sent == "download" and self.dl:
            path, url = self.dl; self.sent = None; data = Path(path).read_bytes()
            if not data.startswith(b"%PDF"): raise RuntimeError("The download is not a PDF.")
            return "pdf", data, url
        pages = [p for p in self.ctx.pages if not p.is_closed()] if self.ctx else []
        p = self.sent if self.sent not in (None, "download") and not self.sent.is_closed() else (pages[-1] if pages else None)
        self.sent = None
        if not p: raise RuntimeError("The browser window is closed.")
        url = p.url
        if re.search(r"\.pdf(\?|#|$)", url, re.I) or "pdf" in (p.evaluate("document.contentType") or ""):
            r = p.context.request.get(url, timeout=60000)   # with the window's cookies (forms, sign-ins)
            body = r.body()
            if body.startswith(b"%PDF"): return "pdf", body, url
        return "web", p.content().encode("utf-8"), url

BROWSER = Browser()
def _browser_html(url):
    """Search pages are read through the real Edge/Chrome: Bing, DuckDuckGo, Mojeek and Yahoo refuse plain Python requests."""
    return BROWSER.call(BROWSER._render, url, True, timeout=60)[0]
IB.HTML_FETCH = _browser_html

@app.post("/api/render")
def api_render():
    url = str((request.get_json(force=True, silent=True) or {}).get("url", ""))
    if not re.match(r"^https?://", url): return "only http(s)", 400
    try:
        html, final = BROWSER.call(BROWSER._render, url)
        return html, 200, {"Content-Type": "text/html; charset=utf-8", "X-Url": final}
    except Exception as e: return str(e), 502

# ------------------------------------------------------------------ the browser inside the app window (pywebview, same engine as the app)
BAR_JS = r"""(function(){
  if (document.getElementById('nbbar')) return;
  var api = function(){ return window.pywebview && window.pywebview.api; };
  var bar = document.createElement('div'); bar.id = 'nbbar';
  bar.style.cssText = 'position:fixed;top:0;left:0;right:0;height:46px;z-index:2147483647;background:#1B1B1B;display:flex;gap:6px;align-items:center;padding:0 8px;font:700 13px system-ui,Segoe UI,sans-serif;box-sizing:border-box;box-shadow:0 2px 8px rgba(0,0,0,.35)';
  function btn(t, fn, red){ var b = document.createElement('button'); b.textContent = t; b.type = 'button';
    b.style.cssText = 'border:0;border-radius:999px;padding:8px 13px;cursor:pointer;font:800 12px system-ui,Segoe UI,sans-serif;text-transform:uppercase;background:' + (red ? '#FD3753' : '#F2F2F2') + ';color:#1B1B1B;white-space:nowrap';
    b.addEventListener('click', function(){ var a = api(); if (a) fn(a); }); return b; }
  var inp = document.createElement('input'); inp.type = 'text'; inp.value = location.href; inp.spellcheck = false;
  inp.style.cssText = 'flex:1;min-width:80px;border:0;border-radius:999px;padding:8px 14px;font:600 13px system-ui,Segoe UI,sans-serif;background:#FFFAF5;color:#1B1B1B;outline:none';
  inp.addEventListener('keydown', function(e){ if (e.key === 'Enter'){ var a = api(); if (a) a.go(inp.value); } });
  inp.addEventListener('focus', function(){ inp.select(); });
  bar.appendChild(btn('←', function(a){ a.back(); })); bar.appendChild(btn('→', function(a){ a.forward(); }));
  bar.appendChild(btn('↻', function(a){ a.reload(); })); bar.appendChild(btn('Google', function(a){ a.go('https://www.google.com/'); }));
  bar.appendChild(inp);
  bar.appendChild(btn('Use this page', function(a){ a.use_page(); }, true));
  bar.appendChild(btn('Close', function(a){ a.close_browser(); }));
  var host = document.documentElement; host.appendChild(bar);
  try { host.style.marginTop = '46px'; } catch (e) {}
  window.__nbToast = function(t){ var d = document.createElement('div'); d.textContent = t;
    d.style.cssText = 'position:fixed;top:58px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#009587;color:#fff;border-radius:999px;padding:10px 18px;font:800 14px system-ui,Segoe UI,sans-serif';
    host.appendChild(d); setTimeout(function(){ d.remove(); }, 4000); };
})();"""

class AppBrowser:
    """A browser window inside the app (a second pywebview window: the same engine as the app, so it uses Windows' own
    certificates and looks like a normal browser to Google). 'Use this page' gives the studio the PDF (read through the
    page itself, so cookies / forms / logins count) or the page's HTML."""
    def __init__(self): self.win = None; self.sent = False; self.taken = None; self.closed = True; self.lock = threading.Lock()
    class Api:   # the only things the toolbar can call
        def __init__(self, owner): self._o = owner
        def back(self): self._o._do(lambda w: w.evaluate_js("history.back()"))
        def forward(self): self._o._do(lambda w: w.evaluate_js("history.forward()"))
        def reload(self): self._o._do(lambda w: w.evaluate_js("location.reload()"))
        def go(self, text):
            t = (text or "").strip()
            if not t: return
            if not re.match(r"^https?://", t):
                t = ("https://" + t) if re.match(r"^[\w-]+(\.[\w-]+)+(/\S*)?$", t) else "https://www.google.com/search?q=" + urllib.parse.quote_plus(t)
            self._o._do(lambda w: w.load_url(t))
        def use_page(self): threading.Thread(target=self._o.use_page, daemon=True).start()
        def close_browser(self): self._o._do(lambda w: w.destroy())
    def _do(self, fn):
        try:
            if self.win is not None: fn(self.win)
        except Exception as e: print("browser action failed:", e)
    def open(self, url):
        import webview
        with self.lock:
            if self.win is not None and not self.closed:
                self.win.load_url(url)
                try: self.win.restore(); self.win.show()
                except Exception: pass
                return
            self.sent = False; self.taken = None
            w = webview.create_window("NoBroker browser", url, width=1180, height=860, min_size=(760, 520), js_api=AppBrowser.Api(self), text_select=True, zoomable=True)
            self.win = w; self.closed = False
            w.events.loaded += lambda: self._inject()
            w.events.closed += lambda: setattr(self, "closed", True)
    def _inject(self):
        try: self.win.evaluate_js(BAR_JS)
        except Exception as e: print("toolbar not injected:", e)
    def state(self):
        if self.win is None or self.closed: return {"open": False}
        try: url = self.win.get_current_url() or ""
        except Exception: url = ""
        try: title = self.win.evaluate_js("document.title") or ""
        except Exception: title = ""
        return {"open": True, "url": url, "title": title, "sent": bool(self.sent)}
    def _js_bytes(self):
        """The current page's own bytes (a PDF), pulled through the page so its cookies / sign-in are used."""
        w = self.win
        w.evaluate_js("""(function(){window.__nbp=null;fetch(location.href,{credentials:'include'}).then(function(r){return r.arrayBuffer()}).then(function(b){
            var u=new Uint8Array(b),s='';for(var i=0;i<u.length;i+=32768)s+=String.fromCharCode.apply(null,u.subarray(i,i+32768));window.__nbp=btoa(s);}).catch(function(){window.__nbp='ERR'});return 1})()""")
        n = 0
        for _ in range(240):   # up to 2 minutes
            n = w.evaluate_js("window.__nbp===null?0:(window.__nbp==='ERR'?-1:window.__nbp.length)")
            if n: break
            time.sleep(0.5)
        if not n or n < 0: return b""
        import base64
        parts = [w.evaluate_js(f"window.__nbp.slice({i},{i + 1_000_000})") for i in range(0, n, 1_000_000)]
        w.evaluate_js("window.__nbp=null")
        return base64.b64decode("".join(parts))
    def use_page(self):
        w = self.win
        try:
            url = w.get_current_url() or ""
            try: ctype = w.evaluate_js("document.contentType") or ""
            except Exception: ctype = ""
            is_pdf = bool(re.search(r"\.pdf(\?|#|$)", url, re.I)) or "pdf" in ctype.lower()
            if is_pdf:
                data = b""
                try:
                    r = IB._http().get(url, timeout=60, headers={"Referer": url}); data = r.content if r.content.startswith(b"%PDF") else b""
                except Exception: data = b""
                if not data: data = self._js_bytes()
                if not data.startswith(b"%PDF"): raise RuntimeError("could not read the PDF from this page")
                self.taken = ("pdf", data, url)
            else:
                html = w.evaluate_js("document.documentElement.outerHTML") or ""
                html = re.sub(r'<div id="nbbar".*?</div>', "", html, count=1, flags=re.S)
                self.taken = ("web", html.encode("utf-8"), url)
            self.sent = True
            w.evaluate_js("window.__nbToast && window.__nbToast('Sent to NoBroker. You can go back to the app.')")
            try: WINDOW.restore(); WINDOW.show()
            except Exception: pass
        except Exception as e:
            print("use page failed:", e)
            try: w.evaluate_js("window.__nbToast && window.__nbToast(%s)" % json.dumps("Could not take this page: " + str(e)))
            except Exception: pass
    def take(self):
        if not self.taken and self.win is not None and not self.closed: self.use_page()   # "Import this page" in the studio = "Use this page"
        if not self.taken: raise RuntimeError("Nothing was sent yet. Open the brochure or page and press Use this page.")
        t, self.taken, self.sent = self.taken, None, False
        return t

APPB = AppBrowser()

@app.post("/api/browse")
def api_browse():
    url = str((request.get_json(force=True, silent=True) or {}).get("url", "") or "https://www.google.com/")
    if not re.match(r"^https?://", url): return "only http(s)", 400
    try:
        if WINDOW is not None: APPB.open(url); return {"ok": True, "how": "app"}   # the app's own browser window
        BROWSER.call(BROWSER._browse, url); return {"ok": True}
    except Exception as e: return str(e), 502

@app.get("/api/browse/state")
def api_browse_state():
    if WINDOW is not None: return APPB.state()
    try: return BROWSER.call(BROWSER._state, timeout=10) if BROWSER.t and BROWSER.t.is_alive() else {"open": False}
    except Exception: return {"open": False}

@app.post("/api/browse/take")
def api_browse_take():
    try:
        if WINDOW is not None: kind, data, url = APPB.take()
        else: kind, data, url = BROWSER.call(BROWSER._take)
        return data, 200, {"Content-Type": "application/octet-stream", "X-Kind": kind, "X-Url": url}
    except Exception as e: return str(e), 502

# ------------------------------------------------------------------ PDF analysis with the pdf_extractor pipeline
# (PyMuPDF images at their original quality with their place on each page, tabula/pdfplumber tables); the studio's
# importer uses it when it runs in this app, the phone app keeps reading PDFs on the phone.
ANALYSIS = _appdata() / "analysis"

@app.post("/api/pdf/analyze")
def api_pdf_analyze():
    import hashlib
    data = request.get_data()
    if not data.startswith(b"%PDF"): return "not a PDF", 400
    import pdf_extractor
    sha = hashlib.sha256(data).hexdigest(); key = f"{sha[:16]}-v{pdf_extractor.__version__}"; work = ANALYSIS / key   # re-read after an update
    cached = work / "result.json"
    if cached.exists(): return cached.read_text(encoding="utf-8"), 200, {"Content-Type": "application/json"}
    try:
        from pdf_extractor import analyze
        work.mkdir(parents=True, exist_ok=True); src = work / "brochure.pdf"; src.write_bytes(data)
        res = analyze(src, work / "out")
        did = res["summary"].get("id", "")
        out = {"key": key, "text": res.get("text", []), "ocr_pages": res.get("ocr_pages", []), "ocr": res.get("ocr", False), "ocr_error": res.get("ocr_error", ""), "pages": res["summary"].get("pages"), "status": res["summary"].get("status"), "errors": res["summary"].get("errors", []),
               "images": [{**{k: im[k] for k in ("file", "pages", "width", "height", "kind", "format")}, "url": f"/api/pdf/file/{key}/{did}/{im['file']}"} for im in res["images"]],
               "tables": [{k: t[k] for k in ("page", "engine", "rows", "cols", "columns", "data")} for t in res["tables"]]}
        body = json.dumps(out, ensure_ascii=False); cached.write_text(body, encoding="utf-8")
        return body, 200, {"Content-Type": "application/json"}
    except Exception as e:
        traceback.print_exc(); return str(e), 500

@app.get("/api/pdf/page/<key>/<int:n>.png")
def api_pdf_page(key, n):
    """One page as a picture (PyMuPDF), used when the studio's own PDF reader could not start."""
    src = (ANALYSIS / key / "brochure.pdf").resolve()
    if not str(src).startswith(str(ANALYSIS.resolve())) or not src.is_file(): abort(404)
    from pdf_extractor.pymupdf_text import render_page
    try: return render_page(src, n, dpi=int(request.args.get("dpi", 110))), 200, {"Content-Type": "image/png"}
    except Exception as e: return str(e), 400

@app.get("/api/pdf/file/<key>/<did>/<name>")
def api_pdf_file(key, did, name):
    p = (ANALYSIS / key / "out" / "images" / did / name).resolve()
    if not str(p).startswith(str(ANALYSIS.resolve())) or not p.is_file(): abort(404)
    return send_file(p)

@app.get("/api/search")
def api_search():
    apply_settings(load_settings())
    try:
        back = {v: k for k, v in IB.NAMES.items()}   # engines the studio already tried (shown names -> keys)
        skip = {back.get(x, x) for x in request.args.get("skip", "").split(",") if x}
        res, provider = IB.search_web(request.args.get("q", ""), skip=skip)
        return {"results": res, "provider": IB.NAMES.get(provider, provider)}
    except Exception as e:
        return {"error": str(e)}, 502

import semantic as SEM     # noqa: E402  (hybrid keyword + fuzzy + semantic ranking of search results)
SEM.EMB.data_dir = _appdata()

@app.post("/api/rank")
def api_rank():
    """Ranks search results for a building: BM25 + fuzzy name match + sentence embeddings, fused (see semantic.py)."""
    j = request.get_json(force=True, silent=True) or {}
    res = [{"url": str(r.get("url", "")), "title": str(r.get("title", "")), "snippet": str(r.get("snippet", ""))} for r in (j.get("results") or [])[:60] if r.get("url")]
    try: return SEM.rank_results(str(j.get("name", "")), str(j.get("city", "")), res, "web" if j.get("mode") == "web" else "pdf")
    except Exception as e:
        traceback.print_exc(); return {"error": str(e)}, 500

import ai_extract as AI     # noqa: E402  (optional AI reading of builder brochures)

AI_CHECK = {"sig": None, "ok": None, "msg": "", "t": 0}
def _ai_sig():
    return "|".join(os.environ.get(k, "") for k in ("AI_PROVIDER", "AI_MODEL", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL"))

@app.get("/api/ai/status")
def api_ai_status():
    """Is a key set, and did it answer? The check is a tiny request, repeated at most every 30 minutes or when the key changes."""
    apply_settings(load_settings()); p, m = AI.provider(); sig = _ai_sig()
    if p and (request.args.get("check") or (AI_CHECK["sig"] != sig) or time.time() - AI_CHECK["t"] > 1800):
        ok, msg = AI.ping(); AI_CHECK.update(sig=sig, ok=ok, msg=msg, t=time.time())
    if not p: AI_CHECK.update(sig=sig, ok=None, msg="", t=0)
    return {"configured": bool(p), "provider": p, "model": m, "reader": AI.reader(), "working": AI_CHECK["ok"], "message": AI_CHECK["msg"]}

AI_FIELDS = ("AI_PROVIDER", "AI_MODEL", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "OPENAI_BASE_URL", "OPENAI_MODEL", "AI_READER")
@app.get("/api/settings/ai")
def api_settings_ai_get():
    s = load_settings(); secret = {k for k, _, _, sec in KEYS if sec}
    return {k: (("•" * 8 + s[k][-4:]) if k in secret and s.get(k) else s.get(k, "")) for k in AI_FIELDS}

@app.post("/api/settings/ai")
def api_settings_ai_set():
    j = request.get_json(force=True, silent=True) or {}; s = load_settings()
    for k in AI_FIELDS:
        if k not in j: continue
        v = str(j[k] or "").strip()
        if v.startswith("•"): continue   # masked value sent back unchanged
        if v: s[k] = v
        else: s.pop(k, None)
    save_settings(s); AI_CHECK["sig"] = None
    return api_ai_status()

@app.post("/api/ai/extract")
def api_ai_extract():
    """The AI model reads a brochure already analysed by /api/pdf/analyze (same key): one structured answer, cached per PDF + model."""
    apply_settings(load_settings())
    j = request.get_json(force=True, silent=True) or {}
    key = str(j.get("key", ""))
    work = (ANALYSIS / key).resolve()
    if not re.fullmatch(r"[0-9a-f]{16}-v[\d.]+", key) or not str(work).startswith(str(ANALYSIS.resolve())) or not (work / "brochure.pdf").is_file(): return {"error": "unknown PDF"}, 404
    p, model = AI.provider()
    if not p: return {"error": "No AI key is set. Add one under Settings."}, 400
    cache = work / f"ai-{p}-{re.sub(r'[^A-Za-z0-9.-]+', '_', model)}-{AI.reader()}.json"
    if cache.exists() and not j.get("refresh"): return cache.read_text(encoding="utf-8"), 200, {"Content-Type": "application/json"}
    try:
        import pymupdf as fitz
        pdf = (work / "brochure.pdf").read_bytes()
        res = json.loads((work / "result.json").read_text(encoding="utf-8")) if (work / "result.json").exists() else {}
        doc = fitz.open(str(work / "brochure.pdf")); n = doc.page_count
        texts = res.get("text") or [doc[i].get_text() for i in range(n)]
        jpgs = []
        if p == "openai":
            for i in range(min(n, 16)): jpgs.append(doc[i].get_pixmap(dpi=70, alpha=False).tobytes("jpeg", jpg_quality=70))
        doc.close()
        ans, who = AI.extract(pdf, texts, n, str(j.get("name", "")), str(j.get("city", "")), jpgs)
        ans["model"] = who; body = json.dumps(ans, ensure_ascii=False); cache.write_text(body, encoding="utf-8")
        return body, 200, {"Content-Type": "application/json"}
    except Exception as e:
        traceback.print_exc(); return {"error": str(e)[:400]}, 502

@app.get("/api/rank/status")
def api_rank_status():
    ok = SEM.EMB.ready()
    return {"semantic": ok, "note": SEM.EMB.err, "downloading": SEM.EMB.downloading}

@app.get("/<path:name>")
def studio_file(name):
    p = (WEB / name).resolve()
    if not str(p).startswith(str(WEB.resolve())) or not p.is_file(): abort(404)
    r = send_file(p, max_age=0); r.headers["Cache-Control"] = "no-cache"   # the window must never keep an older studio.js / studio.css after an update
    return r

@app.get("/classic")
def home():
    recent = sorted([p for p in OUT.iterdir() if p.is_dir()], key=lambda p: p.stat().st_mtime, reverse=True)[:8] if OUT.exists() else []
    s = load_settings(); keyed = [l for k, l, *_ in KEYS if k.isupper() and s.get(k)]
    return page("Import", """
<section class="hero"><h1>Builder brochure<br>to NoBroker brochure</h1>
<p>Find the builder's brochure, read it, and get one .zip with the Excel and pictures. Upload that .zip on the brochure website to finish it.</p></section>
<main>
<div class="grid">
<form class="card" method="post" action="/search"><span class="num">01</span><h2>Search the web</h2>
<p class="lead">Type the building name. We look for its brochure PDF and show what we find.</p>
<label for="n1">Building name</label><input type="text" id="n1" name="name" required placeholder="Raymond Ten X Habitat">
<label for="c1">City (optional)</label><input type="text" id="c1" name="city" placeholder="Thane">
<button class="pill full">Search</button></form>

<form class="card red" method="post" action="/import" enctype="multipart/form-data"><span class="num">02</span><h2>Use a PDF</h2>
<p class="lead">Upload the brochure PDF, or paste a link to the PDF or to the builder's project page.</p>
<label for="n2">Building name</label><input type="text" id="n2" name="name" placeholder="Raymond Ten X Habitat">
<label for="f2">Brochure PDF</label><input type="file" id="f2" name="pdf" accept=".pdf">
<label for="u2">Or a link</label><input type="url" id="u2" name="url" placeholder="https://builder.com/brochure.pdf">
<button class="pill full">Import</button></form>

<form class="card pap" method="post" action="/import" enctype="multipart/form-data"><span class="num">03</span><h2>Only floor plans</h2>
<p class="lead">Take floor plans, carpet areas and the masterplan from the builder, keep your own Excel with your homes and prices.</p>
<label for="x3">Your Excel</label><input type="file" id="x3" name="into" accept=".xlsx" required>
<label for="f3">Builder PDF</label><input type="file" id="f3" name="pdf" accept=".pdf">
<label for="u3">Or a link</label><input type="url" id="u3" name="url" placeholder="https://builder.com/brochure.pdf">
<input type="hidden" name="only" value="plans"><button class="pill full">Add floor plans</button></form>
</div>
<div class="note"><b>Search:</b> {{ 'using ' ~ keyed|join(', ') ~ ', then DuckDuckGo' if keyed else 'DuckDuckGo, free and without a key. Add API keys in Settings for steadier results' }}.
Builder brochures are the builder's copyrighted material: use them with permission.</div>
{% if recent %}<h3>Recent imports</h3><div class="card pap recent">{% for p in recent %}<div><a href="/folder/{{ p.name|urlencode }}">{{ p.name }}</a></div>{% endfor %}</div>{% endif %}
</main>""", tab="import", recent=recent, keyed=keyed)

@app.post("/search")
def search():
    name = request.form.get("name", "").strip(); city = request.form.get("city", "").strip()
    if not name: return redirect("/classic")
    apply_settings(load_settings()); log = []
    try: found = IB.find_candidates(name, city, limit=8, log=log.append); err = ""
    except Exception as e: found, err = [], str(e)
    return page("Search", """<main><h2>Brochures for {{ name }}</h2><p class="lead">{{ log|join(' ') }}</p>
{% if err %}<div class="note"><b>Search did not work.</b> {{ err }}</div>{% endif %}
{% if found %}<form method="post" action="/import"><input type="hidden" name="name" value="{{ name }}"><input type="hidden" name="city" value="{{ city }}">
<button class="pill">Import the best match</button></form>
{% for u in found %}<div class="res"><div><b>{{ u.split('/')[-1].split('?')[0][:80] or u }}</b><span>{{ u }}</span></div>
<form method="post" action="/import"><input type="hidden" name="name" value="{{ name }}"><input type="hidden" name="url" value="{{ u }}"><button class="pill sec">Import this</button></form></div>{% endfor %}
{% elif not err %}<div class="note">No brochure PDF found. Try another spelling, add the city, or paste a link on the Import page.</div>{% endif %}
<p><a class="pill sec" href="/classic">Back</a></p></main>""", tab="import", name=name, city=city, found=found, err=err, log=log)

@app.post("/import")
def do_import():
    name = request.form.get("name", "").strip(); url = request.form.get("url", "").strip() or None
    city = request.form.get("city", "").strip(); only = request.form.get("only", "all")
    tmp = UPLOADS / uuid.uuid4().hex[:8]; tmp.mkdir(); pdf = into = None
    f = request.files.get("pdf")
    if f and f.filename: pdf = tmp / "brochure.pdf"; f.save(pdf)
    x = request.files.get("into")
    if x and x.filename: into = tmp / Path(x.filename).name; x.save(into)
    if not (name or url or pdf): return redirect("/classic")
    if into and not (url or pdf or name): return page("Import", "<main><div class='note'>Add the builder PDF or a link too.</div><a class='pill sec' href='/classic'>Back</a></main>")
    label = name or (Path(f.filename).stem if pdf else "import")
    jid = start_job({"name": name, "city": city, "pdf": str(pdf) if pdf else None, "url": url, "only": "plans" if into else only,
                     "into": str(into) if into else None}, label)
    return redirect(url_for("job", jid=jid))

@app.get("/job/<jid>")
def job(jid):
    J = JOBS.get(jid) or abort(404)
    pics = sorted(p.name for p in (Path(J["dir"]) / "images").iterdir()) if J["state"] == "done" and (Path(J["dir"]) / "images").is_dir() else []
    return page("Import", """<main>
<p><span class="state {{ J.state }}">{{ {'running': 'Working…', 'done': 'Done', 'error': 'Did not work'}[J.state] }}</span></p>
<h2>{{ J.get('name') or J.label }}</h2>
{% if J.state == 'running' %}<p class="lead">Searching, downloading and reading the brochure. This takes up to a minute.</p>{% endif %}
{% if J.state == 'error' %}<div class="note"><b>{{ J.error }}</b></div>{% endif %}
{% if J.state == 'done' %}
<div class="row" style="margin:16px 0 6px"><a class="pill" href="/job/{{ jid }}/zip">Download .zip for the website</a>
<a class="pill sec" href="{{ site }}" target="_blank" rel="noopener">Open the website</a>
<form method="post" action="/job/{{ jid }}/open"><button class="pill sec">Open folder</button></form></div>
<p class="lead">On the website: Upload Excel, choose this .zip. The text and pictures land in the brochure; fill in what is missing there.</p>
<h3>What we found</h3><table><tr><th>Item</th><th>Value</th><th>Where</th></tr>
{% for a, b, c in J.report %}<tr><td>{{ a }}</td><td class="{{ 'miss' if 'NOT FOUND' in b|string else '' }}">{{ b }}</td><td class="{{ 'miss' if 'NOT FOUND' in c|string or 'hand' in c|string else '' }}">{{ c }}</td></tr>{% endfor %}</table>
{% if pics %}<h3>Pictures</h3><div class="pics">{% for p in pics %}<div class="pic"><img src="/job/{{ jid }}/img/{{ p }}" alt="">{{ p.rsplit('.', 1)[0].replace('_', ' ') }}</div>{% endfor %}</div>{% endif %}
{% endif %}
<h3>Log</h3><pre>{{ J.log|join('\\n') }}</pre><p><a class="pill sec" href="/classic">New import</a></p></main>""",
        tab="import", head='<meta http-equiv="refresh" content="2">' if J["state"] == "running" else "", J=J, jid=jid, pics=pics, site=load_settings().get("website_url"))

@app.get("/job/<jid>/zip")
def job_zip(jid):
    J = JOBS.get(jid) or abort(404)
    if J["state"] != "done": abort(404)
    return send_file(J["zip"], as_attachment=True)

@app.get("/job/<jid>/img/<name>")
def job_img(jid, name):
    J = JOBS.get(jid) or abort(404)
    if not re.fullmatch(r"[a-z0-9_]+\.(jpg|png)", name): abort(404)
    return send_file(Path(J["dir"]) / "images" / name)

def open_path(p):
    if sys.platform.startswith("win"): os.startfile(p)  # noqa
    elif sys.platform == "darwin": os.system(f'open "{p}"')
    else: os.system(f'xdg-open "{p}" >/dev/null 2>&1 &')

@app.post("/job/<jid>/open")
def job_open(jid):
    J = JOBS.get(jid) or abort(404); open_path(J["dir"]); return redirect(url_for("job", jid=jid))

@app.get("/folder/<path:name>")
def folder(name):
    d = (OUT / name).resolve()
    if d.parent != OUT.resolve() or not d.is_dir(): abort(404)
    open_path(str(d)); return redirect("/classic")

@app.route("/settings", methods=["GET", "POST"])
def settings():
    s = load_settings(); saved = False
    if request.method == "POST":
        for k, *_ in KEYS: s[k] = request.form.get(k, "").strip()
        save_settings(s); saved = True
    return page("Settings", """<main><h2>Settings</h2><p class="lead">Saved on this computer only ({{ path }}).</p>
{% if saved %}<div class="note"><b>Saved.</b></div>{% endif %}
<form class="card pap" method="post">{% for k, l, h, sec in keys %}<label for="{{ k }}">{{ l }}</label>
<input type="{{ 'password' if sec else 'text' }}" id="{{ k }}" name="{{ k }}" value="{{ s.get(k, '') }}" autocomplete="off"><div class="lead" style="margin:4px 0 0">{{ h }}</div>{% endfor %}
<button class="pill full">Save settings</button></form>
<div class="note"><b>AI reading of brochures.</b> Fill in ONE of the AI keys: the whole PDF (text and page pictures) is then sent to that service when you import, and its structured answer fills in details and chooses the masterplan / floor-plan pages. Nothing is sent without a key. Free option: a Google Gemini key from aistudio.google.com/apikey.</div>
<div class="note">Search order: Serper, Google, Brave, SearXNG (each only if filled in), then DuckDuckGo (free, no key).
Version {{ version }}. Imports are saved in {{ out }}.</div></main>""", tab="settings", s=s, keys=KEYS, saved=saved, path=SETTINGS_FILE, version=VERSION, out=OUT)

@app.get("/static/<path:name>")
def static_file(name):
    p = (STATIC / name).resolve()
    if p.parent != STATIC.resolve() or not p.is_file(): abort(404)
    return send_file(p)

# ------------------------------------------------------------------ start
def free_port(start=8765):
    for port in range(start, start + 40):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0: return port
    return 0

@app.get("/quit")
def quit_app():
    """Stops the app (the Mac app has no window or Dock icon to close)."""
    threading.Timer(0.8, lambda: os._exit(0)).start()
    return page("Closed", "<main><h2>The app is closed</h2><p class='lead'>Open NoBroker Brochure again to continue.</p></main>")

@app.get("/api/ping")
def ping(): return {"app": APP_NAME, "version": VERSION}

def running_copy(start=8765):
    """An already running copy of the app: its address, so a second launch just opens it."""
    import urllib.request
    for port in range(start, start + 5):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.6) as r:
                if APP_NAME in r.read().decode("utf-8", "ignore"): return f"http://127.0.0.1:{port}/"
        except Exception: pass
    return None

WINDOW = None   # the app window (pywebview), when the app runs as a window rather than in the web browser

def downloads_dir():
    d = Path.home() / "Downloads"
    return d if d.is_dir() else Path.home()

@app.post("/api/save")
def api_save():
    """Saves a file the studio made (PDF, Excel, zip, picture): a Save dialog in the app window, else into Downloads."""
    name = re.sub(r'[\\/:*?"<>|]+', "_", request.args.get("name") or "brochure.pdf").strip() or "brochure.pdf"
    data = request.get_data()
    target = None
    if WINDOW is not None:
        try:
            import webview
            r = WINDOW.create_file_dialog(webview.FileDialog.SAVE, directory=str(downloads_dir()), save_filename=name)
            if not r: return {"cancelled": True}
            target = Path(r if isinstance(r, str) else r[0])
        except Exception as e:
            print("save dialog failed:", e)
    if target is None:
        target = downloads_dir() / name; stem, ext, i = target.stem, target.suffix, 1
        while target.exists(): target = target.with_name(f"{stem} ({i}){ext}"); i += 1
    target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
    return {"path": str(target), "folder": str(target.parent)}

@app.post("/api/reveal")
def api_reveal():
    """Opens the folder of a saved file in Explorer / Finder."""
    p = Path((request.get_json(force=True, silent=True) or {}).get("path", ""))
    if not p.exists(): return {"ok": False}
    try:
        if sys.platform == "win32": import subprocess; subprocess.Popen(["explorer", "/select,", str(p)])
        elif sys.platform == "darwin": import subprocess; subprocess.Popen(["open", "-R", str(p)])
        else: import subprocess; subprocess.Popen(["xdg-open", str(p.parent)])
    except Exception: return {"ok": False}
    return {"ok": True}

@app.post("/api/show")
def api_show():
    """A second launch asks the running copy to bring its window to the front."""
    if WINDOW is None: return {"window": False}
    try: WINDOW.restore(); WINDOW.show()
    except Exception: pass
    return {"window": True}

def open_window(url):
    """The studio in its own app window: Edge WebView2 on Windows (part of Windows 10/11), WebKit on macOS.
    Returns False when no window can be made (then the web browser is used)."""
    global WINDOW, WINDOW_ERROR
    if "--browser" in sys.argv or os.environ.get("NB_USE_BROWSER"): return False
    try:
        import webview
    except Exception as e:
        WINDOW_ERROR = f"pywebview missing: {e}"; print("app window not available:", e); return False
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
        WINDOW = webview.create_window(APP_NAME, url, width=1440, height=920, min_size=(1024, 680), text_select=True, zoomable=True)
        store = _appdata() / "window"; store.mkdir(parents=True, exist_ok=True)
        try:   # a new build of the studio: drop the window's cached copy of the old files (cookies and saved work stay)
            import hashlib, shutil
            stamp = hashlib.sha1(b"".join((WEB / n).read_bytes() for n in ("index.html", "studio.js", "studio.css", "brochure.css") if (WEB / n).is_file())).hexdigest()
            sf = store / "build.stamp"
            if not sf.is_file() or sf.read_text() != stamp:
                for d in list(store.rglob("Cache")) + list(store.rglob("Code Cache")): shutil.rmtree(d, ignore_errors=True)
                sf.write_text(stamp)
        except Exception as e: print("cache stamp:", e)
        webview.start(private_mode=False, storage_path=str(store))   # blocks until the window is closed
        return True
    except Exception as e:
        WINDOW = None; WINDOW_ERROR = str(e)[:200]; print("app window failed:", e); traceback.print_exc(); return False

def selftest(path):
    """--selftest <file>: checks the parts the window app needs (used by the build workflows; the exe has no console)."""
    out = {}
    for name, fn in [("webview", lambda: __import__("webview").__version__ if hasattr(__import__("webview"), "__version__") else "ok"),
                     ("pymupdf", lambda: str(__import__("pdf_extractor.pymupdf_text", fromlist=["x"]).fitz.version)),
                     ("pdf_extractor", lambda: __import__("pdf_extractor").__version__),
                     ("chrome_like_http", lambda: "ok " + __import__("curl_cffi").__version__ if hasattr(__import__("curl_cffi.requests", fromlist=["x"]), "request") else "FAILED"),
                     ("ai_module", lambda: "ok" if AI.SCHEMA else "FAILED"),
                     ("ocr", lambda: "ok" if __import__("pdf_extractor.ocr_text", fromlist=["x"]).engine() else "FAILED: " + __import__("pdf_extractor.ocr_text", fromlist=["x"]).error()),
                     ("semantic", lambda: (lambda o: ("ok" if o["semantic"] else "FAILED: no semantic model (" + o["note"] + ")") + " top=" + o["ranked"][0]["title"])(
                         SEM.rank_results("Lodha Crown", "Thane", [{"url": "https://a.com/x", "title": "WhatsApp Web Content Not Found"}, {"url": "https://b.com/crown-lodha", "title": "Crown by Lodha Group Thane brochure"}]))),
                     ("vendor", lambda: sorted(p.name for p in (WEB / "vendor").glob("*.js")))]:
        try: out[name] = fn()
        except Exception as e: out[name] = "FAILED: " + repr(e)
    if sys.platform == "win32":
        try:
            from webview.platforms.winforms import _is_chromium   # Edge WebView2 runtime present?
            out["webview2"] = bool(_is_chromium())
        except Exception as e: out["webview2"] = "unknown: " + repr(e)
    Path(path).write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")

def main():
    if getattr(sys, "frozen", False) and (sys.stdout is None or sys.stderr is None):   # window app: keep a log instead of a console
        try:
            log = open(_appdata() / "app.log", "w", encoding="utf-8", buffering=1); sys.stdout = sys.stdout or log; sys.stderr = sys.stderr or log
        except Exception:
            import io; sys.stdout = sys.stdout or io.StringIO(); sys.stderr = sys.stderr or io.StringIO()
    if "--selftest" in sys.argv:
        selftest(sys.argv[sys.argv.index("--selftest") + 1]); return
    apply_settings(load_settings())
    other = running_copy()
    if other and "--no-browser" not in sys.argv:
        import urllib.request
        try:
            with urllib.request.urlopen(urllib.request.Request(other + "api/show", data=b"{}", method="POST"), timeout=2) as r:
                if json.loads(r.read() or b"{}").get("window"): return
        except Exception: pass
        webbrowser.open(other); print(f"{APP_NAME} is already running at {other}"); return
    port = free_port(); url = f"http://127.0.0.1:{port}/"
    print(f"{APP_NAME} is running at {url}")
    if "--no-browser" in sys.argv:
        app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True); return
    threading.Thread(target=lambda: app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True), daemon=True).start()
    for _ in range(50):   # wait until the server answers
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2): break
        except OSError: time.sleep(0.1)
    if open_window(url):
        os._exit(0)       # window closed: the app stops (the background browser and server go with it)
    if "--browser" not in sys.argv and not os.environ.get("NB_USE_BROWSER"):   # the app must be its own window: say why it could not open one
        msg = f"{APP_NAME} could not open its own window ({WINDOW_ERROR or 'unknown reason'}).\n\nIt will open in your web browser instead.\nThe details are in: {_appdata() / 'app.log'}"
        print(msg)
        try:
            if os.name == "nt":
                import ctypes; ctypes.windll.user32.MessageBoxW(0, msg, APP_NAME, 0x40)
        except Exception: pass
    webbrowser.open(url)
    print("(close this window, or Quit in the studio, to stop)")
    while True: time.sleep(3600)

if __name__ == "__main__":
    main()
