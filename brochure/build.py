#!/usr/bin/env python3
"""Excel -> society-level resale brochure (HTML + PDF).
Usage: python3 brochure/build.py data.xlsx [-o output/name]
Sheets: society (key,value) | units | floor_plans | amenities | nearby
See sample_data/make_sample.py for the schema."""
import argparse, json, statistics, subprocess, sys
from collections import OrderedDict
from pathlib import Path
import openpyxl
from jinja2 import Environment, FileSystemLoader

HERE = Path(__file__).parent

def rows(ws):
    it = ws.iter_rows(values_only=True)
    head = [str(h).strip() for h in next(it)]
    for r in it:
        if any(v not in (None, "") for v in r):
            yield dict(zip(head, r))

def price(lac):
    if lac in (None, ""): return ""
    lac = float(lac)
    return f"₹ {lac/100:.2f} Cr" if lac >= 100 else f"₹ {lac:.0f} Lac"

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
    s = {str(r["key"]).strip(): r["value"] for r in rows(wb["society"])}
    for k in ("hero_image", "site_plan_image"): s[k] = resolve(s.get(k), base)
    s.setdefault("tagline", ""); s.setdefault("tagline_short", s.get("tagline", ""))
    c = json.loads((HERE / "nobroker_content.json").read_text())

    units = [u for u in rows(wb["units"]) if str(u.get("status", "available")).lower() in ("available", "")]
    for u in units:
        u["price_lac"] = num(u.get("price_lac")); u["area_sqft"] = num(u.get("area_sqft"))
        u["price_fmt"] = price(u["price_lac"]); u["area_sqft"] = int(u["area_sqft"] or 0)
    meta = {str(f["floor_plan_type"]): f for f in rows(wb["floor_plans"])}

    groups = OrderedDict()
    for u in sorted(units, key=lambda u: (str(u.get("floor_plan_type")))):
        groups.setdefault(str(u["floor_plan_type"]), []).append(u)
    plans = []
    for t, us in groups.items():
        m = meta.get(t, {})
        ar = [u["area_sqft"] for u in us if u["area_sqft"]]; pr = [u["price_lac"] for u in us if u["price_lac"]]
        rooms = [[x.strip() for x in r.split("|")] for r in str(m.get("rooms") or "").split(";") if r.strip()]
        bhk = m.get('bhk') or us[0].get('bhk') or ''
        from collections import Counter
        fm = Counter(str(u.get('facing') or '') for u in us if u.get('facing')); facing_mix = ' / '.join(k[0] for k,_ in fm.most_common(3)) or '–'
        plans.append(dict(
            bhk=bhk, type=t, facing_mix=facing_mix, plan_image=resolve(m.get("plan_image"), base), rooms=rooms, vastu=m.get("vastu") or "",
            units=sorted(us, key=lambda u: (str(u.get("tower")), u.get("floor") or 0)),
            area_label=(f"{min(ar)}–{max(ar)} sq ft" if ar and min(ar) != max(ar) else (f"{ar[0]} sq ft" if ar else "")),
            area_label_short=(f"{min(ar)}–{max(ar)}" if ar and min(ar) != max(ar) else (str(ar[0]) if ar else "–")),
            avg_price=price(statistics.mean(pr)) if pr else "–",
            price_range=(f"{price(min(pr))} – {price(max(pr))}".replace("₹ ", "", 1) if pr and min(pr) != max(pr) else (price(pr[0]) if pr else "–"))))

    amen = OrderedDict(); amen_photos = []
    for a in rows(wb["amenities"]):
        amen.setdefault(a.get("category") or "Amenities", []).append(a["name"])
        if a.get("image") and resolve(a["image"], base) and len(amen_photos) < 4:
            amen_photos.append(dict(name=a["name"], image=resolve(a["image"], base)))
    location = OrderedDict()
    if "location" in wb.sheetnames:
        for r in rows(wb["location"]): location.setdefault(r.get("category") or "Nearby", []).append(dict(name=r["name"], time=r.get("time", "")))

    nearby = []
    if "nearby" in wb.sheetnames:
        for n in rows(wb["nearby"]):
            med = num(n.get("median_2bhk_lac"))
            # Rule as briefed: starting 2 BHK price = 25% below median (to be confirmed with the team)
            nearby.append(dict(name=n["name"], locality=n.get("locality", ""), image=resolve(n.get("image"), base),
                               n2=n.get("count_2bhk", 0) or 0, n3=n.get("count_3bhk", 0) or 0,
                               start=price(med * 0.75) if med else ""))

    allp = [u["price_lac"] for u in units if u["price_lac"]]; alla = [u["area_sqft"] for u in units if u["area_sqft"]]
    facts = [(f'{s.get("project_age_yrs","–")} yrs', "project age"), (f'{s.get("project_size_acres","–")}', "acres, gated community"),
             (f'{s.get("open_space_pct","–")}%', "open space"), (f'{sum(len(v) for v in amen.values())}', "amenities for every age group"),
             (str(s.get("towers", "–")), "towers"), (str(s.get("total_apartments", "–")), "apartments in the society"),
             (f'{s.get("school_km","–")} km', 'to ' + str(s.get("school_name", "school"))), (f'{s.get("hospital_km","–")} km', 'to ' + str(s.get("hospital_name", "hospital")))]
    listing = [(str(len(units)), "homes on NoBroker"),
               (f"{min(alla)}–{max(alla)}" if alla else "–", "sq ft"),
               (f"{price(min(allp))} – {price(max(allp)).replace('₹ ','')}" if allp else "–", "onwards")]
    s["cover_image"] = resolve(s.get("cover_image"), base) or s["hero_image"]
    bhks = sorted({int(u["bhk"]) for u in units if u.get("bhk")})
    cover_bhk = (" & ".join(map(str, bhks)) + " BHK") if bhks else ""
    plans.sort(key=lambda p: (int(p["bhk"] or 0), p["type"]))
    html = Environment(loader=FileSystemLoader(HERE / "templates")).get_template("brochure.html.j2").render(
        s=s, c=c, facts=facts, listing=listing, amenities=amen, amen_photos=amen_photos, amen_sub=f"{sum(len(v) for v in amen.values())} ways to spend a weekend.",
        location=location, plans=plans, nearby=nearby, cover_bhk=cover_bhk, units_count=len(units), from_price=price(min(allp)) if allp else "")
    out_stem = Path(out_stem); out_stem.parent.mkdir(parents=True, exist_ok=True)
    # HTML sits next to the stylesheet so relative CSS works
    page = HERE / "templates" / f"_{out_stem.name}.html"; page.write_text(html, encoding="utf-8")
    pdf = out_stem.with_suffix(".pdf")
    subprocess.run(["node", str(HERE / "render_pdf.js"), str(page), str(pdf)], check=True)
    page.unlink()
    print(f"wrote {pdf}")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("xlsx"); ap.add_argument("-o", default=None)
    a = ap.parse_args()
    build(a.xlsx, a.o or f"output/{Path(a.xlsx).stem}")
