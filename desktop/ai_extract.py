"""Reading a builder brochure with an AI model (optional: it runs only when a key is set in Settings).

The model sees the whole brochure (Claude and Gemini read the PDF itself: text AND page pictures; other services get the
page text plus small page pictures) and returns ONE structured answer: society facts, key numbers, amenities, places
nearby, every floor-plan type with its sizes and rooms, and WHICH PAGE shows what (cover, masterplan, floor plan of each
type, connectivity map, amenity photos). The app then cuts the pictures out of those pages. Nothing is invented: every
field may be empty, and the answer is cleaned and type-checked here before the studio uses it.

Providers (the first one with a key is used, or AI_PROVIDER to choose):
  anthropic  Claude          ANTHROPIC_API_KEY           (paid, most accurate)
  gemini     Google Gemini   GEMINI_API_KEY              (free tier in Google AI Studio)
  openai     any OpenAI-compatible service: OPENAI_API_KEY + OPENAI_BASE_URL + OPENAI_MODEL
             (Groq, OpenRouter, a local Ollama / LM Studio ...); a vision model is needed to see the page pictures
"""
import base64, json, os, re

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "gemini": "gemini-2.5-flash", "openai": ""}
BASES = {"anthropic": "https://api.anthropic.com", "gemini": "https://generativelanguage.googleapis.com", "openai": "https://api.openai.com/v1"}

def provider():
    """(name, model) of the configured provider, or (None, None)."""
    want = os.environ.get("AI_PROVIDER", "").strip().lower()
    have = {"anthropic": bool(os.environ.get("ANTHROPIC_API_KEY")), "gemini": bool(os.environ.get("GEMINI_API_KEY")),
            "openai": bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("OPENAI_BASE_URL"))}
    order = [want] if want in have and have[want] else [k for k in ("anthropic", "gemini", "openai") if have[k]]
    if not order: return None, None
    p = order[0]; model = os.environ.get("AI_MODEL", "").strip() or (os.environ.get("OPENAI_MODEL", "").strip() if p == "openai" else "") or DEFAULT_MODELS[p]
    return p, model

NUM = {"type": ["number", "null"]}
STR = {"type": ["string", "null"]}
PAGE = {"type": ["integer", "null"], "description": "1-based page number in the PDF, or null"}
SCHEMA = {
    "type": "object",
    "properties": {
        "building_name": STR, "developer": STR, "address": STR, "locality": STR, "city": STR,
        "rera": {"type": "array", "items": {"type": "string"}},
        "tagline": {"type": ["string", "null"], "description": "one short line (max 90 characters) taken or condensed from the brochure"},
        "about": {"type": ["string", "null"], "description": "2-4 plain sentences about the project, using only facts from the brochure"},
        "key_numbers": {"type": "array", "description": "up to 6 headline numbers, e.g. value '14 acres', label 'planned, gated development'",
                        "items": {"type": "object", "properties": {"value": {"type": "string"}, "label": {"type": "string"}}, "required": ["value", "label"]}},
        "amenities": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "category": STR}, "required": ["name"]}},
        "connectivity": {"type": "array", "description": "places nearby with their time or distance exactly as written",
                         "items": {"type": "object", "properties": {"category": {"type": "string", "description": "Metro, Railway, Schools, Hospitals, Malls, Airport, Highway or Other"},
                                                                    "name": {"type": "string"}, "time_or_distance": {"type": "string"}}, "required": ["category", "name", "time_or_distance"]}},
        "plans": {"type": "array", "description": "one entry per home type (1 BHK, 2 BHK ...), only types the brochure shows",
                  "items": {"type": "object", "properties": {
                      "bhk": NUM, "label": STR, "carpet_sqft_min": NUM, "carpet_sqft_max": NUM, "built_up_sqft": NUM, "facing": STR,
                      "floors": STR, "tower": STR, "vastu_notes": STR,
                      "rooms": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}, "sqft": NUM}, "required": ["name"]}},
                      "floor_plan_page": PAGE}}},
        "pages": {"type": "object", "properties": {
            "cover": PAGE, "society_photo": PAGE, "masterplan": PAGE, "connectivity_map": PAGE, "typical_floor_plan": PAGE,
            "amenity_photos": {"type": "array", "items": {"type": "integer"}}}},
        "notes": {"type": ["string", "null"], "description": "anything uncertain or missing, in one sentence"},
    },
    "required": ["plans", "pages"],
}

PROMPT = """You are reading a builder's brochure for a residential project{hint}. Extract what it says into the requested structure.
Rules:
- Use ONLY what is in the brochure. If a value is not there, leave it null or empty. Never guess or invent.
- Copy numbers exactly (areas in sq ft, times in min, distances in km). Keep the brochure's spelling for names.
- Page numbers are 1-based and count every page of the PDF, including the cover.
- pages.masterplan: the page with the site / master / development / layout plan of the whole township or project (aerial drawing with plots, towers, amenities).
- plans[].floor_plan_page: the page whose picture is the floor plan (drawing) of that home type. A "typical floor plan" of a whole tower (many flats on one level) goes to pages.typical_floor_plan, and to a plan's floor_plan_page only if no better page exists.
- pages.cover: the page with the best exterior or hero picture of the project. pages.society_photo: another good picture of the project or its surroundings (never a person, a logo or a plan).
- pages.connectivity_map: the page picture that is a location map. pages.amenity_photos: up to 3 pages with the best amenity photographs.
- amenities: the facilities of the project (swimming pool, gym ...), short names, no sentences. connectivity: only places that have a time or distance.
- tagline: one short line, at most 90 characters. about: 2 to 4 plain sentences from the brochure's own facts, no hype words you cannot support.
Text drawn as pictures counts: read it from the page images."""

# ------------------------------------------------------------------ calls
def _post(url, headers, body, timeout=240):
    import requests
    r = requests.post(url, headers=headers, json=body, timeout=timeout)
    if r.status_code >= 400:
        try: msg = r.json().get("error", r.json())
        except Exception: msg = r.text[:300]
        msg = msg.get("message", msg) if isinstance(msg, dict) else msg
        raise RuntimeError(f"{r.status_code}: {str(msg)[:300]}")
    return r.json()

def _json_from_text(t):
    t = (t or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m: t = m.group(1).strip()
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b <= a: raise RuntimeError("the model did not return JSON")
    return json.loads(t[a:b + 1])

def call_anthropic(model, pdf_bytes, prompt, timeout=240, schema=None):
    base = os.environ.get("ANTHROPIC_BASE_URL", BASES["anthropic"]).rstrip("/")
    body = {"model": model, "max_tokens": 12000,
            "tools": [{"name": "brochure", "description": "The structured contents of the brochure.", "input_schema": schema or SCHEMA}],
            "tool_choice": {"type": "tool", "name": "brochure"},
            "messages": [{"role": "user", "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(pdf_bytes).decode()}},
                {"type": "text", "text": prompt}]}]}
    j = _post(base + "/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"}, body, timeout)
    for blk in j.get("content", []):
        if blk.get("type") == "tool_use": return blk.get("input") or {}
    raise RuntimeError("Claude returned no structured answer")

def call_gemini(model, pdf_bytes, prompt, timeout=240, schema=None):
    base = os.environ.get("GEMINI_BASE_URL", BASES["gemini"]).rstrip("/")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf_bytes).decode()}},
                                    {"text": prompt + "\nAnswer with JSON only, following this JSON schema:\n" + json.dumps(schema or SCHEMA)}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    j = _post(f"{base}/v1beta/models/{model}:generateContent", {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"}, body, timeout)
    parts = (((j.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    return _json_from_text("".join(p.get("text", "") for p in parts))

def call_openai(model, text_pages, page_jpegs, prompt, timeout=240, schema=None):
    base = os.environ.get("OPENAI_BASE_URL", BASES["openai"]).rstrip("/")
    content = [{"type": "text", "text": prompt + "\nAnswer with JSON only, following this JSON schema:\n" + json.dumps(schema or SCHEMA) + "\n\nThe text of each page:\n" +
                "\n".join(f"=== PAGE {i + 1} ===\n{t[:3500]}" for i, t in enumerate(text_pages))}]
    for i, jpg in enumerate(page_jpegs):
        content.append({"type": "text", "text": f"Picture of page {i + 1}:"})
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(jpg).decode()}})
    body = {"model": model, "temperature": 0, "messages": [{"role": "user", "content": content}], "response_format": {"type": "json_object"}}
    headers = {"content-type": "application/json"}
    if os.environ.get("OPENAI_API_KEY"): headers["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
    try: j = _post(base + "/chat/completions", headers, body, timeout)
    except RuntimeError as e:
        if "response_format" in str(e) or "json_object" in str(e):   # services without JSON mode: ask in plain text
            body.pop("response_format"); j = _post(base + "/chat/completions", headers, body, timeout)
        else: raise
    return _json_from_text(((j.get("choices") or [{}])[0].get("message") or {}).get("content", ""))

# ------------------------------------------------------------------ cleaning
def _s(v, n=600):
    return re.sub(r"\s+", " ", str(v)).strip()[:n] if v not in (None, "", []) else ""
def _n(v):
    try:
        f = float(str(v).replace(",", "")); return f if f == f else None
    except Exception: return None
def _page(v, npages):
    try: p = int(v)
    except Exception: return None
    return p if 1 <= p <= npages else None

def clean(raw, npages):
    """Type-checked answer with page numbers inside the PDF; unknown / wrong values dropped."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: _s(raw.get(k), 700 if k == "about" else 160) for k in ("building_name", "developer", "address", "locality", "city", "tagline", "about", "notes")}
    out["tagline"] = out["tagline"][:90]
    out["rera"] = [_s(x, 40) for x in (raw.get("rera") or []) if _s(x, 40)][:6]
    out["key_numbers"] = [{"value": _s(k.get("value"), 30), "label": _s(k.get("label"), 70)} for k in (raw.get("key_numbers") or []) if isinstance(k, dict) and _s(k.get("value")) and _s(k.get("label"))][:6]
    seen, am = set(), []
    for a in raw.get("amenities") or []:
        a = a if isinstance(a, dict) else {"name": a}; nm = _s(a.get("name"), 40)
        if nm and nm.lower() not in seen and len(nm.split()) <= 6: seen.add(nm.lower()); am.append({"name": nm, "category": _s(a.get("category"), 30)})
    out["amenities"] = am[:40]
    cats = {"metro": "Metro", "railway": "Railway", "rail": "Railway", "train": "Railway", "school": "Schools", "schools": "Schools", "hospital": "Hospitals", "hospitals": "Hospitals",
            "mall": "Malls", "malls": "Malls", "airport": "Airport", "highway": "Highway", "road": "Highway"}
    out["connectivity"] = [{"category": cats.get(_s(c.get("category"), 30).lower(), _s(c.get("category"), 30).title() or "Other"), "name": _s(c.get("name"), 60), "time_or_distance": _s(c.get("time_or_distance"), 30)}
                           for c in (raw.get("connectivity") or []) if isinstance(c, dict) and _s(c.get("name")) and re.search(r"\d", _s(c.get("time_or_distance")))][:40]
    plans = []
    for p in raw.get("plans") or []:
        if not isinstance(p, dict): continue
        bhk = _n(p.get("bhk"))
        if bhk is None:
            m = re.search(r"(\d(?:\.\d)?)\s*-?\s*(?:BHK|BR|bed)", _s(p.get("label")), re.I); bhk = float(m.group(1)) if m else None
        if bhk is None or not 1 <= bhk <= 8: continue
        lo, hi = _n(p.get("carpet_sqft_min")), _n(p.get("carpet_sqft_max"))
        if lo is not None and not 150 <= lo <= 9000: lo = None
        if hi is not None and not 150 <= hi <= 9000: hi = None
        rooms = [{"name": _s(r.get("name"), 40), "sqft": _n(r.get("sqft"))} for r in (p.get("rooms") or []) if isinstance(r, dict) and _s(r.get("name"))][:16]
        plans.append({"bhk": bhk, "label": _s(p.get("label"), 20) or f"{bhk:g} BHK", "carpet_min": lo, "carpet_max": hi if hi is not None else lo, "built_up": _n(p.get("built_up_sqft")),
                      "facing": _s(p.get("facing"), 30), "floors": _s(p.get("floors"), 30), "tower": _s(p.get("tower"), 30), "vastu": _s(p.get("vastu_notes"), 300), "rooms": rooms,
                      "page": _page(p.get("floor_plan_page"), npages)})
    out["plans"] = plans
    pg = raw.get("pages") if isinstance(raw.get("pages"), dict) else {}
    out["pages"] = {k: _page(pg.get(k), npages) for k in ("cover", "society_photo", "masterplan", "connectivity_map", "typical_floor_plan")}
    out["pages"]["amenity_photos"] = [p for p in dict.fromkeys(_page(x, npages) for x in (pg.get("amenity_photos") or [])) if p][:3]
    return out


# ------------------------------------------------------------------ reader v2 (real-estate brochures)
# Same answer shape as v1 (clean() output), plus: the model first labels EVERY page, then the page fields are checked
# against those labels (a floor-plan page that it called a location map is dropped, missing pages are filled from the
# labels), project numbers (towers, units, acres, possession) become key numbers when the brochure has no headline row,
# and Indian area terms are handled (RERA carpet vs built-up / saleable). Chosen with AI_READER=v2; v1 stays the default
# until desktop/ai_eval.py has shown v2 scoring at least as well on the test brochures.
PAGE_KINDS = ["cover", "exterior_photo", "aerial_photo", "masterplan", "unit_floor_plan", "typical_floor_plan", "room_size_table",
              "amenity_photo", "amenity_list", "location_map", "connectivity_list", "interior_photo", "specifications", "price_or_payment",
              "developer_or_about", "process_or_testimonial", "legal_or_disclaimer", "other"]
SCHEMA_V2 = json.loads(json.dumps(SCHEMA))
SCHEMA_V2["properties"]["page_types"] = {"type": "array", "description": "one entry for EVERY page of the PDF, in order",
    "items": {"type": "object", "properties": {"page": {"type": "integer"}, "kind": {"type": "string", "enum": PAGE_KINDS},
              "bhk": NUM, "note": STR}, "required": ["page", "kind"]}}
SCHEMA_V2["properties"]["project"] = {"type": "object", "properties": {
    "land_acres": NUM, "towers": NUM, "total_units": NUM, "storeys": STR, "possession": STR, "open_space": STR, "launch_year": NUM}}
SCHEMA_V2["required"] = ["page_types", "plans", "pages"]

PROMPT_V2 = """You are an analyst at an Indian real-estate company. Read this residential brochure{hint} page by page and fill the structure.

Step 1 - page_types: label EVERY page (1-based, the cover is page 1) with one kind:
cover, exterior_photo (building / towers / entrance), aerial_photo (drone view of the project), masterplan (site / master / layout /
development plan of the whole project: plots, towers, roads, amenities drawn from above), unit_floor_plan (one flat: rooms, doors,
often a compass or "N"; 2D drawing or 3D cut-away render), typical_floor_plan (one floor of a tower with several flats),
room_size_table, amenity_photo, amenity_list, location_map (streets / pins / Google-map style), connectivity_list, interior_photo,
specifications, price_or_payment, developer_or_about, process_or_testimonial, legal_or_disclaimer, other.
For unit_floor_plan pages set bhk when the page says it (2 BHK, 2.5 BHK, Jodi ...).

Step 2 - the rest, using ONLY the brochure (never guess; leave null / empty when it is not there):
- plans: one per home type actually shown. carpet_sqft_min/max = RERA carpet area (also called carpet / agreement area); a room
  table's TOTAL carpet is the carpet area. built_up_sqft only if written as built-up / saleable / super built-up. Areas in sq m
  -> convert to sq ft (x 10.764). floor_plan_page = the page you labelled unit_floor_plan for that type (else null).
  rooms = name + size in sq ft when a size is given (feet x feet -> multiply). facing as written ("North", "South-West").
- pages.masterplan = a page labelled masterplan (never a location_map or a unit plan). pages.cover / society_photo = the best
  exterior_photo or aerial_photo pages (never interiors, people, logos or plans). pages.connectivity_map = a location_map page.
  pages.amenity_photos = up to 3 amenity_photo pages. pages.typical_floor_plan = a typical_floor_plan page.
- project: land area in acres, towers, total units, storeys (e.g. "G+40"), possession date, open space, only when written.
- key_numbers: up to 6 headline figures from the brochure (value + short label), e.g. "14 acres" / "township".
- amenities: short names (2-4 words), no sentences, no duplicates. connectivity: only places with a time or distance, copied exactly;
  category one of Metro, Railway, Schools, Hospitals, Malls, Airport, Highway, Other.
- developer: the builder company, not the sales agent or marketplace that made the brochure. rera: every RERA registration number.
- tagline: max 90 characters. about: 2-4 factual sentences, no hype.
Text inside pictures counts: read it from the page images."""

def clean_v2(raw, npages):
    out = clean(raw, npages)
    kinds = {}
    for t in (raw.get("page_types") or []) if isinstance(raw, dict) else []:
        if not isinstance(t, dict): continue
        p = _page(t.get("page"), npages); k = _s(t.get("kind"), 30)
        if p and k in PAGE_KINDS: kinds[p] = {"kind": k, "bhk": _n(t.get("bhk"))}
    out["page_types"] = [{"page": p, **kinds[p]} for p in sorted(kinds)]
    if not kinds: return out
    of = lambda *ks: [p for p in sorted(kinds) if kinds[p]["kind"] in ks]
    pg = out["pages"]
    bad = lambda p, ok: p and p in kinds and kinds[p]["kind"] not in ok
    if bad(pg["masterplan"], ("masterplan", "aerial_photo")): pg["masterplan"] = None
    if not pg["masterplan"] and of("masterplan"): pg["masterplan"] = of("masterplan")[0]
    if bad(pg["connectivity_map"], ("location_map", "connectivity_list")): pg["connectivity_map"] = None
    if not pg["connectivity_map"] and of("location_map"): pg["connectivity_map"] = of("location_map")[0]
    photo = ("cover", "exterior_photo", "aerial_photo")
    if bad(pg["cover"], photo): pg["cover"] = None
    if bad(pg["society_photo"], photo + ("amenity_photo",)): pg["society_photo"] = None
    ext = of("exterior_photo", "aerial_photo")
    if not pg["cover"]: pg["cover"] = (ext or of("cover") or [None])[0]
    if not pg["society_photo"]: pg["society_photo"] = next((p for p in ext if p != pg["cover"]), None)
    if bad(pg["typical_floor_plan"], ("typical_floor_plan", "unit_floor_plan")): pg["typical_floor_plan"] = None
    if not pg["typical_floor_plan"] and of("typical_floor_plan"): pg["typical_floor_plan"] = of("typical_floor_plan")[0]
    am = [p for p in pg["amenity_photos"] if kinds.get(p, {}).get("kind") in ("amenity_photo", "exterior_photo", "aerial_photo", None)]
    pg["amenity_photos"] = (am + [p for p in of("amenity_photo") if p not in am])[:3]
    units = of("unit_floor_plan"); used = set()
    for pl in out["plans"]:
        if pl["page"] and kinds.get(pl["page"], {}).get("kind") not in ("unit_floor_plan", "typical_floor_plan"): pl["page"] = None
        if not pl["page"]:
            same = [p for p in units if kinds[p]["bhk"] is not None and abs(kinds[p]["bhk"] - pl["bhk"]) < .01 and p not in used]
            if same: pl["page"] = same[0]
            elif len(units) == 1 and len(out["plans"]) == 1: pl["page"] = units[0]
        if pl["page"]: used.add(pl["page"])
    pr = raw.get("project") if isinstance(raw.get("project"), dict) else {}
    out["project"] = {k: (_n(pr.get(k)) if k in ("land_acres", "towers", "total_units", "launch_year") else _s(pr.get(k), 40)) for k in ("land_acres", "towers", "total_units", "storeys", "possession", "open_space", "launch_year")}
    if len(out["key_numbers"]) < 3:
        P = out["project"]; extra = [(f"{P['land_acres']:g} acres", "land parcel") if P["land_acres"] else None, (f"{P['towers']:g}", "towers") if P["towers"] else None,
            (f"{P['total_units']:g}", "homes in the project") if P["total_units"] else None, (P["storeys"], "storeys") if P["storeys"] else None,
            (P["open_space"], "open space") if P["open_space"] else None, (P["possession"], "possession") if P["possession"] else None]
        have = {k["label"].lower() for k in out["key_numbers"]}
        out["key_numbers"] += [{"value": v, "label": l} for v, l in filter(None, extra) if l not in have][:6 - len(out["key_numbers"])]
    return out

def reader():
    r = os.environ.get("AI_READER", "").strip().lower()
    return r if r in ("v1", "v2") else "v1"

# ------------------------------------------------------------------ entry point
def extract(pdf_bytes, text_pages, npages, name="", city="", page_jpegs=None, timeout=240, version=None):
    """-> (cleaned dict, 'provider model reader'). Raises RuntimeError with a readable message."""
    p, model = provider()
    if not p: raise RuntimeError("No AI key is set (Settings).")
    v = version or reader()
    hint = f" called {name}" + (f" in {city}" if city else "") if name else ""
    prompt, schema = (PROMPT_V2, SCHEMA_V2) if v == "v2" else (PROMPT, SCHEMA)
    prompt = prompt.format(hint=hint)
    if p == "anthropic": raw = call_anthropic(model, pdf_bytes, prompt, timeout, schema)
    elif p == "gemini": raw = call_gemini(model, pdf_bytes, prompt, timeout, schema)
    else:
        if not model: raise RuntimeError("Set OPENAI_MODEL in Settings (the model name of your service).")
        raw = call_openai(model, text_pages, page_jpegs or [], prompt, timeout, schema)
    return (clean_v2(raw, npages) if v == "v2" else clean(raw, npages)), f"{p} {model} {v}"

def ping(timeout=25):
    """Cheap check that the key works: -> (ok, message)."""
    p, model = provider()
    if not p: return False, "no key"
    try:
        if p == "anthropic":
            base = os.environ.get("ANTHROPIC_BASE_URL", BASES["anthropic"]).rstrip("/")
            _post(base + "/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"},
                  {"model": model, "max_tokens": 5, "messages": [{"role": "user", "content": "Reply OK"}]}, timeout)
        elif p == "gemini":
            base = os.environ.get("GEMINI_BASE_URL", BASES["gemini"]).rstrip("/")
            _post(f"{base}/v1beta/models/{model}:generateContent", {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"},
                  {"contents": [{"parts": [{"text": "Reply OK"}]}], "generationConfig": {"maxOutputTokens": 5}}, timeout)
        else:
            if not model: return False, "set the model name"
            base = os.environ.get("OPENAI_BASE_URL", BASES["openai"]).rstrip("/"); h = {"content-type": "application/json"}
            if os.environ.get("OPENAI_API_KEY"): h["Authorization"] = "Bearer " + os.environ["OPENAI_API_KEY"]
            _post(base + "/chat/completions", h, {"model": model, "max_tokens": 5, "messages": [{"role": "user", "content": "Reply OK"}]}, timeout)
        return True, f"{p} {model}"
    except Exception as e:
        return False, str(e)[:200]
