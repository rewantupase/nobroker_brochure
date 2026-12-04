"""Compare the AI readers (v1 = previous, v2 = real-estate reader) on brochures whose right answers are known.

    python desktop/ai_eval.py raymond.pdf runwal.pdf lt.pdf            # uses the key in the environment / Settings
    python desktop/ai_eval.py --save ...                                # also stores the winner as AI_READER in Settings

Scores (higher is better, max 100 per brochure): home types found, carpet areas, the floor-plan page, masterplan,
cover / society photo pages (an interior or a plan as cover = 0), amenities, connectivity places, name, developer, RERA.
v2 is kept only when its total is >= v1's; otherwise v1 stays. Each run costs a few model calls per brochure.
"""
import json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_extract

# right answers, matched by a word in the file name
TRUTH = {
    "runwal": {"name": "Runwal Elegante", "developer": None, "rera": [], "plans": {3: {"carpet": (1019, 1047), "page": 6}},
               "masterplan": [None, 4], "cover": [1, 4, 5], "society": [4, 5, None], "amenities": 6, "places": 4},
    "emerald": {"name": "Emerald Isle", "developer": None, "rera": [], "plans": {2: {"carpet": (641, 642), "page": 6}},
                "masterplan": [4], "cover": [1, 5], "society": [5, 1, None], "amenities": 6, "places": 4},
    "raymond": {"name": "Ten X Habitat", "developer": "Raymond", "rera": ["P51700049520", "P51700027036", "P51700045829"],
                "plans": {1: {"carpet": (408, 650), "page": None}, 2: {"carpet": (500, 1050), "page": None}},
                "masterplan": [3], "cover": [1, 2], "society": [2, 1, 5, None], "amenities": 12, "places": 8},
}

def truth_for(path):
    f = os.path.basename(path).lower()
    for k, t in TRUTH.items():
        if k in f or (k == "emerald" and ("l&t" in f or "lt" == f.split(".")[0])): return t
    return None

def score(ans, t):
    s, notes = 0, []
    def add(pts, ok, what):
        nonlocal s; s += pts if ok else 0
        if not ok: notes.append(what)
    found = {round(p["bhk"]): p for p in ans["plans"]}
    for b, want in t["plans"].items():
        p = found.get(b); add(10, bool(p), f"{b} BHK missing")
        if p:
            lo, hi = want["carpet"]; got = p.get("carpet_min"), p.get("carpet_max")
            add(8, got[0] is not None and lo * .98 <= got[0] <= hi * 1.02 and (got[1] is None or got[1] <= hi * 1.02), f"{b} BHK carpet {got}")
            if want["page"] is not None: add(8, p.get("page") == want["page"], f"{b} BHK plan page {p.get('page')} (want {want['page']})")
    extra = [b for b in found if b not in t["plans"]]; add(4, not extra, f"invented types {extra}")
    pg = ans["pages"]
    add(10, pg.get("masterplan") in t["masterplan"], f"masterplan page {pg.get('masterplan')}")
    add(8, pg.get("cover") in t["cover"], f"cover page {pg.get('cover')}")
    add(4, pg.get("society_photo") in t["society"], f"society page {pg.get('society_photo')}")
    add(8, len(ans["amenities"]) >= t["amenities"] * .8, f"amenities {len(ans['amenities'])}/{t['amenities']}")
    add(8, len(ans["connectivity"]) >= t["places"] * .75, f"places {len(ans['connectivity'])}/{t['places']}")
    add(6, t["name"].lower() in (ans.get("building_name") or "").lower(), f"name {ans.get('building_name')!r}")
    dev = (ans.get("developer") or "").lower()
    add(6, (t["developer"] or "").lower() in dev if t["developer"] else not re.search(r"truva|nobroker", dev), f"developer {ans.get('developer')!r}")
    add(6, set(t["rera"]) <= set(ans["rera"]) if t["rera"] else True, f"rera {ans['rera']}")
    maxp = sum(10 + 8 + (8 if w["page"] is not None else 0) for w in t["plans"].values()) + 4 + 10 + 8 + 4 + 8 + 8 + 6 + 6 + 6
    return round(100 * s / maxp), notes

def run(paths, save=False):
    import fitz
    rows, tot = [], {"v1": 0, "v2": 0}
    for path in paths:
        t = truth_for(path)
        if not t: print("no right answers for", path); continue
        data = open(path, "rb").read(); doc = fitz.open(stream=data, filetype="pdf")
        texts = [p.get_text() for p in doc]; jpgs = [p.get_pixmap(dpi=70).tobytes("jpeg") for p in doc]
        for v in ("v1", "v2"):
            t0 = time.time()
            try: ans, who = ai_extract.extract(data, texts, len(doc), page_jpegs=jpgs, version=v); sc, notes = score(ans, t)
            except Exception as e: sc, notes, who = 0, [f"failed: {e}"], v
            tot[v] += sc; rows.append((os.path.basename(path), v, sc, round(time.time() - t0), notes))
            print(f"{os.path.basename(path)[:40]:40} {v}  {sc:3d}/100  {round(time.time() - t0)} s  {'; '.join(notes)[:160]}")
    win = "v2" if tot["v2"] >= tot["v1"] else "v1"
    print(f"\nTOTAL  v1 {tot['v1']}   v2 {tot['v2']}   -> keep {win}")
    if save:
        import nb_importer
        st = nb_importer.load_settings(); st["AI_READER"] = win; nb_importer.save_settings(st); print("saved AI_READER =", win)
    return win, tot, rows

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    run(a, "--save" in sys.argv)
