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

def call_anthropic(model, pdf_bytes, prompt, timeout=240):
    base = os.environ.get("ANTHROPIC_BASE_URL", BASES["anthropic"]).rstrip("/")
    body = {"model": model, "max_tokens": 8000,
            "tools": [{"name": "brochure", "description": "The structured contents of the brochure.", "input_schema": SCHEMA}],
            "tool_choice": {"type": "tool", "name": "brochure"},
            "messages": [{"role": "user", "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(pdf_bytes).decode()}},
                {"type": "text", "text": prompt}]}]}
    j = _post(base + "/v1/messages", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01", "content-type": "application/json"}, body, timeout)
    for blk in j.get("content", []):
        if blk.get("type") == "tool_use": return blk.get("input") or {}
    raise RuntimeError("Claude returned no structured answer")

def call_gemini(model, pdf_bytes, prompt, timeout=240):
    base = os.environ.get("GEMINI_BASE_URL", BASES["gemini"]).rstrip("/")
    body = {"contents": [{"parts": [{"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf_bytes).decode()}},
                                    {"text": prompt + "\nAnswer with JSON only, following this JSON schema:\n" + json.dumps(SCHEMA)}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    j = _post(f"{base}/v1beta/models/{model}:generateContent", {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "content-type": "application/json"}, body, timeout)
    parts = (((j.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
    return _json_from_text("".join(p.get("text", "") for p in parts))

def call_openai(model, text_pages, page_jpegs, prompt, timeout=240):
    base = os.environ.get("OPENAI_BASE_URL", BASES["openai"]).rstrip("/")
    content = [{"type": "text", "text": prompt + "\nAnswer with JSON only, following this JSON schema:\n" + json.dumps(SCHEMA) + "\n\nThe text of each page:\n" +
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

# ------------------------------------------------------------------ entry point
def extract(pdf_bytes, text_pages, npages, name="", city="", page_jpegs=None, timeout=240):
    """-> (cleaned dict, 'provider model'). Raises RuntimeError with a readable message."""
    p, model = provider()
    if not p: raise RuntimeError("No AI key is set (Settings).")
    hint = f" called {name}" + (f" in {city}" if city else "") if name else ""
    prompt = PROMPT.format(hint=hint)
    if p == "anthropic": raw = call_anthropic(model, pdf_bytes, prompt, timeout)
    elif p == "gemini": raw = call_gemini(model, pdf_bytes, prompt, timeout)
    else:
        if not model: raise RuntimeError("Set OPENAI_MODEL in Settings (the model name of your service).")
        raw = call_openai(model, text_pages, page_jpegs or [], prompt, timeout)
    return clean(raw, npages), f"{p} {model}"
