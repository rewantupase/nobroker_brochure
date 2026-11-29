/* NoBroker builder-brochure importer for the browser and the Android app.
   Same rules as brochure/import_builder.py (the Windows app), rewritten for PDF.js:
   find a brochure PDF on the web (Android app only: browsers block other sites), download it, check it is the right
   building, then read floor-plan types + carpet areas, floor-plan drawings, masterplan, amenities, connectivity,
   key numbers, developer/address/RERA/about text and photos. The result is a brochure Excel (SheetJS) + images.
   Builder brochures are the builder's copyrighted material: use them with permission. */
(function (root) {
'use strict';
const PDFJS = 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/';
const STOP = new Set(['the', 'of', 'by', 'and', 'at', 'in', 'a', 'an']);
const tokens = n => (String(n).toLowerCase().match(/[a-z0-9]+/g) || []).filter(t => t.length > 1 && !STOP.has(t));
const slug = t => String(t).toLowerCase().replace(/[^a-z0-9]+/g, '') || 'type';
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* ------------------------------------------------------------------ web access */
const canSearch = () => !!(root.NBAndroid && root.NBAndroid.http);
const waiting = {};
root.__nbHttpDone = (id, status, type, size, url) => { const w = waiting[id]; if (w) { delete waiting[id]; w({status, type, size, url}); } };

/* GET/POST any address. In the Android app this goes through the app (no browser limits); elsewhere plain fetch. */
async function http(url, {method = 'GET', body = '', type = ''} = {}) {
  if (canSearch()) {
    const id = 'h' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    const done = new Promise(r => { waiting[id] = r; });
    root.NBAndroid.http(id, method, url, body, type);
    const r = await done;
    if (r.status < 0) throw new Error(r.type || 'no connection');
    const bytes = new Uint8Array(r.size); const STEP = 3 * 1024 * 1024;
    for (let o = 0; o < r.size; o += STEP) {
      const b = atob(root.NBAndroid.chunk(id, o, Math.min(STEP, r.size - o)));
      for (let i = 0; i < b.length; i++) bytes[o + i] = b.charCodeAt(i);
    }
    root.NBAndroid.drop(id);
    return {status: r.status, type: r.type || '', url: r.url || url, bytes};
  }
  const res = await fetch(url, {method, body: method === 'POST' ? body : undefined, headers: type ? {'Content-Type': type} : undefined});
  return {status: res.status, type: res.headers.get('content-type') || '', url: res.url || url, bytes: new Uint8Array(await res.arrayBuffer())};
}
const text = r => new TextDecoder('utf-8').decode(r.bytes);

/* free search: DuckDuckGo (html, then lite). Google's result page is not scraped (it answers with a CAPTCHA). */
async function searchWeb(query) {
  const errs = [];
  for (const [ep, name] of [['https://html.duckduckgo.com/html/', 'DuckDuckGo'], ['https://lite.duckduckgo.com/lite/', 'DuckDuckGo Lite']]) {
    try {
      const r = await http(ep, {method: 'POST', body: 'q=' + encodeURIComponent(query), type: 'application/x-www-form-urlencoded'});
      const doc = new DOMParser().parseFromString(text(r), 'text/html'), out = [];
      doc.querySelectorAll('a.result__a, a.result-link').forEach(a => {
        let u = a.getAttribute('href') || '';
        const m = u.match(/[?&]uddg=([^&]+)/); if (m) u = decodeURIComponent(m[1]);
        if (u.startsWith('//')) u = 'https:' + u;
        if (/^https?:/.test(u) && !/duckduckgo\.com/.test(u)) out.push({title: a.textContent.trim(), url: u});
      });
      if (out.length) return {results: out, provider: name};
      errs.push(name + ': no results');
    } catch (e) { errs.push(name + ': ' + e.message); }
  }
  throw new Error('Web search did not work (' + errs.join('; ') + '). Try again in a minute, or paste a link.');
}
const score = (r, name) => { const u = r.url.toLowerCase(), t = (r.title || '').toLowerCase(); let s = 0;
  if (u.split('?')[0].endsWith('.pdf')) s += 6; if (u.includes('brochure') || t.includes('brochure')) s += 3;
  tokens(name).forEach(k => { if (u.includes(k) || t.includes(k)) s += 1; }); return s; };

/* PDF links on a builder's project page */
function pdfLinks(html, base, name, max = 6) {
  const doc = new DOMParser().parseFromString(html, 'text/html'), found = [];
  doc.querySelectorAll('a[href]').forEach(a => {
    let href; try { href = new URL(a.getAttribute('href'), base).href; } catch { return; }
    if (!href.toLowerCase().split('?')[0].includes('.pdf')) return;
    const txt = (a.textContent + ' ' + href).toLowerCase();
    found.push([(txt.includes('brochure') ? 3 : 0) + tokens(name).filter(k => txt.includes(k)).length, href]);
  });
  return [...new Set(found.sort((a, b) => b[0] - a[0]).map(x => x[1]))].slice(0, max);
}

/* search -> candidate PDF links (direct PDFs, or PDFs linked from result pages) */
async function findCandidates(name, city, log) {
  const seen = new Map(); let provider = '';
  for (const q of [`${name} ${city} brochure pdf`.trim(), `${name} ${city} floor plan master plan brochure filetype:pdf`.trim()]) {
    try { const r = await searchWeb(q); provider = r.provider; r.results.forEach(x => { if (!seen.has(x.url)) seen.set(x.url, x); }); }
    catch (e) { if (!seen.size) throw e; break; }
  }
  const ranked = [...seen.values()].sort((a, b) => score(b, name) - score(a, name));
  log(`Search (${provider}): ${ranked.length} results`);
  const cands = [];
  for (const r of ranked.slice(0, 10)) {
    if (r.url.toLowerCase().split('?')[0].endsWith('.pdf')) cands.push({url: r.url, title: r.title});
    else if (cands.length < 8) {
      try { const p = await http(r.url); if (/html/i.test(p.type)) pdfLinks(text(p), p.url, name, 3).forEach(u => cands.push({url: u, title: r.title})); } catch { /* skip */ }
    }
    if (cands.length >= 8) break;
  }
  const uniq = new Map(); cands.forEach(c => { if (!uniq.has(c.url)) uniq.set(c.url, c); });
  return [...uniq.values()].slice(0, 8);
}

/* download one address: a PDF, or a page whose PDF links are tried */
async function download(url, name, log) {
  const r = await http(url);
  const isPdf = b => b.length > 4 && b[0] === 0x25 && b[1] === 0x50 && b[2] === 0x44 && b[3] === 0x46;
  if (isPdf(r.bytes)) return {bytes: r.bytes, url: r.url};
  if (/html/i.test(r.type) || /<html/i.test(text(r).slice(0, 2000))) {
    for (const u of pdfLinks(text(r), r.url, name || 'brochure')) {
      log('Trying ' + u);
      try { const p = await http(u); if (isPdf(p.bytes)) return {bytes: p.bytes, url: p.url}; } catch { /* next */ }
    }
    throw new Error('That page has no brochure PDF link.');
  }
  throw new Error('That address is not a PDF.');
}

/* ------------------------------------------------------------------ PDF.js */
let pdfjsReady = null;
function loadPdfJs() {
  if (root.pdfjsLib) return Promise.resolve(root.pdfjsLib);
  if (!pdfjsReady) pdfjsReady = new Promise((ok, bad) => {
    const s = document.createElement('script'); s.src = PDFJS + 'pdf.min.js';
    s.onload = async () => {
      try {   /* the worker must come from this page's origin: load it as a blob */
        const w = await (await fetch(PDFJS + 'pdf.worker.min.js')).text();
        root.pdfjsLib.GlobalWorkerOptions.workerSrc = URL.createObjectURL(new Blob([w], {type: 'text/javascript'}));
      } catch { /* PDF.js falls back to working without a worker */ }
      ok(root.pdfjsLib);
    };
    s.onerror = () => bad(new Error('Could not load the PDF reader. Check the internet connection.'));
    document.head.appendChild(s);
  });
  return pdfjsReady;
}

class Doc {
  static async open(bytes) { const lib = await loadPdfJs(); const d = new Doc(); d.lib = lib; d.pdf = await lib.getDocument({data: bytes}).promise; d.n = d.pdf.numPages; d.text = []; d.renders = {}; return d; }
  async readText(onPage) {
    for (let i = 1; i <= this.n; i++) {
      const p = await this.pdf.getPage(i), tc = await p.getTextContent(), rows = [];
      for (const it of tc.items) { if (!it.str) continue; const y = it.transform[5], x = it.transform[4], h = Math.abs(it.transform[3]) || 10;
        let row = rows.find(r => Math.abs(r.y - y) < Math.max(2.5, h * 0.35)); if (!row) rows.push(row = {y, h, items: []}); row.items.push({x, s: it.str}); }
      rows.sort((a, b) => b.y - a.y);
      let out = '', prev = null;
      for (const r of rows) { const line = r.items.sort((a, b) => a.x - b.x).map(t => t.s).join(' ').replace(/[ \t]+/g, ' ').trim(); if (!line) continue;
        if (prev && prev.y - r.y > Math.max(r.h, prev.h) * 1.9) out += '\n'; out += line + '\n'; prev = r; }
      this.text.push(out); if (onPage) onPage(i, this.n);
    }
  }
  async page(i) { return this.pdf.getPage(i + 1); }
  async render(i, scale = 1.6) {
    if (!this.renders[i]) {
      const p = await this.page(i), vp = p.getViewport({scale}), c = document.createElement('canvas');
      c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height);
      const ctx = c.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
      await p.render({canvasContext: ctx, viewport: vp}).promise;
      this.renders[i] = {canvas: c, vp};
    }
    return this.renders[i];
  }
  /* embedded pictures on page i: [{share, canvas}] largest first (positions from the drawing commands) */
  async pictures(i) {
    const p = await this.page(i), ops = await p.getOperatorList(), O = this.lib.OPS, U = this.lib.Util, view = p.view;
    const pw = view[2] - view[0], ph = view[3] - view[1]; let ctm = [1, 0, 0, 1, 0, 0]; const stack = [], boxes = [];
    for (let k = 0; k < ops.fnArray.length; k++) {
      const fn = ops.fnArray[k], a = ops.argsArray[k];
      if (fn === O.save) stack.push(ctm);
      else if (fn === O.restore) ctm = stack.pop() || ctm;
      else if (fn === O.transform) ctm = U.transform(ctm, a);
      else if (fn === O.paintFormXObjectBegin) { stack.push(ctm); if (a && a[0]) ctm = U.transform(ctm, a[0]); }
      else if (fn === O.paintFormXObjectEnd) ctm = stack.pop() || ctm;
      else if (fn === O.paintImageXObject || fn === O.paintInlineImageXObject || fn === O.paintJpegXObject) {
        const pts = [[0, 0], [1, 0], [0, 1], [1, 1]].map(([x, y]) => U.applyTransform([x, y], ctm));
        const xs = pts.map(q => q[0]), ys = pts.map(q => q[1]);
        boxes.push([Math.max(view[0], Math.min(...xs)), Math.max(view[1], Math.min(...ys)), Math.min(view[2], Math.max(...xs)), Math.min(view[3], Math.max(...ys))]);
      }
    }
    const out = []; if (!boxes.length) return out;
    const {canvas, vp} = await this.render(i);
    for (const b of boxes) {
      const w = b[2] - b[0], h = b[3] - b[1]; if (w < 30 || h < 30) continue;
      const share = (w * h) / (pw * ph); if (share < 0.03) continue;
      const r = vp.convertToViewportRectangle(b), x0 = Math.max(0, Math.floor(Math.min(r[0], r[2]))), y0 = Math.max(0, Math.floor(Math.min(r[1], r[3])));
      const x1 = Math.min(canvas.width, Math.ceil(Math.max(r[0], r[2]))), y1 = Math.min(canvas.height, Math.ceil(Math.max(r[1], r[3])));
      if (x1 - x0 < 20 || y1 - y0 < 20) continue;
      out.push({share, canvas: crop(canvas, x0, y0, x1 - x0, y1 - y0)});
    }
    return out.sort((a, b) => b.share - a.share);
  }
}

/* ------------------------------------------------------------------ picture helpers */
function crop(c, x, y, w, h) { const o = document.createElement('canvas'); o.width = w; o.height = h; o.getContext('2d').drawImage(c, x, y, w, h, 0, 0, w, h); return o; }
function small(c, n) { const k = Math.min(1, n / Math.max(c.width, c.height)), o = document.createElement('canvas'); o.width = Math.max(1, Math.round(c.width * k)); o.height = Math.max(1, Math.round(c.height * k));
  o.getContext('2d').drawImage(c, 0, 0, o.width, o.height); return o.getContext('2d').getImageData(0, 0, o.width, o.height).data; }
function looksLikePlan(c) {   /* plans: mostly white or pale, little colour */
  const d = small(c, 120); let sat = 0, white = 0; const n = d.length / 4;
  for (let i = 0; i < d.length; i += 4) { const mx = Math.max(d[i], d[i + 1], d[i + 2]), mn = Math.min(d[i], d[i + 1], d[i + 2]), s = mx ? (mx - mn) / mx : 0;
    sat += s; if (mx > 215 && s * 255 < 40) white++; }
  return sat / n < 0.22 && white / n > 0.40;
}
function ahash(c) { const o = document.createElement('canvas'); o.width = 8; o.height = 8; o.getContext('2d').drawImage(c, 0, 0, 8, 8);
  const d = o.getContext('2d').getImageData(0, 0, 8, 8).data, g = []; for (let i = 0; i < d.length; i += 4) g.push((d[i] * 299 + d[i + 1] * 587 + d[i + 2] * 114) / 1000);
  const m = g.reduce((a, b) => a + b, 0) / 64; return g.map(v => v > m ? 1 : 0); }
const same = (a, b) => a.reduce((n, v, i) => n + (v !== b[i] ? 1 : 0), 0) <= 5;
function trim(c, pad = 10) {
  const ctx = c.getContext('2d'), d = ctx.getImageData(0, 0, c.width, c.height).data; let x0 = c.width, y0 = c.height, x1 = -1, y1 = -1;
  for (let y = 0; y < c.height; y += 2) for (let x = 0; x < c.width; x += 2) { const i = (y * c.width + x) * 4;
    if (255 - d[i] > 18 || 255 - d[i + 1] > 18 || 255 - d[i + 2] > 18) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
  if (x1 < 0) return c;
  x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad); x1 = Math.min(c.width, x1 + pad); y1 = Math.min(c.height, y1 + pad);
  return crop(c, x0, y0, x1 - x0, y1 - y0);
}
function fitSize(c, max = 2200) { const k = Math.min(1, max / Math.max(c.width, c.height)); if (k === 1) return c;
  const o = document.createElement('canvas'); o.width = Math.round(c.width * k); o.height = Math.round(c.height * k); o.getContext('2d').drawImage(c, 0, 0, o.width, o.height); return o; }
const toBlob = (c, kind) => new Promise(r => fitSize(c).toBlob(r, kind === 'photo' ? 'image/jpeg' : 'image/png', 0.88));

/* ------------------------------------------------------------------ reading the text (same rules as import_builder.py) */
const AMEN = ['gym', 'pool', 'club', 'court', 'track', 'garden', 'park', 'play', 'yoga', 'library', 'lounge', 'theatre', 'theater', 'spa', 'jogging', 'cycl', 'skate', 'cricket', 'tennis',
  'badminton', 'basketball', 'squash', 'amphitheatre', 'party', 'banquet', 'senior', 'pet ', 'creche', 'meditation', 'reflexology', 'hammock', 'butterfly', 'steam', 'sauna', 'jacuzzi',
  'terrace', 'deck', 'lawn', 'co-working', 'coworking', 'cafe', 'café', 'multipurpose', 'football', 'golf', 'sports', 'fitness', 'walking', 'plaza', 'kids', 'children', 'pavilion',
  'barbecue', 'bbq', 'gazebo', 'arena', 'studio', 'zone', 'hall'];
const CATS = [['Sports', ['court', 'cricket', 'tennis', 'badminton', 'basketball', 'squash', 'skate', 'cycl', 'jogging', 'track', 'football', 'swim', 'pool', 'golf', 'sports', 'arena']],
  ['Wellness', ['gym', 'yoga', 'meditation', 'spa', 'steam', 'sauna', 'jacuzzi', 'reflexology', 'wellness', 'fitness', 'walking', 'hammock', 'butterfly']], ['Kids', ['play', 'creche', 'kids', 'children', 'child']]];
const LOC_CATS = [['Metro', ['metro', 'station', 'railway', 'rail']], ['Malls', ['mall', 'market', 'plaza', 'retail']], ['Schools', ['school', 'college', 'academy', 'university', 'institute']],
  ['Hospitals', ['hospital', 'clinic', 'medical', 'nursing']], ['Highways', ['highway', 'expressway', 'road', 'bridge', 'nh ', 'link']], ['Airport', ['airport']]];
const BAD_AMEN = ['rera', 'price', 'call', 'visit', 'sq ', 'sqft', 'rs.', '₹', 'disclaimer', 'terms', 'www', '@'];
const catOf = (t, table, dflt) => { t = t.toLowerCase(); for (const [c, ws] of table) if (ws.some(w => t.includes(w))) return c; return dflt; };
const bhkLabel = b => Number.isInteger(b) ? `${b} BHK` : `${b} BHK`;
const AREA = /(\d{3,4}(?:\.\d+)?)\s*(?:sq\.?\s*ft\.?|sqft|sft|sq\.?\s*feet)/gi;
const BHK_RE = /(?<![\d.])(\d(?:\.\d)?)\s*(?:-|\s)?\s*(?:BHK|B\.H\.K|BR\b)/gi;

function findConfigs(pages) {
  const cfg = {};
  pages.forEach((txt, pi) => {
    const flat = txt.replace(/\n/g, ' '), bhks = [];
    for (const m of flat.matchAll(BHK_RE)) {
      const b = parseFloat(m[1]); if (b < 1 || b > 6) continue; bhks.push(b);
      const c = cfg[b] || (cfg[b] = {areas: [], pages: new Set(), mentions: 0}); c.pages.add(pi); c.mentions++;
      const ctx = flat.slice(Math.max(0, m.index - 40), m.index + m[0].length + 170);
      for (const a of ctx.matchAll(AREA)) { const v = parseFloat(a[1]); if (v >= 250 && v <= 9000) c.areas.push(v); }
    }
    const uniq = [...new Set(bhks)];
    if (uniq.length === 1) for (const a of flat.matchAll(/carpet\s*area[^\d]{0,25}(\d{3,4}(?:\.\d+)?)/gi)) { const v = parseFloat(a[1]); if (v >= 250 && v <= 9000) cfg[uniq[0]].areas.push(v); }
  });
  for (const b in cfg) if (!cfg[b].areas.length && cfg[b].mentions < 2) delete cfg[b];
  return cfg;
}
function findAmenities(pages, limit = 24) {
  const idx = pages.map((t, i) => /amenit|lifestyle|facilit|club\s*house|clubhouse/i.test(t) ? i : -1).filter(i => i >= 0);
  const seen = new Set(), out = [];
  for (const i of (idx.length ? idx : pages.map((_, i) => i))) for (const line of pages[i].split(/[\n•●▪■◆✓✔➢►▶|]+/)) for (const part of line.split(/,|;| & (?=[A-Z])/)) {
    const a = part.replace(/^[\s\-–—*·.\d)]+/, '').replace(/^[ .:]+|[ .:]+$/g, ''); if (a.length < 3 || a.length > 42 || (a.match(/\d/g) || []).length > 3) continue;
    const al = a.toLowerCase(); if (BAD_AMEN.some(b => al.includes(b)) || !AMEN.some(w => al.includes(w)) || seen.has(al)) continue;
    seen.add(al); out.push([a[0].toUpperCase() + a.slice(1), catOf(a, CATS, 'Community')]); if (out.length >= limit) return out;
  }
  return out;
}
function findLocations(pages, limit = 30) {
  const out = [], seen = new Set();
  const p1 = /([A-Za-z][A-Za-z0-9&'.,/() \-]{2,55}?)\s*[:\-–—|]?\s*(\d{1,2}(?:\.\d+)?)\s*(mins?|minutes?|kms?|kilomet\w+)\b/gi;
  const p2 = /(\d{1,2}(?:\.\d+)?)\s*(mins?|minutes?|kms?)\s*(?:to|from|drive to|away from)?\s+([A-Z][A-Za-z0-9&'.,/() \-]{2,50})/gi;
  for (const txt of pages) for (const line of txt.split('\n')) for (const [re, ni, vi, ui] of [[p1, 1, 2, 3], [p2, 3, 1, 2]]) for (const m of line.matchAll(re)) {
    let n = m[ni].replace(/\s+/g, ' ').replace(/^[ \-–—:|,.()]+|[ \-–—:|,.()]+$/g, '').replace(/^(?:and|to|from|at|drive|approx\.?|approximately)\s+/i, '');
    if (n.length < 3 || !/[A-Za-z]{3}/.test(n) || seen.has(n.toLowerCase()) || /carpet|sq|floor|bhk|booking|possession|price|per month/i.test(n)) continue;
    const u = m[ui].toLowerCase(), v = parseFloat(m[vi]);
    seen.add(n.toLowerCase()); out.push([catOf(n, LOC_CATS, 'Nearby'), n.slice(0, 60), u.startsWith('min') ? `${v} min` : `${v} km`]);
    if (out.length >= limit) return out;
  }
  return out;
}
function findHighlights(pages) {
  const full = pages.join('\n'), out = []; const add = (v, l) => { if (out.length < 7 && !out.some(x => x[1] === l)) out.push([v, l]); };
  let m = full.match(/(\d+(?:\.\d+)?)\s*[- ]?\s*acres?\b/i); if (m && parseFloat(m[1]) >= 1) add(String(parseFloat(m[1])), 'acres of land');
  m = full.match(/(\d+)\s*(?:towers?|buildings?|wings?)\b/i); if (m && +m[1] >= 1 && +m[1] <= 200) add(m[1], 'towers');
  m = full.match(/(\d[\d,]{1,6})\+?\s*(?:apartments?|homes|residences|units|flats|families)\b/i); if (m) add(m[1], 'homes in the project');
  m = full.match(/(\d{2,3})\s*%\s*(?:open|green|landscap)/i); if (m) add(m[1] + '%', 'open space');
  m = full.match(/(?:G\s*\+\s*|up to\s+)(\d{1,2})\s*(?:floors?|storeys?|stories)?/i); if (m && +m[1] >= 5 && +m[1] <= 90) add('G+' + m[1], 'floors');
  m = full.match(/(\d{2,3})\+?\s*(?:amenities|facilities)\b/i); if (m) add(m[1] + '+', 'amenities');
  return out;
}
function findFacts(pages, name) {
  const first = pages.slice(0, 6).join('\n'), f = {};
  let m = pages.join('\n').match(/\b(P\d{11})\b/); if (m) f.rera = m[1];
  m = first.match(/(?:developed by|developer|builder|a project by|presented by|brought to you by)\s*[:\-]?\s*([A-Z][A-Za-z&.\- ]{2,40})/); if (m) f.developer = m[1].replace(/[ .\-]+$/, '');
  m = first.match(/(?:address|located (?:at|in|on)|site address)\s*[:\-]?\s*([^\n]{12,130})/i); if (m) f.address = m[1].replace(/[ .]+$/, '');
  const tk = tokens(name); let best = '';
  for (const para of pages.slice(0, 5).join('\n').split(/\n\s*\n/)) { const p = para.replace(/\s*\n\s*/g, ' ').trim();
    if (p.length >= 180 && p.length <= 700 && (!tk.length || tk.some(t => p.toLowerCase().includes(t))) && p.length > best.length && (p.match(/\./g) || []).length >= 2) best = p; }
  if (best) f.about = best;
  return f;
}
function planPages(pages) {
  const out = [];
  pages.forEach((txt, i) => { const flat = txt.replace(/\n/g, ' ');
    if (!/floor\s*plans?|unit\s*plans?|typical\s*plans?|apartment\s*plans?|flat\s*plans?|unit\s*layouts?|carpet\s*area/i.test(flat)) return;
    const b = [...new Set([...flat.matchAll(/(?<![\d.])(\d(?:\.\d)?)\s*(?:-|\s)?\s*(?:BHK|BR\b)/gi)].map(m => parseFloat(m[1])).filter(v => v >= 1 && v <= 6))].sort();
    if (b.length) out.push([i, b]); });
  return out;
}
async function pickPlan(doc, i) {
  const pics = await doc.pictures(i);
  for (const p of pics) if (p.share >= 0.08 && looksLikePlan(p.canvas)) return [p.canvas, `page ${i + 1}, drawing`];
  const big = pics.filter(p => p.share >= 0.25);
  if (!pics.length || !big.length) return [trim((await doc.render(i)).canvas), `page ${i + 1}, whole page (the drawing is line art)`];
  return [big[0].canvas, `page ${i + 1}, largest picture`];
}

/* ------------------------------------------------------------------ extract */
async function extract(bytes, name, only, log) {
  log('Opening the PDF…');
  const doc = await Doc.open(bytes); const R = [];
  await doc.readText((i, n) => { if (i === 1 || i === n || i % 5 === 0) log(`Reading text: page ${i} of ${doc.n}`); });
  const pages = doc.text;
  if (name) { const tk = tokens(name), t = pages.slice(0, 8).join(' ').toLowerCase(), rel = tk.length ? tk.filter(k => t.includes(k)).length / tk.length : 1;
    R.push(['name check', `${Math.round(rel * 100)}% of the name's words found`, rel >= 0.6 ? 'looks right' : 'CHECK: this may be another building']); }
  const data = {name, plans: [], images: {}, amenities: [], location: [], highlights: [], facts: {}, report: R, pages: doc.n};
  const used = [];
  const keep = (slot, c, where, kind = 'photo') => { const h = ahash(c); if (used.some(u => same(u, h)) && !['cover', 'society'].includes(slot)) return false;
    used.push(h); data.images[slot] = {canvas: c, kind}; R.push([`picture: ${slot}`, `${c.width}×${c.height}`, where]); return true; };
  /* floor plans + masterplan */
  const cfg = findConfigs(pages);
  for (const b of Object.keys(cfg).map(Number).sort((a, c) => a - c)) { const ar = cfg[b].areas, mn = Math.round(Math.min(...ar)), mx = Math.round(Math.max(...ar));
    data.plans.push({type: bhkLabel(b), bhk: b, carpet: ar.length ? (mn !== mx ? `${mn}-${mx}` : `${mn}`) : '', canvas: null});
    R.push([`layout ${bhkLabel(b)}`, ar.length ? `carpet ${data.plans.at(-1).carpet} sq ft` : 'no carpet area found', 'pages ' + [...cfg[b].pages].sort((a, c) => a - c).map(p => p + 1).join(', ')]); }
  log('Looking for floor plans…');
  const done = new Set();
  for (const [i, bhks] of planPages(pages)) {
    if (done.has(i)) continue;
    const types = data.plans.filter(p => bhks.includes(p.bhk) && !p.canvas);
    if (!types.length && bhks.length && !data.plans.some(p => p.bhk === bhks[0])) { data.plans.push({type: bhkLabel(bhks[0]), bhk: bhks[0], carpet: '', canvas: null}); types.push(data.plans.at(-1)); }
    if (!types.length) continue;
    const [c, where] = await pickPlan(doc, i);
    for (const p of (bhks.length === 1 ? types.slice(0, 1) : types)) { p.canvas = c; R.push([`floor plan ${p.type}`, `${c.width}×${c.height}`, where]); }
    done.add(i);
  }
  data.plans.forEach(p => { if (!p.canvas) R.push([`floor plan ${p.type}`, 'NOT FOUND', 'add the picture by hand']); });
  const mp = pages.findIndex(t => /master\s*plan|site\s*plan|layout\s*plan|project\s*layout/i.test(t) && !/floor\s*plans?/i.test(t));
  if (mp >= 0) { log('Masterplan on page ' + (mp + 1)); let [c, where] = await pickPlan(doc, mp);
    if (!looksLikePlan(c)) { const pics = await doc.pictures(mp); if (pics.length) { c = pics[0].canvas; where = `page ${mp + 1}, largest picture`; } }
    keep('masterplan', c, where, 'plan'); }
  else R.push(['picture: masterplan', 'NOT FOUND', 'no page mentions master plan or site plan']);
  if (only === 'plans') return data;
  /* text */
  data.facts = findFacts(pages, name);
  for (const k of ['developer', 'address', 'about', 'rera']) R.push([k, (data.facts[k] || '').slice(0, 90) || 'NOT FOUND', data.facts[k] ? 'found in the text' : 'fill in by hand']);
  data.highlights = findHighlights(pages); R.push(['key numbers', data.highlights.map(([v, l]) => `${v} ${l}`).join(', ') || 'NOT FOUND', 'from the text']);
  data.amenities = findAmenities(pages); R.push(['amenities', `${data.amenities.length} found`, 'amenities pages']);
  data.location = findLocations(pages); R.push(['connectivity', `${data.location.length} places with time or distance`, 'location pages']);
  /* photos */
  log('Picking photos…');
  const early = [];
  for (let i = 0; i < Math.min(doc.n, 4); i++) for (const p of await doc.pictures(i)) if (p.share >= 0.12 && !looksLikePlan(p.canvas)) early.push({...p, i});
  early.sort((a, b) => b.share - a.share);
  if (early.length) keep('cover', early[0].canvas, `page ${early[0].i + 1}, largest photo`); else if (doc.n) keep('cover', (await doc.render(0)).canvas, 'page 1');
  const h0 = early.length ? ahash(early[0].canvas) : null, soc = early.slice(1).find(p => !h0 || !same(ahash(p.canvas), h0));
  if (soc) keep('society', soc.canvas, `page ${soc.i + 1}, second photo`);
  const ph = [];
  for (const [i, t] of pages.entries()) if (/amenit|lifestyle|club\s*house|facilit/i.test(t)) for (const p of await doc.pictures(i)) if (p.share >= 0.04 && !looksLikePlan(p.canvas)) ph.push({...p, i});
  ph.sort((a, b) => b.share - a.share); let n = 0;
  for (const p of ph) { if (n >= 3) break; if (keep(`amenity_${n + 1}`, p.canvas, `page ${p.i + 1}`)) n++; }
  for (const [i, t] of pages.entries()) if (/location|connectivity|neighbourhood|neighborhood/i.test(t)) { const pics = (await doc.pictures(i)).filter(p => p.share >= 0.06); if (pics.length && keep('connectivity', pics[0].canvas, `page ${i + 1}`)) break; }
  return data;
}

/* ------------------------------------------------------------------ results: images + workbook */
async function images(data) {   /* -> {files: {'cover.jpg': Blob}, links: {slot: 'images/cover.jpg'}} */
  const files = {}, links = {};
  const put = async (slot, c, kind) => { const f = `${slot}.${kind === 'photo' ? 'jpg' : 'png'}`; files[f] = await toBlob(c, kind); links[slot] = 'images/' + f; };
  for (const [slot, v] of Object.entries(data.images)) await put(slot, v.canvas, v.kind);
  for (const p of data.plans) if (p.canvas) await put(`${slug(p.type)}_layout`, p.canvas, 'plan');
  return {files, links};
}
function workbook(data, links) {
  const X = root.XLSX, wb = X.utils.book_new(), f = data.facts || {}, add = (name, rows) => X.utils.book_append_sheet(wb, X.utils.aoa_to_sheet(rows), name);
  add('society', [['key', 'value'], ['name', data.name || 'Imported society'], ['locality', ''], ['city', ''], ['developer', f.developer || ''], ['tagline', ''],
    ['about_society', f.about || ''], ['address', f.address || ''], ['rera', f.rera || ''], ['floors', (data.highlights.find(h => h[1] === 'floors') || [''])[0]]]);
  add('units', [['unit_id', 'tower', 'floor', 'bhk', 'floor_plan_type', 'area_sqft', 'facing', 'parking', 'price_lac', 'status']]);
  add('floor_plans', [['floor_plan_type', 'bhk', 'carpet_sqft', 'builtup_sqft', 'vastu'], ...data.plans.map(p => [p.type, p.bhk, p.carpet, '', ''])]);
  add('amenities', [['name', 'category'], ...data.amenities]);
  add('location', [['category', 'name', 'time'], ...data.location]);
  add('highlights', [['value', 'label'], ...data.highlights]);
  add('nearby', [['name', 'locality', 'from_2bhk_lac', 'from_3bhk_lac', 'show_bhk']]);
  add('images', [['slot', 'what to put', 'page', 'link_or_file'], ...Object.entries(links).map(([s, l]) => [s, '', '', l])]);
  add('import_report', [['field', 'value', 'where / status'], ...data.report]);
  return wb;
}

root.NBImport = {canSearch, findCandidates, download, extract, images, workbook, tokens, slug};
})(window);
