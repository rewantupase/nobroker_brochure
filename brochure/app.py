#!/usr/bin/env python3
"""Brochure maker web app.
  python3 brochure/app.py            -> open http://localhost:5000
Flow: upload the filled Excel -> see every image slot page by page (from Excel link, images folder,
or missing) -> upload any image -> pick a design -> Generate -> download the PDF."""
import re, shutil, sys, uuid
from pathlib import Path
from urllib.parse import urlparse, unquote
from flask import Flask, request, redirect, url_for, send_file, abort, render_template_string

sys.path.insert(0, str(Path(__file__).parent))
import build as B  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
JOBS = ROOT / "output" / "jobs"
TEMPLATE_XLSX = ROOT / "input_template" / "NoBroker_brochure_input.xlsx"
OK_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
SLOT_RE = re.compile(r"^[a-z0-9_]{1,40}$")
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024

CSS = """
body{margin:0;font-family:'Source Sans 3','Segoe UI',system-ui,sans-serif;background:#FFFAF5;color:#222}
header{background:#222;color:#fff;padding:16px 32px;display:flex;align-items:center;gap:14px}header b{color:#FD3753}
main{max-width:1100px;margin:0 auto;padding:28px 32px 60px}
h1{font-size:28px;margin:0 0 6px}h2{font-size:18px;margin:28px 0 10px;padding-left:10px;border-left:4px solid #FD3753}
.card{background:#fff;border:1px solid #f1d9dc;border-radius:14px;padding:20px 22px;margin:14px 0}
.btn{display:inline-block;background:#FD3753;color:#fff;border:0;border-radius:10px;padding:11px 20px;font-weight:700;font-size:15px;cursor:pointer;text-decoration:none}
.btn.k{background:#222}.btn.o{background:#fff;color:#FD3753;border:1.5px solid #FD3753}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px}
.slot{background:#fff;border:1px solid #eee;border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:8px}
.slot .th{height:130px;border-radius:8px;background:#f4f4f4 center/cover no-repeat;display:flex;align-items:center;justify-content:center;color:#999;font-size:12px}
.tag{display:inline-block;font-size:11px;font-weight:700;padding:3px 8px;border-radius:6px}
.t-upload{background:#e3f5ee;color:#00785f}.t-excel{background:#e8eefc;color:#2a4fb5}.t-folder{background:#f1ecff;color:#5b3fb5}.t-missing{background:#ffe9ec;color:#d31831}
.muted{color:#888;font-size:13px}select,input[type=file]{font-size:14px}
.row{display:flex;gap:12px;align-items:center;flex-wrap:wrap}
"""

PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>NoBroker brochure maker</title><style>{{ css }}</style></head><body>
<header><b>NoBroker</b> Resale brochure maker</header><main>{{ body|safe }}</main></body></html>"""

def page(body, **kw):
    return render_template_string(PAGE, css=CSS, body=render_template_string(body, **kw))

def job_dir(jid):
    if not re.fullmatch(r"[a-f0-9]{12}", jid): abort(404)
    d = JOBS / jid
    if not (d / "data.xlsx").exists(): abort(404)
    return d

@app.get("/")
def home():
    jobs = sorted(JOBS.glob("*/data.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)[:10] if JOBS.exists() else []
    recent = [(p.parent.name, (p.parent / "name.txt").read_text() if (p.parent / "name.txt").exists() else p.parent.name) for p in jobs]
    return page("""
<h1>Make a society brochure</h1><p class="muted">1. Fill the input Excel &nbsp;2. Upload it here &nbsp;3. Add any missing images &nbsp;4. Generate the PDF</p>
<div class="card"><form method="post" action="/new" enctype="multipart/form-data" class="row">
<input type="file" name="xlsx" accept=".xlsx" required> <button class="btn">Upload Excel</button>
<a class="btn o" href="/template">Download blank input Excel</a></form>
<p class="muted">Optional: a .zip is not needed. Images can be links in the Excel's <b>images</b> sheet, or uploaded on the next screen.</p></div>
<h2>Or start from a builder brochure</h2><div class="card">
<form method="post" action="/import" enctype="multipart/form-data">
<div class="row"><input name="name" placeholder="Building name, e.g. Raymond Ten X Habitat" size="38"> <input name="city" placeholder="City (optional)" size="14"></div>
<p class="muted">Search the web for the brochure, <b>or</b> paste a PDF link, <b>or</b> upload the PDF:</p>
<div class="row"><input name="url" placeholder="https://.../brochure.pdf" size="38"> <input type="file" name="pdf" accept=".pdf"></div>
<p class="row"><label><input type="radio" name="mode" value="all" checked> Import everything</label>
<label><input type="radio" name="mode" value="plans"> Only floor plans, carpet areas and masterplan</label></p>
<p class="row"><label>Add to my Excel (optional, keeps my units and prices): <input type="file" name="into" accept=".xlsx"></label></p>
<button class="btn">Import brochure</button></form>
<p class="muted">Builder brochures are copyrighted: use them with permission. Web search needs SERPER_API_KEY, GOOGLE_API_KEY+GOOGLE_CX or BRAVE_API_KEY on this computer (DuckDuckGo is tried without a key).</p></div>
{% if recent %}<h2>Recent</h2><div class="card">{% for j, n in recent %}<div><a href="/job/{{ j }}">{{ n }}</a></div>{% endfor %}</div>{% endif %}
""", recent=recent)

@app.get("/template")
def template():
    if not TEMPLATE_XLSX.exists():
        import make_input_template; make_input_template.main()
    return send_file(TEMPLATE_XLSX, as_attachment=True)

@app.post("/new")
def new():
    f = request.files.get("xlsx")
    if not f or not f.filename.lower().endswith(".xlsx"): return redirect("/")
    jid = uuid.uuid4().hex[:12]; d = JOBS / jid; (d / "uploads").mkdir(parents=True)
    f.save(d / "data.xlsx")
    return redirect(url_for("job", jid=jid))

@app.post("/import")
def import_brochure():
    import import_builder as IB
    name = request.form.get("name", "").strip(); city = request.form.get("city", "").strip(); url = request.form.get("url", "").strip() or None
    mode = request.form.get("mode", "all"); f = request.files.get("pdf"); into = request.files.get("into")
    if not (name or url or (f and f.filename)): return page("<h1>Give a building name, a link or a PDF</h1><a class='btn' href='/'>Back</a>")
    jid = uuid.uuid4().hex[:12]; d = JOBS / jid; (d / "uploads").mkdir(parents=True); log = []
    try:
        pdf = None
        if f and f.filename:
            pdf = d / "source.pdf"; f.save(pdf)
        src_x = None
        if into and into.filename.lower().endswith(".xlsx"):
            src_x = d / "mine.xlsx"; into.save(src_x)
        xlsx, data, out = IB.run(name, city, pdf, url, "plans" if src_x else mode, src_x, d / "imp", log=log.append)
        for item in out.iterdir():
            if item.name == "images": shutil.copytree(item, d / "images", dirs_exist_ok=True)
        shutil.copy(xlsx, d / "data.xlsx")
        if (out / "import_report.txt").exists(): shutil.copy(out / "import_report.txt", d / "import_report.txt")
    except Exception as e:
        shutil.rmtree(d, ignore_errors=True)
        return page("<h1>Import did not work</h1><div class='card'>{{ e }}</div><pre class='muted'>{{ log }}</pre><a class='btn' href='/'>Back</a>", e=str(e), log="\n".join(log))
    return redirect(url_for("job", jid=jid))

@app.get("/job/<jid>/report")
def import_report(jid):
    d = job_dir(jid); r = d / "import_report.txt"
    if not r.exists(): abort(404)
    return page("<h1>Import report</h1><pre class='card'>{{ t }}</pre><a class='btn' href='/job/{{ jid }}'>Back</a>", t=r.read_text(encoding="utf-8"), jid=jid)

@app.get("/job/<jid>")
def job(jid):
    d = job_dir(jid)
    try:
        ctx, img = B.load(d / "data.xlsx", uploads=d / "uploads")
    except Exception as e:
        return page("<h1>Could not read the Excel</h1><div class='card'>{{ e }}</div><a class='btn' href='/'>Back</a>", e=repr(e))
    (d / "name.txt").write_text(str(ctx["s"].get("name") or "Untitled society"))
    rep = img.report(); pages = {}
    order = ["Cover", "The society", "Masterplan & connectivity", "Lifestyle & amenities"]
    for pl in ctx["plans"]: order += [f"{pl['type']} layout", f"{pl['type']} details"]
    order += ["Similar societies", "Thank you"]
    rep.sort(key=lambda r: order.index(r["page"]) if r["page"] in order else 99)
    for r in rep: pages.setdefault(r["page"], []).append(r)
    miss = sum(1 for r in rep if not r["source"])
    return page("""
<h1>{{ name }}</h1><p class="muted">{{ units }} homes · {{ types }} · {{ miss }} of {{ total }} image slots empty</p>
<form method="post" action="/job/{{ jid }}/upload" enctype="multipart/form-data">
{% for pg, slots in pages.items() %}<h2>{{ pg }}</h2><div class="grid">{% for r in slots %}<div class="slot">
<div class="th" {% if r.source %}style="background-image:url('/job/{{ jid }}/img/{{ r.slot }}')"{% endif %}>{% if not r.source %}no image yet{% endif %}</div>
<b>{{ r.label }}</b>
<span>{% if r.source == 'upload' %}<span class="tag t-upload">Uploaded</span>{% elif r.source == 'excel' %}<span class="tag t-excel">From Excel link</span>{% elif r.source == 'folder' %}<span class="tag t-folder">From images folder</span>{% else %}<span class="tag t-missing">Missing</span>{% endif %}
<span class="muted"> {{ r.slot }}</span></span>
<input type="file" name="{{ r.slot }}" accept="image/*"></div>{% endfor %}</div>{% endfor %}
<p class="row" style="margin-top:22px"><button class="btn k">Save uploaded images</button></p></form>
<div class="card"><form method="post" action="/job/{{ jid }}/build" class="row">
<label>Design <select name="style">{% for st in styles %}<option {{ 'selected' if st == 'signature' }}>{{ st }}</option>{% endfor %}</select></label>
<button class="btn">Generate brochure PDF</button>
<button class="btn o" formaction="/job/{{ jid }}/html">Download editable HTML (zip)</button><span class="muted">Empty slots print as a placeholder.</span></form></div>
<p><a href="/">Start another society</a>{% if has_report %} · <a href="/job/{{ jid }}/report">What the import found</a>{% endif %}</p>
""", jid=jid, name=ctx["s"].get("name") or "Untitled society", units=ctx["units_count"],
        types=", ".join(p["type"] for p in ctx["plans"]) or "no layout types", miss=miss, total=len(rep), has_report=(d / "import_report.txt").exists(), pages=pages, styles=B.STYLES)

@app.post("/job/<jid>/upload")
def upload(jid):
    d = job_dir(jid); up = d / "uploads"; up.mkdir(exist_ok=True)
    for slot, f in request.files.items():
        if not f or not f.filename or not SLOT_RE.fullmatch(slot): continue
        ext = Path(f.filename).suffix.lower()
        if ext not in OK_EXT: continue
        for old in up.glob(slot + ".*"): old.unlink()
        f.save(up / (slot + ext))
    return redirect(url_for("job", jid=jid))

@app.get("/job/<jid>/img/<slot>")
def slot_img(jid, slot):
    d = job_dir(jid)
    if not SLOT_RE.fullmatch(slot): abort(404)
    _, img = B.load(d / "data.xlsx", uploads=d / "uploads")
    uri = img.status.get(slot, (None, None, None, ""))[3]
    if not uri or not uri.startswith("file://"): abort(404)
    p = Path(unquote(urlparse(uri).path)).resolve()
    allowed = [d.resolve(), (ROOT / "output" / ".image_cache").resolve()]
    if not any(str(p).startswith(str(a)) for a in allowed) or p.suffix.lower() not in OK_EXT: abort(403)
    return send_file(p)

@app.post("/job/<jid>/build")
def build_pdf(jid):
    d = job_dir(jid); style = request.form.get("style", "signature")
    if style not in B.STYLES: abort(400)
    ctx, _ = B.load(d / "data.xlsx", uploads=d / "uploads")
    name = re.sub(r"[^A-Za-z0-9]+", "_", str(ctx["s"].get("name") or "brochure")).strip("_")
    pdf = B.render(ctx, d / f"{name}_{style}", style)
    return send_file(pdf, as_attachment=True, download_name=pdf.name)

@app.post("/job/<jid>/html")
def build_html(jid):
    d = job_dir(jid); style = request.form.get("style", "signature")
    if style not in B.STYLES: abort(400)
    ctx, _ = B.load(d / "data.xlsx", uploads=d / "uploads")
    name = re.sub(r"[^A-Za-z0-9]+", "_", str(ctx["s"].get("name") or "brochure")).strip("_") + f"_{style}_html"
    out = d / name
    if out.exists(): shutil.rmtree(out)
    B.export_html(ctx, out, style)
    z = shutil.make_archive(str(out), "zip", d, name)
    return send_file(z, as_attachment=True, download_name=Path(z).name)

if __name__ == "__main__":
    JOBS.mkdir(parents=True, exist_ok=True)
    app.run(host="127.0.0.1", port=int(sys.argv[1]) if len(sys.argv) > 1 else 5000, debug=False)
