#!/usr/bin/env python3
"""Excel -> society-level resale brochure (PDF).
Usage: python3 brochure/build.py data.xlsx [-o output/name] [--style rounded|sharp|all]
Sheets: society (key,value) | units | floor_plans | amenities | location | highlights | features | gallery | nearby
Only society and units are required. See README.md for columns."""
import argparse, json, statistics, subprocess
from collections import Counter, OrderedDict
from pathlib import Path
import openpyxl
from jinja2 import Environment, FileSystemLoader

HERE = Path(__file__).parent

def rows(wb, name):
    if name not in wb.sheetnames: return []
    it = wb[name].iter_rows(values_only=True)
    head = [str(h).strip() for h in next(it)]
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

def resolve(p, base):
    if not p: return ""
    p = str(p).strip()
    if p.startswith(("http://", "https://", "data:", "file://")): return p
    f = (base / p).resolve()
    return f.as_uri() if f.exists() else ""

def emi(avg_lac, c):
    e = c.get("emi", {}); r = e.get("rate", 8.5) / 1200; n = e.get("years", 20) * 12
    loan = avg_lac * 1e5 * e.get("ltv", 0.8); m = loan * r * (1 + r) ** n / ((1 + r) ** n - 1)
    return f"₹{m/1000:.0f}K" if m < 1e5 else f"₹{m/1e5:.2f} L"

STYLES = ("rounded", "sharp", "wave", "column", "minimal", "chevron", "arc", "numeral", "organic", "angular", "fold")

def build(xlsx, out_stem, style="rounded"):
    xlsx = Path(xlsx); base = xlsx.parent
    wb = openpyxl.load_workbook(xlsx, data_only=True)
    s = {str(r["key"]).strip(): r["value"] for r in rows(wb, "society")}
    for k in ("hero_image", "cover_image", "site_plan_image", "back_image", "developer_logo", "society_logo", "location_map"):
        s[k] = resolve(s.get(k), base)
    s["cover_image"] = s["cover_image"] or s["hero_image"]; s["hero_image"] = s["hero_image"] or s["cover_image"]
    for k in ("tagline", "about_society", "developer", "address", "nearby_note"): s.setdefault(k, "")
    c = json.loads((HERE / "nobroker_content.json").read_text())

    units = [u for u in rows(wb, "units") if str(u.get("status") or "available").lower() == "available"]
    for u in units:
        u["price_lac"] = num(u.get("price_lac")); u["area_sqft"] = int(num(u.get("area_sqft")) or 0)
        u["price_fmt"] = price(u["price_lac"]); u["facing"] = u.get("facing") or "–"
        u["floor"] = int(num(u.get("floor")) or 0) or "–"; u["tower"] = u.get("tower") or ""; u["parking"] = u.get("parking") or ""
    has_tower = any(u["tower"] for u in units); has_parking = any(u["parking"] for u in units)
    meta = {str(f["floor_plan_type"]): f for f in rows(wb, "floor_plans")}

    groups = OrderedDict()
    for u in units: groups.setdefault(str(u["floor_plan_type"]), []).append(u)
    plans = []
    for t, us in groups.items():
        m = meta.get(t, {})
        us = sorted(us, key=lambda u: (u["price_lac"] or 0, str(u["tower"]), str(u["floor"])))
        ar = [u["area_sqft"] for u in us if u["area_sqft"]]; pr = [u["price_lac"] for u in us if u["price_lac"]]
        fl = [u["floor"] for u in us if isinstance(u["floor"], int)]
        fc = Counter(u["facing"] for u in us if u["facing"] != "–"); total = sum(fc.values()) or 1
        rng = lambda a, f=str: (f"{f(min(a))}–{f(max(a))}" if a and min(a) != max(a) else (f(a[0]) if a else "–"))
        pk = Counter(str(u["parking"]) for u in us if u["parking"])
        avg = statistics.mean(pr) if pr else 0
        plans.append(dict(
            type=t, bhk=int(num(m.get("bhk")) or num(us[0].get("bhk")) or 0), plan_image=resolve(m.get("plan_image"), base),
            rooms=[[x.strip() for x in r.split("|")] for r in str(m.get("rooms") or "").split(";") if r.strip()],
            vastu=m.get("vastu") or "", units=us, parking=pk.most_common(), high_floor=sum(1 for f in fl if f >= 20),
            emi=emi(avg, c) if avg else '–',
            saving=(lambda v: f"₹{v:.1f} L" if v < 100 else price(v))(avg * c.get('brokerage_rate', 0.01)) if avg else '–',
            area_label=rng(ar), floors=rng(fl), avg_price=price(statistics.mean(pr)) if pr else "–",
            pmin=price(min(pr)) if pr else "–", pmax=price(max(pr)) if pr else "–",
            price_range=(f"{price(min(pr))} – {price(max(pr))}" if pr and min(pr) != max(pr) else (price(pr[0]) if pr else "–")),
            avg_pos=(round(100 * (statistics.mean(pr) - min(pr)) / (max(pr) - min(pr))) if pr and max(pr) != min(pr) else 50),
            facing=[(k, v, round(100 * v / total)) for k, v in fc.most_common()],
            top_facing=fc.most_common(1)[0][0] if fc else "–"))
    plans.sort(key=lambda p: (p["bhk"], p["type"]))

    amen = OrderedDict(); amen_photos = []
    for a in rows(wb, "amenities"):
        amen.setdefault(a.get("category") or "Amenities", []).append(a["name"])
        if resolve(a.get("image"), base): amen_photos.append(dict(name=a["name"], image=resolve(a["image"], base)))
    # amenities page: up to 3 rows (category + its photos); extra categories fold into the last row
    cats = list(amen.items())
    if len(cats) > 3: cats = cats[:2] + [("More", [a for _, v in cats[2:] for a in v])]
    used, amen_rows = set(), []
    for k, v in cats:
        ph = [p for p in amen_photos if p["name"] in v]
        used.update(p["name"] for p in ph); amen_rows.append(dict(cat=k, names=v, photos=ph))
    spare = [p for p in amen_photos if p["name"] not in used]
    for r in amen_rows:
        if not r["photos"] and spare: r["photos"].append(spare.pop(0))
    location = OrderedDict()
    for r in rows(wb, "location"): location.setdefault(r.get("category") or "Nearby", []).append(dict(name=r["name"], time=r.get("time", "")))
    features = [dict(title=r["title"], text=r.get("text", "")) for r in rows(wb, "features")]
    gallery = [dict(image=resolve(r.get("image"), base), caption=r.get("caption", "")) for r in rows(wb, "gallery") if resolve(r.get("image"), base)]
    highlights = [(str(r["value"]), r["label"]) for r in rows(wb, "highlights")]
    if not highlights:
        for k, v, l in [("project_size_acres", "", "acres"), ("towers", "", "towers"), ("total_apartments", "", "apartments"), ("open_space_pct", "%", "open space")]:
            if s.get(k): highlights.append((f"{s[k]}{v}", l))
    nearby = []
    for n in rows(wb, "nearby"):
        rs = []
        for b in (1, 2, 3, 4, 5):
            cnt = n.get(f"count_{b}bhk"); frm = num(n.get(f"from_{b}bhk_lac")); med = num(n.get(f"median_{b}bhk_lac"))
            # Starting price: given directly, else 25% below the median as briefed (definition to be confirmed)
            start = frm if frm else (med * 0.75 if med else None)
            if cnt or start: rs.append(dict(bhk=b, count=int(cnt or 0), price=price(start) if start else "–"))
        nearby.append(dict(name=n["name"], locality=n.get("locality", ""), image=resolve(n.get("image"), base), rows=rs))
    def mins(t):
        try: return float(str(t).split()[0])
        except (ValueError, IndexError): return 999
    allloc = [dict(cat=k, **i) for k, v in location.items() for i in v]
    nearest = min(allloc, key=lambda i: mins(i["time"])) if allloc else None

    allp = [u["price_lac"] for u in units if u["price_lac"]]; alla = [u["area_sqft"] for u in units if u["area_sqft"]]
    bhks = sorted({int(num(u.get("bhk")) or 0) for u in units} - {0})
    cover_bhk = (" & ".join(map(str, bhks)) + " BHK") if bhks else ""
    amen_count = sum(len(v) for v in amen.values())
    html = Environment(loader=FileSystemLoader([HERE / "templates" / style, HERE / "templates"])).get_template("brochure.html.j2").render(
        s=s, c=c, highlights=highlights[:6], amen_rows=amen_rows, amen_flat=[a for v in amen.values() for a in v], nearest=nearest, close_by=[min(v, key=lambda i: mins(i['time'])) | {'cat': k} for k, v in location.items()][:5], features=features[:4], gallery=gallery[:3], amenities=amen, amen_count=amen_count,
        location=location, plans=plans, nearby=nearby, cover_bhk=cover_bhk, units_count=len(units),
        from_price=price(min(allp)) if allp else "", area_range=(f"{min(alla)}–{max(alla)}" if alla else ""),
        has_tower=has_tower, has_parking=has_parking)
    out_stem = Path(out_stem); out_stem.parent.mkdir(parents=True, exist_ok=True)
    page = HERE / "templates" / style / f"_{out_stem.name}.html"; page.write_text(html, encoding="utf-8")
    pdf = out_stem.with_suffix(".pdf")
    try: subprocess.run(["node", str(HERE / "render_pdf.js"), str(page), str(pdf)], check=True)
    finally: page.unlink(missing_ok=True)
    print(f"wrote {pdf}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("xlsx"); ap.add_argument("-o", default=None)
    ap.add_argument("--style", choices=STYLES + ("all",), default="rounded", help="design style; all = every style")
    a = ap.parse_args()
    for st in (STYLES if a.style == "all" else (a.style,)):
        build(a.xlsx, f"{a.o or 'output/' + Path(a.xlsx).stem}_{st}", st)
