#!/usr/bin/env python3
"""Excel (+ images) -> society-level resale brochure (PDF).

Usage:
  python3 brochure/build.py data.xlsx [-o output/name] [--style signature|rounded|sharp|...|all]

Images: every picture in the brochure is a named SLOT (see image_slots()). For each slot the
builder looks, in order, at:
  1. a link or file path typed in the Excel (URL, Google Drive / Dropbox share link, or a path),
  2. a file named after the slot in an `images/` folder next to the Excel (e.g. images/cover.jpg,
     images/2bhk_layout.png), which is how manual uploads work,
  3. otherwise the slot shows a placeholder and is listed as missing.

Sheets: society (key,value) | units | floor_plans | amenities | location | highlights | features |
gallery | nearby. Only society and units are required. See README.md for columns."""
import argparse, base64, hashlib, io, json, mimetypes, re, statistics, subprocess, urllib.request
from collections import Counter, OrderedDict
from pathlib import Path
import openpyxl
from jinja2 import Environment, FileSystemLoader

HERE = Path(__file__).parent
STYLES = ("signature", "rounded", "sharp", "wave", "column", "minimal", "chevron", "arc", "numeral", "organic", "angular", "fold")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg")

# ---------------------------------------------------------------- helpers
def rows(wb, name):
    if name not in wb.sheetnames: return []
    it = wb[name].iter_rows(values_only=True)
    try: head = [str(h).strip() if h is not None else "" for h in next(it)]
    except StopIteration: return []
    return [dict(zip(head, r)) for r in it if any(v not in (None, "") for v in r)]

def price(lac):
    if lac in (None, ""): return ""
    lac = float(lac)
    if lac >= 100:
        s = f"{lac/100:.2f}".rstrip("0").rstrip("."); return f"₹{s} Cr"
    return f"₹{lac:.0f} L"

def num(v):
    try: return float(v)
    except (TypeError, ValueError): return None

def slug(t):
    return re.sub(r"[^a-z0-9]+", "", str(t).lower()) or "type"

def emi(avg_lac, c):
    e = c.get("emi", {}); r = e.get("rate", 8.5) / 1200; n = e.get("years", 20) * 12
    loan = avg_lac * 1e5 * e.get("ltv", 0.8); m = loan * r * (1 + r) ** n / ((1 + r) ** n - 1)
    return f"₹{m/1000:.0f}K" if m < 1e5 else f"₹{m/1e5:.2f} L"

def mins(t):
    try: return float(str(t).split()[0])
    except (ValueError, IndexError): return 999

# ---------------------------------------------------------------- images
def direct_link(url):
    """Turn common share links into direct-download links."""
    m = re.search(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?(?:export=\w+&)?id=)([\w-]+)", url)
    if m: return f"https://drive.google.com/uc?export=download&id={m.group(1)}"
    if "dropbox.com" in url: return re.sub(r"([?&])dl=0", r"\1dl=1", url) if "dl=0" in url else url + ("&" if "?" in url else "?") + "dl=1"
    return url

class Images:
    """Resolves image slots: Excel value (URL/path) -> images/<slot>.* -> placeholder."""
    def __init__(self, base, cache=None, uploads=None, links=None):
        self.base = base
        self.uploads = Path(uploads) if uploads else None
        self.folders = [base / "images"]
        self.links = links or {}      # slot -> value from the Excel `images` sheet
        self.cache = cache or (HERE.parent / "output" / ".image_cache")
        self.status = OrderedDict()   # slot -> (label, page, source or "")

    def _fetch(self, url):
        self.cache.mkdir(parents=True, exist_ok=True)
        key = hashlib.sha1(url.encode()).hexdigest()[:16]
        for f in self.cache.glob(key + ".*"): return f
        try:
            req = urllib.request.Request(direct_link(url), headers={"User-Agent": "Mozilla/5.0 brochure-builder"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data, ctype = r.read(), r.headers.get("Content-Type", "").split(";")[0]
            if not ctype.startswith("image/"):
                print(f"  ! {url} did not return an image ({ctype or 'unknown type'}); is the link public?"); return None
            ext = mimetypes.guess_extension(ctype) or ".jpg"
            f = self.cache / (key + ext); f.write_bytes(data); return f
        except Exception as e:
            print(f"  ! could not download {url}: {e}"); return None

    def _from_value(self, v):
        v = str(v).strip()
        if v.startswith("data:"): return v
        if v.startswith(("http://", "https://")):
            f = self._fetch(v); return f.resolve().as_uri() if f else ""
        f = (self.base / v).resolve()
        return f.as_uri() if f.exists() else ""

    def _from_folder(self, slot, folders=None):
        for d in (folders or self.folders):
            for ext in IMG_EXT:
                for f in (d / (slot + ext), d / (slot + ext.upper())):
                    if f.exists(): return f.resolve().as_uri()
        return ""

    def get(self, slot, value=None, label=None, page=""):
        """Order: uploaded in the app > `images` sheet link > link/path in the other sheets > images/<slot>.*"""
        uri, src = "", ""
        if self.uploads:
            uri = self._from_folder(slot, [self.uploads]); src = "upload" if uri else ""
        for v in (self.links.get(slot), value):
            if not uri and v not in (None, ""):
                uri = self._from_value(v); src = "excel" if uri else ""
        if not uri:
            uri = self._from_folder(slot); src = "folder" if uri else ""
        self.status[slot] = (label or slot, page, src, uri)
        return uri

    def missing(self):
        return [(s, l, p) for s, (l, p, src, _) in self.status.items() if not src]

    def report(self):
        return [dict(slot=s, label=l, page=p, source=src, uri=u) for s, (l, p, src, u) in self.status.items()]

def qr_data_uri(text):
    try:
        import qrcode
    except ImportError:
        return ""
    q = qrcode.QRCode(border=1, box_size=10); q.add_data(text); q.make(fit=True)
    buf = io.BytesIO(); q.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

def portrait(uri, region):
    """Maps and floor plans: turn landscape pictures upright and size the sheet to the picture so it fills the page.
    Returns (uri, inline style for the box). region = (x, y, w, h) of the area on the page."""
    from urllib.parse import urlparse, unquote
    rx, ry, rw, rh = region
    full = f"left:{rx}px;top:{ry}px;width:{rw}px;height:{rh}px"
    if not uri or not uri.startswith("file://"): return uri, full
    try:
        from PIL import Image
        src = Path(unquote(urlparse(uri).path)); im = Image.open(src); w, h = im.size
        if w > h * 1.08:
            out = HERE.parent / "output" / ".image_cache" / (hashlib.sha1(str(src).encode()).hexdigest()[:16] + "_up.png")
            out.parent.mkdir(parents=True, exist_ok=True); im.convert("RGB").rotate(-90, expand=True).save(out); uri = out.as_uri(); w, h = h, w
        ar = w / h; bw = min(rw, rh * ar); bh = bw / ar
        if bh > rh: bh = rh; bw = bh * ar
        bw, bh = round(bw), round(bh)
        return uri, f"left:{round(rx + (rw - bw) / 2)}px;top:{round(ry + (rh - bh) / 2)}px;width:{bw}px;height:{bh}px"
    except Exception:
        return uri, full

# ---------------------------------------------------------------- amenity icons (Tabler, MIT)
ICON_RULES = [("fire", "fire-extinguisher"), ("safety", "fire-extinguisher"), ("child", "horse-toy"), ("kid", "horse-toy"),
              ("play", "horse-toy"), ("jog", "run"), ("run", "run"), ("track", "run"), ("gym", "barbell"), ("fitness", "barbell"),
              ("indoor", "ball-basketball"), ("basket", "ball-basketball"), ("swim", "swimming"), ("pool", "swimming"),
              ("yoga", "yoga"), ("meditat", "yoga"), ("cricket", "cricket"), ("tennis", "ball-tennis"), ("football", "ball-football"),
              ("cycl", "bike"), ("skat", "skateboarding"), ("library", "books"), ("club", "building-community"),
              ("garden", "plant-2"), ("park", "trees"), ("music", "music"), ("dance", "music"), ("art", "palette"),
              ("senior", "old"), ("reflex", "walk"), ("walk", "walk"), ("hammock", "trees"), ("butterfly", "butterfly"),
              ("party", "confetti"), ("security", "shield-check"), ("power", "bolt"), ("lift", "elevator"),
              ("lounge", "sofa"), ("karate", "karate"), ("martial", "karate")]

def icon_svg(name, color="#FD3752", width=1.5):
    f = HERE / "assets" / "signature" / "icons" / f"{name}.svg"
    if not f.exists(): f = HERE / "assets" / "signature" / "icons" / "star.svg"
    s = f.read_text().replace("currentColor", color).replace('stroke-width="2"', f'stroke-width="{width}"')
    return re.sub(r'class="[^"]*"', "", s)

def amenity_icon(name):
    n = str(name).lower()
    for k, ic in ICON_RULES:
        if k in n: return icon_svg(ic)
    return icon_svg("star")

# ---------------------------------------------------------------- slots (single source of truth, used by the web app too)
def image_slots(plan_types, nearby_count=4):
    s = [("cover", "Cover photo (shown red-tinted)", "Cover"),
         ("society", "Society photo", "The society"),
         ("masterplan", "Masterplan / map with connectivity", "Masterplan & connectivity"),
         ("amenity_1", "Amenity photo 1 (square)", "Lifestyle & amenities"),
         ("amenity_2", "Amenity photo 2 (round)", "Lifestyle & amenities"),
         ("amenity_3", "Amenity photo 3", "Lifestyle & amenities"),
         ("connectivity", "Connectivity / neighbourhood photo", "Lifestyle & amenities")]
    for t in plan_types:
        k = slug(t)
        s.append((f"{k}_layout", f"{t} floor plan / layout", f"{t} layout"))
        for i in (1, 2, 3): s.append((f"{k}_photo_{i}", f"{t} home photo {i}", f"{t} details"))
    for i in range(1, nearby_count + 1): s.append((f"nearby_{i}", f"Similar society {i} photo", "Similar societies"))
    s.append(("thankyou", "Thank-you photo (shown red-tinted)", "Thank you"))
    return s

# ---------------------------------------------------------------- build
def load(xlsx, uploads=None):
    """Read the workbook and resolve every image. Returns (context, Images)."""
    xlsx = Path(xlsx); base = xlsx.parent
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    links = {str(r["slot"]).strip(): r.get("link_or_file") for r in rows(wb, "images") if r.get("slot")}
    img = Images(base, uploads=uploads, links=links)
    s = {str(r["key"]).strip(): r["value"] for r in rows(wb, "society") if r.get("key")}
    for k in ("tagline", "about_society", "developer", "address", "nearby_note", "locality", "city", "name"): s.setdefault(k, "")
    c = json.loads((HERE / "nobroker_content.json").read_text())

    units = [u for u in rows(wb, "units") if str(u.get("status") or "available").lower() == "available"]
    for u in units:
        u["price_lac"] = num(u.get("price_lac")); u["area_sqft"] = int(num(u.get("area_sqft")) or 0)
        u["price_fmt"] = price(u["price_lac"]); u["facing"] = u.get("facing") or "–"
        u["floor"] = int(num(u.get("floor")) or 0) or "–"; u["tower"] = u.get("tower") or ""; u["parking"] = u.get("parking") or ""
        u["floor_plan_type"] = u.get("floor_plan_type") or (f"{int(num(u.get('bhk')))} BHK" if num(u.get("bhk")) else "Homes")
    has_tower = any(u["tower"] for u in units); has_parking = any(u["parking"] for u in units)
    meta = {str(f["floor_plan_type"]): f for f in rows(wb, "floor_plans") if f.get("floor_plan_type")}
    gallery_rows = [r for r in rows(wb, "gallery") if r.get("image")]

    groups = OrderedDict()
    for u in units: groups.setdefault(str(u["floor_plan_type"]), []).append(u)
    for t in meta: groups.setdefault(t, [])      # a layout from the floor_plans sheet shows even before we have listings for it
    plans = []
    for t, us in groups.items():
        m = meta.get(t, {}); k = slug(t)
        us = sorted(us, key=lambda u: (u["price_lac"] or 0, str(u["tower"]), str(u["floor"])))
        ar = [u["area_sqft"] for u in us if u["area_sqft"]]; pr = [u["price_lac"] for u in us if u["price_lac"]]
        fl = [u["floor"] for u in us if isinstance(u["floor"], int)]
        fc = Counter(u["facing"] for u in us if u["facing"] != "–"); total = sum(fc.values()) or 1
        rng = lambda a, f=str: (f"{f(min(a))}–{f(max(a))}" if a and min(a) != max(a) else (f(a[0]) if a else "–"))
        pk = Counter(str(u["parking"]) for u in us if u["parking"])
        avg = statistics.mean(pr) if pr else 0
        # the one-tab form gives totals per home type (homes available, price from/to), not a list of single homes
        hm = int(num(m.get("homes_available")) or 0); pmn = num(m.get("price_min_lac")); pmx = num(m.get("price_max_lac"))
        agg = (not us) and bool(hm or pmn or pmx)
        if agg and (pmn or pmx): pr = [pmn or pmx, pmx or pmn]; avg = statistics.mean(pr)
        ftxt = str(m.get("facing_text") or "").strip()
        bhk = int(num(m.get("bhk")) or (num(us[0].get("bhk")) if us else 0) or 0)
        photos = []
        for i in (1, 2, 3):
            fallback = gallery_rows[(len(plans) + i - 1) % len(gallery_rows)]["image"] if gallery_rows else None
            photos.append(img.get(f"{k}_photo_{i}", m.get(f"photo_{i}") or fallback, f"{t} home photo {i}", f"{t} details"))
        carpet = m.get("carpet_sqft") or rng(ar)
        plans.append(dict(
            type=t, slug=k, bhk=bhk, plan_image=img.get(f"{k}_layout", m.get("plan_image"), f"{t} floor plan / layout", f"{t} layout"),
            photos=photos, carpet=f"{carpet}", builtup=f"{m.get('builtup_sqft')}" if m.get("builtup_sqft") else "",
            rooms=[[x.strip() for x in r.split("|")] for r in str(m.get("rooms") or "").split(";") if r.strip()],
            vastu=m.get("vastu") or "", units=us, parking=pk.most_common(), high_floor=sum(1 for f in fl if f >= 20),
            emi=emi(avg, c) if avg else "–",
            saving=(lambda v: f"₹{v:.1f} L" if v < 100 else price(v))(avg * c.get("brokerage_rate", 0.01)) if avg else "–",
            area_label=rng(ar) if ar else (str(carpet) if m.get("carpet_sqft") else "–"), floors=rng(fl), avg_price=price(avg) if pr else "–",
            pmin=price(min(pr)) if pr else "–", pmax=price(max(pr)) if pr else "–",
            price_range=(f"{price(min(pr))} – {price(max(pr))}" if pr and min(pr) != max(pr) else (price(pr[0]) if pr else "–")),
            avg_pos=(round(100 * (avg - min(pr)) / (max(pr) - min(pr))) if pr and max(pr) != min(pr) else 50),
            facing=[(f, v, round(100 * v / total)) for f, v in fc.most_common()],
            count=len(us) or (hm if agg else 0), facing_text=ftxt, pmin_lac=min(pr) if pr else 0,
            top_facing=fc.most_common(1)[0][0] if fc else ((re.split(r"[,;/]", ftxt)[0].strip() or "–") if ftxt else "–")))
    for pl in plans: pl["why"] = why_buy(pl, meta.get(pl["type"], {}))
    plans.sort(key=lambda p: (p["bhk"], p["type"]))

    # society-level images
    s["cover_image"] = img.get("cover", s.get("cover_image") or s.get("hero_image"), "Cover photo", "Cover")
    s["hero_image"] = img.get("society", s.get("hero_image") or s.get("cover_image"), "Society photo", "The society") or s["cover_image"]
    s["site_plan_image"] = img.get("masterplan", s.get("site_plan_image") or s.get("location_map"), "Masterplan / map", "Masterplan & connectivity")
    s["back_image"] = img.get("thankyou", s.get("back_image"), "Thank-you photo", "Thank you")
    s["site_plan_image"], s["mp_style"] = portrait(s["site_plan_image"], (40, 240, 714, 826))
    for pl in plans: pl["plan_image"], pl["plan_style"] = portrait(pl["plan_image"], (40, 226, 714, 840))
    for k in ("developer_logo", "society_logo", "location_map"):
        s[k] = Images(base)._from_value(s[k]) if s.get(k) else ""

    amen = OrderedDict(); amen_photos = []
    for a in rows(wb, "amenities"):
        if not a.get("name"): continue
        amen.setdefault(a.get("category") or "Amenities", []).append(a["name"])
        if a.get("image"): amen_photos.append(dict(name=a["name"], value=a["image"]))
    # numbered amenity slots for the signature page; the Excel `image` column fills them in order
    amen_slot_imgs = []
    for i in (1, 2, 3):
        v = amen_photos[i - 1] if i <= len(amen_photos) else None
        amen_slot_imgs.append(dict(name=v["name"] if v else "", image=img.get(f"amenity_{i}", v["value"] if v else None, f"Amenity photo {i}", "Lifestyle & amenities")))
    s["connectivity_image"] = img.get("connectivity", s.get("connectivity_image") or (amen_photos[3]["value"] if len(amen_photos) > 3 else None), "Connectivity photo", "Lifestyle & amenities")
    resolved_amen = [dict(name=p["name"], image=Images(base)._from_value(p["value"])) for p in amen_photos]
    resolved_amen = [p for p in resolved_amen if p["image"]]
    cats = list(amen.items())
    if len(cats) > 3: cats = cats[:2] + [("More", [a for _, v in cats[2:] for a in v])]
    used, amen_rows = set(), []
    for kk, v in cats:
        ph = [p for p in resolved_amen if p["name"] in v]
        used.update(p["name"] for p in ph); amen_rows.append(dict(cat=kk, names=v, photos=ph))
    spare = [p for p in resolved_amen if p["name"] not in used]
    for r in amen_rows:
        if not r["photos"] and spare: r["photos"].append(spare.pop(0))

    location = OrderedDict()
    for r in rows(wb, "location"):
        if r.get("name"): location.setdefault(r.get("category") or "Nearby", []).append(dict(name=r["name"], time=r.get("time", "")))
    features = [dict(title=r["title"], text=r.get("text", "")) for r in rows(wb, "features") if r.get("title")]
    gallery = [dict(image=Images(base)._from_value(r["image"]), caption=r.get("caption", "")) for r in gallery_rows]
    gallery = [g for g in gallery if g["image"]]
    highlights = [(str(r["value"]), r.get("label", "")) for r in rows(wb, "highlights") if r.get("value") not in (None, "")]
    if not highlights:
        for kk, v, l in [("project_size_acres", "", "acres"), ("towers", "", "towers"), ("total_apartments", "", "apartments"), ("open_space_pct", "%", "open space")]:
            if s.get(kk): highlights.append((f"{s[kk]}{v}", l))
    nearby = []
    for i, n in enumerate(rows(wb, "nearby"), 1):
        if not n.get("name"): continue
        rs = []
        for b in (1, 2, 3, 4, 5):
            cnt = n.get(f"count_{b}bhk"); frm = num(n.get(f"from_{b}bhk_lac")); med = num(n.get(f"median_{b}bhk_lac"))
            start = frm if frm else (med * 0.75 if med else None)  # 25% below median when only the median is given
            if cnt or start: rs.append(dict(bhk=b, count=int(cnt or 0), price=price(start) if start else "–"))
        # which BHK prices the card shows: column show_bhk (e.g. "2,3,4"), else 2 and 3 BHK (max 3 per card)
        want = [int(x) for x in re.findall(r"\d", str(n.get("show_bhk") or ""))] or [2, 3]
        pick = [r for r in rs if r["bhk"] in want][:3]
        if n.get("show_bhk"): pick = [next((r for r in rs if r["bhk"] == b), dict(bhk=b, count=0, price="–")) for b in sorted(set(want))][:3]
        rs = pick or rs[:3]
        nearby.append(dict(name=n["name"], locality=n.get("locality", ""), rows=rs,
                           image=img.get(f"nearby_{i}", n.get("image"), f"Similar society {i} photo", "Similar societies")))

    allloc = [dict(cat=kk, **i) for kk, v in location.items() for i in v]
    nearest = min(allloc, key=lambda i: mins(i["time"])) if allloc else None
    allp = [u["price_lac"] for u in units if u["price_lac"]] + [p["pmin_lac"] for p in plans if not p["units"] and p["pmin_lac"]]; alla = [u["area_sqft"] for u in units if u["area_sqft"]]
    bhks = sorted(({int(num(u.get("bhk")) or 0) for u in units} | {int(num(m.get("bhk")) or 0) for m in meta.values()}) - {0})
    cover_bhk = ((" & ".join(map(str, bhks)) if len(bhks) <= 2 else f"{bhks[0]}–{bhks[-1]}") + " BHK") if bhks else ""
    amen_flat = [a for v in amen.values() for a in v]
    ctx = dict(
        s=s, c=c, highlights=highlights[:7], amen_rows=amen_rows, amen_flat=amen_flat, amen_slots=amen_slot_imgs,
        amen_icons=[(a, amenity_icon(a)) for a in amen_flat[:8]], icon=icon_svg,
        nearest=nearest, close_by=[min(v, key=lambda i: mins(i["time"])) | {"cat": kk} for kk, v in location.items()][:5],
        features=features[:4], gallery=gallery[:3], amenities=amen, amen_count=sum(len(v) for v in amen.values()),
        location=location, plans=plans, nearby=nearby, cover_bhk=cover_bhk, units_count=len(units) + sum(p["count"] for p in plans if not p["units"]),
        from_price=price(min(allp)) if allp else "", area_range=(f"{min(alla)}–{max(alla)}" if alla else ""),
        has_tower=has_tower, has_parking=has_parking, qr=qr_data_uri(s.get("qr_url") or c.get("qr_url", "https://www.nobroker.in/")))
    return ctx, img

def render(ctx, out_stem, style="signature", keep_html=False):
    html = Environment(loader=FileSystemLoader([HERE / "templates" / style, HERE / "templates"])).get_template("brochure.html.j2").render(**ctx)
    out_stem = Path(out_stem); out_stem.parent.mkdir(parents=True, exist_ok=True)
    page = HERE / "templates" / style / f"_{out_stem.name}.html"; page.write_text(html, encoding="utf-8")
    pdf = out_stem.with_suffix(".pdf")
    try: subprocess.run(["node", str(HERE / "render_pdf.js"), str(page), str(pdf)], check=True)
    finally:
        if not keep_html: page.unlink(missing_ok=True)
    return pdf

def export_html(ctx, out_dir, style="signature"):
    """Self-contained, editable copy: out_dir/brochure.html + style.css + autofit.js + assets/ + images/.
    Edit any text in brochure.html, then: python3 brochure/html_to_pdf.py out_dir/brochure.html"""
    import shutil
    from urllib.parse import urlparse, unquote
    out = Path(out_dir); (out / "images").mkdir(parents=True, exist_ok=True)
    if (out / "assets").exists(): shutil.rmtree(out / "assets")
    shutil.copytree(HERE / "assets", out / "assets")
    (out / "fonts").mkdir(exist_ok=True)
    for f in (HERE / "fonts").glob("*.woff2"): shutil.copy(f, out / "fonts" / f.name)
    tdir = HERE / "templates" / style
    for f in ("style.css", "autofit.js"):
        if (tdir / f).exists(): (out / f).write_text((tdir / f).read_text().replace("../../fonts/", "fonts/").replace("../../assets/", "assets/"))
    html = Environment(loader=FileSystemLoader([tdir, HERE / "templates"])).get_template("brochure.html.j2").render(**ctx, A="assets/")
    def local(m):
        src = Path(unquote(urlparse(m.group(1)).path))
        if not src.exists(): return m.group(0)
        dst = out / "images" / (hashlib.sha1(str(src).encode()).hexdigest()[:10] + src.suffix.lower())
        shutil.copy(src, dst); return f'src="images/{dst.name}"'
    html = re.sub(r'src="(file://[^"]+)"', local, html)
    (out / "brochure.html").write_text(html, encoding="utf-8")
    return out / "brochure.html"

def why_buy(pl, m):
    """Three short reasons to buy this layout. The floor_plans sheet column why_buy (separate with ;) wins."""
    own = [x.strip() for x in str(m.get("why_buy") or "").split(";") if x.strip()]
    if own: return own[:3]
    out, f = [], pl.get("top_facing") or "–"
    if f != "–": out.append(f"Mostly {f} facing" + (", bright with morning sun" if f.lower().replace("-", " ") in ("east", "north east") else ", good light and cross ventilation"))
    if pl.get("high_floor"): out.append(f"{pl['high_floor']} homes on floor 20 and up, with open views")
    if pl.get("vastu"): out.append("Vastu-friendly entrance and room placement")
    if pl.get("area_label") and "–" in str(pl["area_label"]): out.append(f"Sizes from {pl['area_label']} sq ft, pick what fits your family")
    if pl.get("parking"): out.append(f"Parking with the home ({pl['parking'][0][0]})")
    out.append("Verified owners and legal checks by NoBroker")
    return out[:3]

def build(xlsx, out_stem, style="signature", uploads=None, html=False):
    ctx, img = load(xlsx, uploads)
    pdf = render(ctx, out_stem, style)
    if html: print("editable html:", export_html(ctx, f"{out_stem}_html", style))
    miss = img.missing()
    print(f"wrote {pdf}" + (f"  ({len(miss)} image slot(s) still empty: {', '.join(s for s, _, _ in miss)})" if miss else ""))
    return pdf, miss

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("xlsx"); ap.add_argument("-o", default=None)
    ap.add_argument("--style", choices=STYLES + ("all",), default="signature", help="design style; all = every style")
    ap.add_argument("--html", action="store_true", help="also write an editable HTML+CSS folder next to the PDF")
    ap.add_argument("--images", default=None, help="extra folder of slot-named images (overrides nothing typed in Excel)")
    ap.add_argument("--batch", action="store_true", help="the file is the one-tab form (one column per society): make one PDF per society")
    a = ap.parse_args()
    if a.batch:
        import batch_input as B
        out = Path(a.o or "output/" + Path(a.xlsx).stem + "_batch"); work = out / "_societies"; work.mkdir(parents=True, exist_ok=True); done = []
        for soc in B.read_societies(a.xlsx):
            nm = B.safe_name(soc); x = B.write_legacy_xlsx(soc, work / f"{nm}.xlsx"); print(f"== {soc['index']}. {soc['v'].get('name')}")
            pdf, miss = build(x, out / f"{nm}_NoBroker_brochure", a.style if a.style != "all" else "signature", Path(a.images) if a.images else None, a.html)
            done.append(f"{soc['v'].get('name')}: {pdf.name}" + (f" ({len(miss)} pictures missing)" if miss else ""))
        (out / "report.txt").write_text("\n".join(done) + "\n"); print(f"\n{len(done)} brochures in {out}"); raise SystemExit
    for st in (STYLES if a.style == "all" else (a.style,)):
        build(a.xlsx, f"{a.o or 'output/' + Path(a.xlsx).stem}_{st}", st, Path(a.images) if a.images else None, a.html)
