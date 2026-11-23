#!/usr/bin/env python3
"""Excel -> society-level resale brochure (PDF).
Usage: python3 brochure/build.py data.xlsx [-o output/name]
Sheets: society (key,value) | units | floor_plans | amenities | location | highlights | features | gallery | nearby
Only society and units are required. See README.md for columns."""
import argparse, json, statistics, subprocess
from collections import Counter, OrderedDict
from pathlib import Path
import openpyxl
from jinja2 import Environment, FileSystemLoader

HERE = Path(__file__).parent
CHUNK = 44          # units per "available homes" page (2 columns x 22)
INLINE_MAX = 10     # a type with <= this many units lists them on its details page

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

def build(xlsx, out_stem):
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
        chunks = [us[i:i + CHUNK] for i in range(0, len(us), CHUNK)] if len(us) > INLINE_MAX else []
        plans.append(dict(
            type=t, bhk=int(num(m.get("bhk")) or num(us[0].get("bhk")) or 0), plan_image=resolve(m.get("plan_image"), base),
            rooms=[[x.strip() for x in r.split("|")] for r in str(m.get("rooms") or "").split(";") if r.strip()],
            vastu=m.get("vastu") or "", units=us, inline=len(us) <= INLINE_MAX, chunks=chunks,
            area_label=rng(ar), floors=rng(fl), avg_price=price(statistics.mean(pr)) if pr else "–",
            pmin=price(min(pr)) if pr else "–", pmax=price(max(pr)) if pr else "–",
            price_range=(f"{price(min(pr))} – {price(max(pr))}" if pr and min(pr) != max(pr) else (price(pr[0]) if pr else "–")),
            avg_pos=(round(100 * (statistics.mean(pr) - min(pr)) / (max(pr) - min(pr))) if pr and max(pr) != min(pr) else 50),
            facing=[(k, v, round(100 * v / total)) for k, v in fc.most_common()],
            top_facing=fc.most_common(1)[0][0] if fc else "–"))
    plans.sort(key=lambda p: (p["bhk"], p["type"]))

    amen = OrderedDict()
    for a in rows(wb, "amenities"): amen.setdefault(a.get("category") or "Amenities", []).append(a["name"])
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
        med = num(n.get("median_2bhk_lac"))
        # Rule as briefed: starting 2 BHK price = 25% below the median (definition to be confirmed)
        nearby.append(dict(name=n["name"], locality=n.get("locality", ""), image=resolve(n.get("image"), base),
                           n2=n.get("count_2bhk") or 0, n3=n.get("count_3bhk") or 0, start=price(med * 0.75) if med else ""))

    allp = [u["price_lac"] for u in units if u["price_lac"]]; alla = [u["area_sqft"] for u in units if u["area_sqft"]]
    bhks = sorted({int(num(u.get("bhk")) or 0) for u in units} - {0})
    cover_bhk = (" & ".join(map(str, bhks)) + " BHK") if bhks else ""
    amen_count = sum(len(v) for v in amen.values())
    html = Environment(loader=FileSystemLoader(HERE / "templates")).get_template("brochure.html.j2").render(
        s=s, c=c, highlights=highlights[:6], features=features[:4], gallery=gallery[:3], amenities=amen, amen_count=amen_count,
        location=location, plans=plans, nearby=nearby, cover_bhk=cover_bhk, units_count=len(units),
        from_price=price(min(allp)) if allp else "", area_range=(f"{min(alla)}–{max(alla)}" if alla else ""),
        has_tower=has_tower, has_parking=has_parking)
    out_stem = Path(out_stem); out_stem.parent.mkdir(parents=True, exist_ok=True)
    page = HERE / "templates" / f"_{out_stem.name}.html"; page.write_text(html, encoding="utf-8")
    pdf = out_stem.with_suffix(".pdf")
    try: subprocess.run(["node", str(HERE / "render_pdf.js"), str(page), str(pdf)], check=True)
    finally: page.unlink(missing_ok=True)
    print(f"wrote {pdf}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("xlsx"); ap.add_argument("-o", default=None)
    a = ap.parse_args()
    build(a.xlsx, a.o or f"output/{Path(a.xlsx).stem}")
