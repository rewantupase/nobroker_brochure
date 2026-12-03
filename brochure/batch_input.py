"""The ONE-TAB input workbook: a form with one column per society.

Column A = section, B = field, C = what to type, D = an example, E, F, G ... = society 1, 2, 3 ... (as many as you like).
This module defines the fields (the single source of truth: make_batch_template.py writes the Excel from FIELDS and
web/batch_fields.js for the website), reads the societies out of a filled workbook, and converts each society into the
sheets build.py / the website already understand (society, units, floor_plans, amenities, location, highlights, nearby,
images), so every design keeps working unchanged.

    python brochure/batch_input.py filled.xlsx            # lists the societies it finds
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

HOME = [("type", "Home type {n} (e.g. 2 BHK)", "Name of the layout. Use '2 BHK', or '2 BHK Type A' when a society has two kinds of 2 BHK. Leave the whole block empty if there is no home type {n}.", ""),
        ("carpet", "  Carpet area (sq ft)", "One number (641) or a range (515-644).", ""),
        ("builtup", "  Built-up area (sq ft)", "Optional.", ""),
        ("homes", "  Homes available with us", "How many homes of this type NoBroker has listed here.", ""),
        ("price_from", "  Price from", "Lowest price. In lakh (98) or with Cr/L: 1.25 Cr, 98 L.", ""),
        ("price_to", "  Price to", "Highest price, same way.", ""),
        ("facing", "  Facing", "e.g. East, North-East. Several are fine.", ""),
        ("notes", "  Vastu / layout notes", "Optional. e.g. Vastu-friendly entrance, kitchen in the south-east.", ""),
        ("plan", "  Floor plan picture (link)", "Link to the floor plan picture (see PHOTOS below for which links work).", "")]
NEAR = [("name", "Similar society {n}: name", "A nearby society with a similar budget and amenities. Leave empty to skip.", ""),
        ("area", "  Area", "e.g. Kolshet Road, Thane", ""),
        ("p2", "  2 BHK starts at", "Starting price, in lakh or with Cr/L (95, 1.1 Cr).", ""),
        ("p3", "  3 BHK starts at", "Same. Leave empty if it has no 3 BHK.", ""),
        ("photo", "  Photo (link)", "Optional picture link.", "")]

EX = {  # the EXAMPLE column (real facts from the Raymond Ten X Habitat brochure)
    "name": "Raymond Ten X Habitat", "locality": "Thane West", "city": "Thane", "developer": "Raymond Realty",
    "tagline": "A township that breathes.",
    "about": "Ten X Habitat is a gated community on Pokhran Road, Thane West. It blends sustainable design with modern architecture, with quick access to the Eastern Express Highway, Ghodbunder Road and the Mumbai-Nashik Highway.",
    "address": "Pokhran Road No. 1, J K Gram, Thane West 400606", "rera": "P51700049520", "qr_url": "",
    "project_size_acres": 14, "towers": 8, "total_apartments": "", "floors": "G+41", "open_space_pct": "", "amenities_count": "50+",
    "amenities": "Tennis courts, Hammock garden, Jogging track, Senior plaza, Swimming pool, Gymnasium, Cricket practice pitch, Cycling track, Butterfly garden, Yoga & meditation zone, Skate rink, Central library",
    "places": "Majiwada Junction - 2 min\nCadbury Junction - 3 min\nThane Station - 10 min\nLake Shore Mall - 2 min\nKorum Mall - 5 min\nSingha Hospital - 6 min",
    "t1_type": "1 BHK", "t1_carpet": "408-650", "t1_homes": 6, "t1_price_from": "98 L", "t1_price_to": "1.15 Cr", "t1_facing": "East, North",
    "t2_type": "2 BHK", "t2_carpet": "500-1050", "t2_homes": 34, "t2_price_from": "1.1 Cr", "t2_price_to": "1.95 Cr", "t2_facing": "East, North-East, West", "t2_notes": "Vastu-friendly entrances, 9'6\" ceilings",
    "n1_name": "Lodha Amara", "n1_area": "Kolshet Road, Thane", "n1_p2": "95", "n1_p3": "1.4 Cr",
    "n2_name": "Hiranandani Estate", "n2_area": "Ghodbunder Road, Thane", "n2_p2": "1.2 Cr", "n2_p3": "1.7 Cr",
    "ph_cover": "https://drive.google.com/file/d/…/view", "ph_society": "https://www.dropbox.com/s/…/society.jpg",
}

def fields():
    """[(section, key, label, hint, kind)] in the order of the sheet. kind: text | long | link | number."""
    F = []
    S = "SOCIETY"
    F += [(S, "name", "Society name *", "Required. As buyers know it.", "text"), (S, "locality", "Area / locality *", "Required. e.g. Thane West", "text"),
          (S, "city", "City *", "Required. e.g. Thane", "text"), (S, "developer", "Builder / developer", "Optional.", "text"),
          (S, "tagline", "Tagline (one short line)", "Shown on the society photo. e.g. A township that breathes.", "text"),
          (S, "about", "About the society (2-4 sentences)", "A short paragraph. Plain facts, no hype.", "long"),
          (S, "address", "Full address", "Optional.", "text"), (S, "rera", "RERA number", "Optional.", "text"),
          (S, "qr_url", "Link behind the QR codes", "Optional. e.g. the society's NoBroker page. Empty = nobroker.in", "link")]
    N = "KEY NUMBERS"
    F += [(N, "project_size_acres", "Project size (acres)", "Just the number, e.g. 14. Leave out what you do not know.", "number"),
          (N, "towers", "Number of towers", "e.g. 8", "number"), (N, "total_apartments", "Total apartments", "e.g. 1200", "number"),
          (N, "floors", "Floors", "e.g. G+41", "text"), (N, "open_space_pct", "Open space (%)", "e.g. 70", "number"),
          (N, "amenities_count", "Amenities count", "e.g. 50+ (optional)", "text")]
    A = "AMENITIES & NEARBY"
    F += [(A, "amenities", "Amenities", "Type them separated by commas: Swimming pool, Gymnasium, Jogging track ...", "long"),
          (A, "places", "Places nearby, with time", "One per line (Alt+Enter in Excel) or separated by ;  Format: Name - time.  e.g. Thane Station - 10 min", "long")]
    for n in (1, 2, 3, 4):
        F += [(f"HOME TYPE {n}", f"t{n}_{k}", lab.format(n=n), hint.format(n=n), "link" if k == "plan" else ("number" if k in ("homes",) else "text")) for k, lab, hint, _ in HOME]
    for n in (1, 2, 3):
        F += [(f"SIMILAR SOCIETY {n}", f"n{n}_{k}", lab.format(n=n), hint.format(n=n), "link" if k == "photo" else "text") for k, lab, hint, _ in NEAR]
    P = "PHOTOS (links)"
    L = "Paste a link to the picture. Works: Google Drive (share: Anyone with the link), Dropbox, or any https://... picture address. Empty = upload it later in the app."
    F += [(P, "ph_cover", "Cover photo", L, "link"), (P, "ph_society", "Society photo", "Same kind of link.", "link"),
          (P, "ph_masterplan", "Masterplan / site plan", "Same kind of link.", "link"), (P, "ph_connectivity", "Connectivity / neighbourhood photo", "Same kind of link.", "link"),
          (P, "ph_amenity_1", "Amenity photo 1", "Same kind of link.", "link"), (P, "ph_amenity_2", "Amenity photo 2", "Same kind of link.", "link"),
          (P, "ph_amenity_3", "Amenity photo 3", "Same kind of link.", "link"), (P, "ph_thankyou", "Thank-you photo", "Optional.", "link"),
          (P, "ph_home_1", "Home / interior photo 1", "Shown on the details page of every home type. Same kind of link.", "link"),
          (P, "ph_home_2", "Home / interior photo 2", "Same kind of link.", "link"), (P, "ph_home_3", "Home / interior photo 3", "Same kind of link.", "link")]
    return F

FIELDS = fields()
def norm(t): return re.sub(r"[^a-z0-9]", "", str(t or "").lower())
FIELD_BY = {(norm(sec), norm(lab)): key for sec, key, lab, _, _ in FIELDS}   # (section, label) -> key (labels repeat across home types)
LABELS = {norm(lab) for _, _, lab, _, _ in FIELDS}
LINK_KEY = re.compile(r"^(ph_|qr_url$|t\d_plan$|n\d_photo$)")
FIRST_SOCIETY_COL = 5   # E (1-based)

# ---------------------------------------------------------------- reading
def _val(cell):
    v = cell.value
    if isinstance(v, str): v = v.strip()
    return v

def read_societies(path):
    """-> [{'column': 'E', 'index': 1, 'v': {key: value}}] for every column that has a society name."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = next((w for w in wb.worksheets if sum(1 for r in range(1, min(w.max_row, 150) + 1) if norm(w.cell(r, 2).value) in LABELS) >= 6), None)
    if ws is None: raise ValueError("This is not the one-tab brochure form (no 'Society name' / 'Area' / 'City' rows in column B).")
    rowkey, sec = {}, ""
    for r in range(1, ws.max_row + 1):
        if ws.cell(r, 1).value not in (None, ""): sec = norm(ws.cell(r, 1).value)
        k = FIELD_BY.get((sec, norm(ws.cell(r, 2).value)))
        if k: rowkey[r] = k
    name_row = next(r for r, k in rowkey.items() if k == "name")
    out = []
    for c in range(FIRST_SOCIETY_COL, ws.max_column + 1):
        if not _val(ws.cell(name_row, c)): continue
        v = {}
        for r, k in rowkey.items():
            cell = ws.cell(r, c); x = _val(cell)
            if LINK_KEY.match(k) and cell.hyperlink is not None and getattr(cell.hyperlink, "target", None): x = cell.hyperlink.target   # a link typed as "click here"
            if x not in (None, ""): v[k] = x
        out.append({"column": ws.cell(1, c).column_letter, "index": len(out) + 1, "v": v})
    return out

# ---------------------------------------------------------------- converting
def price_lac(x):
    """98 -> 98 | '1.25 Cr' -> 125 | '98 L' / '98 lakh' -> 98 | '₹1,10,000' (rupees) is not guessed"""
    if x in (None, ""): return None
    if isinstance(x, (int, float)): return float(x)
    t = str(x).lower().replace(",", "").replace("₹", "").replace("rs.", "").replace("rs", "").strip()
    m = re.match(r"^([\d.]+)\s*(cr|crore|crores)\b", t)
    if m: return round(float(m.group(1)) * 100, 2)
    m = re.match(r"^([\d.]+)\s*(l|lac|lacs|lakh|lakhs)?\b", t)
    return float(m.group(1)) if m else None

def _split(text, seps):
    return [p.strip() for p in re.split(seps, str(text or "")) if p.strip()]

AMEN_CATS = [("Sports", "court cricket tennis badminton basketball squash skate cycl jogging track football swim pool golf sports arena pitch rink games"),
             ("Wellness", "gym yoga meditation spa steam sauna jacuzzi reflexology wellness fitness walking hammock butterfly aerobics"),
             ("Kids", "play creche kids children child")]
PLACE_CATS = [("Metro", "metro station railway rail"), ("Malls", "mall market plaza retail hypercity dmart d-mart"), ("Schools", "school college academy university institute vidyalaya"),
              ("Hospitals", "hospital clinic medical nursing healthcare"), ("Highways", "highway expressway road bridge nh link flyover"), ("Airport", "airport"),
              ("Business", "bkc business it park tech park office sez")]
def _cat(text, table, default):
    t = text.lower()
    for c, ws in table:
        if any(w in t for w in ws.split()): return c
    return default

def amenity_rows(text):
    seen, out = set(), []
    for a in _split(text, r"[,;\n•]+"):
        if a.lower() not in seen: seen.add(a.lower()); out.append([a[0].upper() + a[1:], _cat(a, AMEN_CATS, "Community")])
    return out

def place_rows(text):
    out = []
    for p in _split(text, r"[;\n]+"):
        m = re.match(r"^(.*?)\s*[-–—:|]\s*([\d.]+\s*(?:min|mins|minutes|km|kms|hr|hrs)?)\s*$", p, re.I)
        if not m: continue
        name, t = m.group(1).strip(), re.sub(r"\s+", " ", m.group(2).strip().lower())
        if re.fullmatch(r"[\d.]+", t): t += " min"
        t = re.sub(r"\b(mins|minutes)\b", "min", t); t = re.sub(r"\bkms\b", "km", t)
        if name: out.append([_cat(name, PLACE_CATS, "Nearby"), name, t])
    return out

def slug(t): return re.sub(r"[^a-z0-9]+", "", str(t).lower()) or "type"

def to_legacy(s):
    """One society -> {sheet: [header, *rows]} in the old multi-sheet shape."""
    v = s["v"]; g = lambda k, d="": v.get(k, d)
    soc = [["key", "value"]] + [[k, g(src)] for k, src in [("name", "name"), ("locality", "locality"), ("city", "city"), ("developer", "developer"), ("tagline", "tagline"),
           ("about_society", "about"), ("address", "address"), ("rera", "rera"), ("qr_url", "qr_url"), ("floors", "floors"), ("amenities_count", "amenities_count"),
           ("project_size_acres", "project_size_acres"), ("towers", "towers"), ("total_apartments", "total_apartments"), ("open_space_pct", "open_space_pct")] if g(src) != ""]
    fp = [["floor_plan_type", "bhk", "carpet_sqft", "builtup_sqft", "vastu", "rooms", "plan_image", "homes_available", "price_min_lac", "price_max_lac", "facing_text"]]
    images = [["slot", "what to put", "page", "link_or_file"]]
    for n in (1, 2, 3, 4):
        t = g(f"t{n}_type")
        if not t: continue
        bm = re.search(r"(\d(?:\.\d)?)", str(t))
        fp.append([t, float(bm.group(1)) if bm else "", g(f"t{n}_carpet"), g(f"t{n}_builtup"), g(f"t{n}_notes"), "", g(f"t{n}_plan"),
                   g(f"t{n}_homes"), price_lac(g(f"t{n}_price_from")) or "", price_lac(g(f"t{n}_price_to")) or "", g(f"t{n}_facing")])
        if g(f"t{n}_plan"): images.append([f"{slug(t)}_layout", "", "", g(f"t{n}_plan")])
    near = [["name", "locality", "from_2bhk_lac", "from_3bhk_lac", "show_bhk", "image"]]
    for n in (1, 2, 3):
        if not g(f"n{n}_name"): continue
        p2, p3 = price_lac(g(f"n{n}_p2")), price_lac(g(f"n{n}_p3"))
        near.append([g(f"n{n}_name"), g(f"n{n}_area"), p2 or "", p3 or "", ",".join(str(b) for b, p in ((2, p2), (3, p3)) if p) or "2,3", g(f"n{n}_photo")])
        if g(f"n{n}_photo"): images.append([f"nearby_{len(near) - 1}", "", "", g(f"n{n}_photo")])
    for slot, key in [("cover", "ph_cover"), ("society", "ph_society"), ("masterplan", "ph_masterplan"), ("connectivity", "ph_connectivity"), ("amenity_1", "ph_amenity_1"),
                      ("amenity_2", "ph_amenity_2"), ("amenity_3", "ph_amenity_3"), ("thankyou", "ph_thankyou")]:
        if g(key): images.append([slot, "", "", g(key)])
    gallery = [["image", "caption"]] + [[g(k), ""] for k in ("ph_home_1", "ph_home_2", "ph_home_3") if g(k) != ""]
    return {"gallery": gallery, "society": soc, "units": [["unit_id", "tower", "floor", "bhk", "floor_plan_type", "area_sqft", "facing", "parking", "price_lac", "status"]], "floor_plans": fp,
            "amenities": [["name", "category"]] + amenity_rows(g("amenities")), "location": [["category", "name", "time"]] + place_rows(g("places")),
            "highlights": [["value", "label"]], "nearby": near, "images": images}

def write_legacy_xlsx(s, path):
    import openpyxl
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    for name, rows in to_legacy(s).items():
        ws = wb.create_sheet(name)
        for r in rows: ws.append(r)
    wb.save(path); return path

def safe_name(s): return re.sub(r"[^A-Za-z0-9]+", "_", str(s["v"].get("name", f"society_{s['index']}"))).strip("_") or f"society_{s['index']}"

if __name__ == "__main__":
    for s in read_societies(sys.argv[1]):
        print(f"{s['index']}. column {s['column']}: {s['v'].get('name')} · {s['v'].get('locality')}, {s['v'].get('city')} · {sum(1 for k in s['v'] if k.endswith('_type'))} home types · {sum(1 for k in s['v'] if k.startswith('ph_') or k.endswith(('_plan', '_photo')))} picture links")
