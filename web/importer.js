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
const canSearch = () => !!((root.NBAndroid && root.NBAndroid.http) || root.NBDesktop);   /* Android app, or the Windows app's local server */
const waiting = {};
root.__nbHttpDone = (id, status, type, size, url) => { const w = waiting[id]; if (w) { delete waiting[id]; w({status, type, size, url}); } };

/* GET/POST any address. In the Android app this goes through the app (no browser limits); elsewhere plain fetch. */
async function http(url, {method = 'GET', body = '', type = ''} = {}) {
  if (root.NBDesktop) {   /* Windows app: its local server fetches the address */
    const res = await fetch('/api/http', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({method, url, body, type})});
    if (res.status !== 200) throw new Error((await res.text()) || 'no connection');
    return {status: +res.headers.get('X-Status') || 200, type: res.headers.get('X-Type') || '', url: res.headers.get('X-Url') || url, bytes: new Uint8Array(await res.arrayBuffer())};
  }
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
  if (root.NBDesktop) {   /* the Windows app can use the search API keys from its Settings, then DuckDuckGo */
    const r = await fetch('/api/search?q=' + encodeURIComponent(query)); const j = await r.json();
    if (!r.ok) throw new Error(j.error || 'Web search did not work.'); return j;
  }
  /* free engines, no key: each is tried in turn; a busy or blocked engine is skipped */
  const errs = [], q = encodeURIComponent(query);
  const cleanUrl = u => { const m = u.match(/[?&]uddg=([^&]+)/); if (m) u = decodeURIComponent(m[1]); if (u.startsWith('//')) u = 'https:' + u; return u; };
  const html = (r, sel, skip) => { const doc = new DOMParser().parseFromString(text(r), 'text/html'), out = [];
    doc.querySelectorAll(sel).forEach(a => { const u = cleanUrl(a.getAttribute('href') || ''); if (/^https?:/.test(u) && !skip.test(u)) out.push({title: a.textContent.trim(), url: u}); }); return out; };
  const ENGINES = [
    ['DuckDuckGo', () => http('https://html.duckduckgo.com/html/', {method: 'POST', body: 'q=' + q, type: 'application/x-www-form-urlencoded'}), r => html(r, 'a.result__a', /duckduckgo\.com/)],
    ['Bing', () => http('https://www.bing.com/search?format=rss&count=20&q=' + q), r => {   /* Bing's RSS results feed */
      const x = new DOMParser().parseFromString(text(r), 'text/xml'), out = [];
      x.querySelectorAll('item').forEach(it => { const u = (it.querySelector('link') || {}).textContent || ''; if (/^https?:/.test(u.trim())) out.push({title: ((it.querySelector('title') || {}).textContent || '').trim(), url: u.trim()}); });
      return out; }],
    ['Mojeek', () => http('https://www.mojeek.com/search?q=' + q), r => html(r, 'ul.results-standard a.title, a.ob, h2 a.title', /mojeek\.com/)],
    ['DuckDuckGo Lite', () => http('https://lite.duckduckgo.com/lite/', {method: 'POST', body: 'q=' + q, type: 'application/x-www-form-urlencoded'}), r => html(r, 'a.result-link', /duckduckgo\.com/)],
  ];
  for (let round = 0; round < 2; round++) {
    for (const [name, get, parse] of ENGINES) {
      if (round && errs.some(e => e.startsWith(name + ': no connection'))) continue;
      try {
        const r = await get(), out = r.status >= 400 ? [] : parse(r);
        if (out.length) return {results: out, provider: name};
        const t = text(r).slice(0, 4000).toLowerCase();
        errs.push(name + (r.status === 429 || r.status === 202 || /captcha|anomaly|unusual traffic|are you a robot|blocked/.test(t) ? ': busy' : ': no results'));
      } catch (e) { errs.push(name + ': ' + e.message); }
    }
    if (round === 0) await sleep(2500);   /* one more try after a short pause */
  }
  const busy = errs.filter(e => /busy/.test(e)).length;
  throw new Error((busy ? 'The search engines are busy right now (they limit searches from one phone or network). ' : 'Web search found nothing. ')
    + 'Try again in a minute, or paste the brochure link under Link. Details: ' + [...new Set(errs)].join('; '));
}
const score = (r, name) => { const u = r.url.toLowerCase(), t = (r.title || '').toLowerCase(); let s = 0;
  if (u.split('?')[0].endsWith('.pdf')) s += 6; if (u.includes('brochure') || t.includes('brochure')) s += 3;
  tokens(name).forEach(k => { if (u.includes(k) || t.includes(k)) s += 1; });
  if (/complian|form[-_ ]?v|\bec[-_]|report|approval|noc\b|certificate|disclos|format|annexure|agreement|sanction|environment|quarterly|financial|audit/i.test(u + ' ' + t)) s -= 8;   /* paperwork, not brochures */
  return s; };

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
  for (const q of [`${name} ${city} brochure pdf`.trim(), `${name} ${city} floor plan brochure filetype:pdf`.trim()]) {
    try { const r = await searchWeb(q); provider = r.provider; r.results.forEach(x => { if (!seen.has(x.url)) seen.set(x.url, x); }); }
    catch (e) { if (!seen.size) throw e; break; }
    if ([...seen.values()].filter(x => /\.pdf(\?|$)/i.test(x.url)).length >= 3) break;   /* enough brochures: skip the second search */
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
  return [...uniq.values()].sort((a, b) => score(b, name) - score(a, name)).slice(0, 8);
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
  static async open(bytes) { const lib = await loadPdfJs(); const d = new Doc(); d.lib = lib; d.pdf = await lib.getDocument({data: bytes.slice(0)}).promise;   /* a copy: PDF.js takes over the buffer it is given */ d.n = d.pdf.numPages; d.text = []; d.renders = {}; return d; }
  async readText(onPage) {
    for (let i = 1; i <= this.n; i++) {
      const p = await this.pdf.getPage(i), tc = await p.getTextContent(), rows = [];
      for (const it of tc.items) { if (!it.str || !it.str.trim()) continue; const y = it.transform[5], x = it.transform[4], h = Math.abs(it.transform[3]) || 10;
        let row = rows.find(r => Math.abs(r.y - y) < Math.max(2.5, h * 0.35)); if (!row) rows.push(row = {y, h, items: []}); row.items.push({x, w: it.width || 0, h, s: it.str}); }
      rows.sort((a, b) => b.y - a.y);
      let out = '', prev = null;
      for (const r of rows) {
        /* a wide gap between two pieces of text is a column break: keep it as a tab so side-by-side items stay apart */
        let line = '', end = null;
        for (const t of r.items.sort((a, b) => a.x - b.x)) {
          const gap = end === null ? 0 : t.x - end;
          line += end === null ? t.s : (gap > Math.max(9, t.h * 1.1) ? '\t' : (gap > t.h * 0.12 && !/\s$/.test(line) && !/^\s/.test(t.s) ? ' ' : '')) + t.s;
          end = Math.max(end === null ? -1e9 : end, t.x + t.w);
        }
        line = line.split('\t').map(c => c.replace(/\s+/g, ' ').trim()).filter(Boolean).join('\t'); if (!line) continue;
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

/* ------------------------------------------------------------------ reading the text
   Lines keep column breaks as tabs: "Majiwada Junction 2 min<TAB>Lake Shore Mall 2 min" -> two cells. */
const AMEN = ['gym', 'pool', 'club', 'court', 'track', 'garden', 'park', 'play', 'yoga', 'library', 'lounge', 'theatre', 'theater', 'cinema', 'spa', 'jogging', 'cycl', 'skate', 'cricket',
  'tennis', 'badminton', 'basketball', 'squash', 'amphitheatre', 'party', 'banquet', 'senior', 'pet ', 'creche', 'meditation', 'reflexology', 'hammock', 'butterfly', 'steam', 'sauna',
  'jacuzzi', 'terrace', 'deck', 'lawn', 'co-working', 'coworking', 'cafe', 'café', 'multipurpose', 'multi-purpose', 'football', 'golf', 'sports', 'fitness', 'walking', 'plaza', 'kids',
  'children', 'pavilion', 'barbecue', 'bbq', 'gazebo', 'arena', 'studio', 'zone', 'hall', 'pitch', 'rink', 'path', 'temple', 'games', 'aerobics', 'dance', 'music', 'garden'];
const CATS = [['Sports', ['court', 'cricket', 'tennis', 'badminton', 'basketball', 'squash', 'skate', 'cycl', 'jogging', 'track', 'football', 'swim', 'pool', 'golf', 'sports', 'arena', 'pitch', 'rink', 'games']],
  ['Wellness', ['gym', 'yoga', 'meditation', 'spa', 'steam', 'sauna', 'jacuzzi', 'reflexology', 'wellness', 'fitness', 'walking', 'hammock', 'butterfly', 'aerobics']],
  ['Kids', ['play', 'creche', 'kids', 'children', 'child']]];
const LOC_CATS = [['Metro', ['metro', 'station', 'railway', 'rail']], ['Malls', ['mall', 'market', 'plaza', 'retail', 'hypercity', 'dmart', 'd-mart']], ['Schools', ['school', 'college', 'academy', 'university', 'institute', 'vidyalaya']],
  ['Hospitals', ['hospital', 'clinic', 'medical', 'nursing', 'healthcare']], ['Highways', ['highway', 'expressway', 'road', 'bridge', 'nh ', 'link', 'flyover']], ['Airport', ['airport']],
  ['Business', ['bkc', 'business', 'it park', 'tech park', 'office', 'sez']]];
const NOT_AMEN = /\b(bhk|sq\.? ?ft|sqft|carpet|built|ceiling|apartments?|homes|towers?|floors?|pric\w*|charges?|parking|fees?|registration|stamp|maintenance|legal|renovat\w*|possession|rera|loan|emi|membership|includes?|transparent|views?)\b|₹|www|@|https?:/i;
const catOf = (t, table, dflt) => { t = t.toLowerCase(); for (const [c, ws] of table) if (ws.some(w => t.includes(w))) return c; return dflt; };
const bhkLabel = b => `${b} BHK`;
const cells = line => line.split('\t').map(c => c.trim()).filter(Boolean);
const num = v => parseFloat(String(v).replace(/,/g, ''));
const NUMV = '(\\d{1,2},\\d{3}|\\d{3,4})(?:\\.\\d+)?';
const UNIT = '\\s*(?:sq\\.?\\s*ft\\.?|sqft|sft|sq\\.?\\s*feet|square\\s*feet)';
const AREA = new RegExp(NUMV + '(?:\\s*(?:–|-|to)\\s*' + NUMV + ')?' + UNIT, 'gi');
const BHK_RE = /(?<![\d.])(\d(?:\.\d)?)\s*(?:-|\s)?\s*(?:BHK|B\.H\.K|BR\b|bed(?:room)?s?\b)/gi;
const areasIn = t => { const out = []; for (const m of t.matchAll(AREA)) for (const g of [m[1], m[2]]) { if (!g) continue; const v = num(g); if (v >= 250 && v <= 9000) out.push(v); } return out; };

function findConfigs(pages) {
  const cfg = {}, ensure = b => cfg[b] || (cfg[b] = {areas: [], pages: new Set(), mentions: 0, rooms: [], facing: ''});
  const all = new Set();
  pages.forEach((txt, pi) => {
    const flat = txt.replace(/\s+/g, ' '), ms = [...flat.matchAll(BHK_RE)].filter(m => { const b = parseFloat(m[1]); return b >= 1 && b <= 6; });
    ms.forEach((m, k) => {
      const b = parseFloat(m[1]); all.add(b); const c = ensure(b); c.pages.add(pi); c.mentions++;
      /* the area that belongs to this BHK: right after it, before the next BHK mention */
      const stop = k + 1 < ms.length ? ms[k + 1].index : flat.length, ctx = flat.slice(m.index + m[0].length, Math.min(stop, m.index + 200));
      areasIn(ctx).forEach(v => c.areas.push(v));
    });
  });
  const only = all.size === 1 ? [...all][0] : null;
  pages.forEach((txt, pi) => {
    const pageB = [...new Set([...txt.matchAll(BHK_RE)].map(m => parseFloat(m[1])).filter(b => b >= 1 && b <= 6))];
    const owner = pageB.length === 1 ? pageB[0] : only; if (owner === null) return;
    const c = ensure(owner);
    /* "CARPET AREA 1019" / "RERA Carpet Area 641.72" without a unit */
    for (const m of txt.matchAll(/carpet\s*area[^\d\n]{0,30}(\d{1,2},\d{3}|\d{3,4})(?:\.\d+)?/gi)) { const v = num(m[1]); if (v >= 250 && v <= 9000) c.areas.push(v); }
    /* room size table: "Kitchen 81", "Master Bedroom 1 198" */
    if (/room\s*(?:area|size)|room\s*dimensions|area\s*statement/i.test(txt)) for (const line of txt.split('\n')) {
      /* "Kitchen | 81" (name and size in separate columns) or "Kitchen 81" in one */
      const cs = cells(line), pairs = [];
      cs.forEach(c => { const prev = pairs[pairs.length - 1];
        if (/^\d{2,4}(?:\.\d+)?$/.test(c) && prev && prev.length === 1) prev.push(c); else { const m = c.match(/^([A-Za-z].*?)\s+(\d{2,4}(?:\.\d+)?)$/); pairs.push(m ? [m[1], m[2]] : [c]); } });
      for (const [nm, v] of pairs) if (v && /^[A-Za-z][A-Za-z0-9 &/'.()-]{2,40}$/.test(nm) && !/carpet|total|built|super|\barea\b|internal walls|estimated|agreement|measured/i.test(nm) && num(v) < 1000) c.rooms.push([nm.trim(), v]);
    }
    const f = txt.match(/\b(north|south|east|west)(?:[\s-]+(east|west))?\s+facing\b/i);
    if (f && !c.facing) c.facing = (f[1][0].toUpperCase() + f[1].slice(1).toLowerCase()) + (f[2] ? '-' + f[2][0].toUpperCase() + f[2].slice(1).toLowerCase() : '');
  });
  for (const b in cfg) if (!cfg[b].areas.length && cfg[b].mentions < 2 && !cfg[b].rooms.length) delete cfg[b];
  return cfg;
}

function findAmenities(pages, limit = 30) {
  /* pages with an amenities heading (a short line), else every page */
  const head = pages.map((t, i) => t.split('\n').some(l => l.length <= 45 && /\b(amenit(y|ies)|lifestyle|facilities|club ?house|recreation)\b/i.test(l) && !/₹|membership|charges/i.test(l)) ? i : -1).filter(i => i >= 0);
  const seen = new Set(), out = [];
  const take = a => { a = a.replace(/^[\s\-–—*·•●▪■◆✓✔➢►▶>.\d)]+/, '').replace(/[\s\-–—:.,]+$/, '').trim();
    if (a.length < 3 || a.length > 40 || a.split(/\s+/).length > 6 || (a.match(/\d/g) || []).length > 3) return;
    const al = a.toLowerCase(); if (NOT_AMEN.test(a) || !AMEN.some(w => al.includes(w)) || seen.has(al)) return;
    /* "Pool" and "Swimming Pool": keep the longer one */
    const dup = out.findIndex(([x]) => x.toLowerCase().includes(al) || al.includes(x.toLowerCase()));
    if (dup >= 0) { if (al.length > out[dup][0].length) { seen.add(al); out[dup] = [a[0].toUpperCase() + a.slice(1), catOf(a, CATS, 'Community')]; } return; }
    seen.add(al); out.push([a[0].toUpperCase() + a.slice(1), catOf(a, CATS, 'Community')]); };
  for (const i of (head.length ? head : pages.map((_, i) => i))) for (const line of pages[i].split('\n')) {
    for (const cell of cells(line)) for (const part of cell.split(/\s*[•●▪■◆✓✔➢►▶|]\s*/)) {
      if (/[,;]/.test(part)) { const bits = part.split(/\s*[,;]\s*/); if (bits.some(x => /^[a-z]/.test(x))) continue; bits.forEach(take); }   /* "a, b, c" in a sentence: skip */
      else take(part);
      if (out.length >= limit) return out;
    }
  }
  return out;
}

const TIME = /^(.*?[A-Za-z].*?)\s*[:\-–—|]?\s*(\d{1,3}(?:\.\d+)?)\s*(mins?|minutes?|kms?|kilomet\w*|hrs?|hours?)\.?\s*(?:away|drive)?$/i;
function findLocations(pages, limit = 30) {
  const out = [], seen = new Set();
  for (const txt of pages) {
    let heads = [];
    for (const line of txt.split('\n')) {
      const cs = cells(line);
      /* a row of short capital headings ("METRO  MALLS") names the columns below it */
      if (cs.length && cs.every(c => /^[A-Z][A-Z &/]{2,24}$/.test(c))) { heads = cs; continue; }
      /* "Airport | 6.2 kms": a name cell followed by a time cell is one place */
      const ONLYT = /^\d{1,3}(?:\.\d+)?\s*(mins?|minutes?|kms?|km|hrs?)\.?$/i;
      const merged = []; cs.forEach(c => { const prev = merged[merged.length - 1]; if (ONLYT.test(c) && prev && !ONLYT.test(prev) && !TIME.test(prev) && /[A-Za-z]{3}/.test(prev)) merged[merged.length - 1] += ' ' + c; else merged.push(c); });
      merged.forEach((c, j) => {
        let m = c.match(TIME), name, v, u;
        if (m) { name = m[1]; v = m[2]; u = m[3]; }
        else { m = c.match(/^(\d{1,3}(?:\.\d+)?)\s*(mins?|minutes?|kms?)\s+(?:to|from|drive to|away from)?\s*([A-Z].{2,50})$/i); if (!m) return; v = m[1]; u = m[2]; name = m[3]; }
        name = name.replace(/\s+/g, ' ').replace(/^(?:and|to|from|at|drive|approx\.?|approximately)\s+/i, '').replace(/^[\s\-–—:|,.•>]+|[\s\-–—:|,.]+$/g, '');
        if (name.length < 3 || !/[A-Za-z]{3}/.test(name) || /^\d/.test(name) || /carpet|sq|floor|bhk|booking|possession|price|per month|emi/i.test(name) || seen.has(name.toLowerCase())) return;
        const t = /^min/i.test(u) ? `${num(v)} min` : /^h/i.test(u) ? `${num(v)} hr` : `${num(v)} km`;
        let cat = catOf(name, LOC_CATS, '');
        if (!cat) { const h = heads.length === merged.length ? heads[j] : heads.length === 1 ? heads[0] : ''; cat = h ? catOf(h, LOC_CATS, h[0] + h.slice(1).toLowerCase()) : 'Nearby'; }
        seen.add(name.toLowerCase()); out.push([cat, name.slice(0, 60), t]);
      });
      if (out.length >= limit) return out.slice(0, limit);
    }
  }
  return out;
}

const STATV = /^(?:₹\s?)?(?:G\s*\+\s*)?\d[\d,]*(?:\.\d+)?\s*(?:\+|%|acres?|cr|l|lakh|k|mn|million|lac)?\+?$/i;
function findHighlights(pages) {
  const out = [], add = (v, l) => { l = l.replace(/\s+/g, ' ').trim(); if (out.length < 7 && l && !out.some(x => x[1].toLowerCase() === l.toLowerCase() || x[0] === v)) out.push([v, l]); };
  /* big numbers in one row, their labels in the row(s) below: "14 | 1,500" then "acres of planned... | trees in the central..." */
  for (const txt of pages) {
    if ((txt.match(/₹/g) || []).length > 6) continue;   /* a price list, not key numbers */
    const rows = txt.split('\n').map(cells);
    rows.forEach((r, i) => {
      if (r.length < 2 || !r.every(c => STATV.test(c))) return;
      const lab = rows[i + 1]; if (!lab || lab.length !== r.length || lab.some(c => STATV.test(c))) return;
      const more = rows[i + 2] && rows[i + 2].length === r.length && rows[i + 2].every(c => /^[a-z(]/.test(c)) ? rows[i + 2] : null;
      r.forEach((v, j) => add(v.replace(/\s+/g, ''), lab[j] + (more ? ' ' + more[j] : '')));
    });
  }
  const full = pages.join('\n'), N = '(\\d[\\d,]*(?:\\.\\d+)?)';
  const pick = (re, f) => { const m = full.match(re); if (m) f(m); };
  pick(new RegExp(N + '[ \\t]*[- ]?[ \\t]*acres?\\b', 'i'), m => { if (num(m[1]) >= 1 && num(m[1]) <= 5000) add(m[1], 'acres of land'); });
  pick(new RegExp(N + '[ \\t]*(?:towers?|buildings?|wings?)\\b', 'i'), m => { if (num(m[1]) >= 1 && num(m[1]) <= 200) add(m[1], 'towers'); });
  pick(new RegExp(N + '\\+?[ \\t]*(?:apartments|residences|homes|units|flats|families)\\b', 'i'), m => { if (num(m[1]) >= 20) add(m[1], 'homes in the project'); });
  pick(/(\d{2,3})[ \t]*%[ \t]*(?:open|green|landscap)/i, m => add(m[1] + '%', 'open space'));
  pick(/(?:G[ \t]*\+[ \t]*|up to[ \t]+)(\d{1,2})[ \t]*(?:floors?|storeys?|stories|levels)?/i, m => { if (+m[1] >= 5 && +m[1] <= 90) add('G+' + m[1], 'floors'); });
  pick(/(\d{2,3})\+?[ \t]*(?:amenities|facilities|lifestyle features)\b/i, m => add(m[1] + '+', 'amenities'));
  pick(new RegExp(N + '[ \\t]*sq\\.?[ \\t]*ft\\.?[ \\t]*(?:club ?house|clubhouse)', 'i'), m => add(m[1], 'sq ft clubhouse'));
  return out;
}

const CITIES = ['Navi Mumbai', 'Mumbai', 'Thane', 'Pune', 'Bengaluru', 'Bangalore', 'Hyderabad', 'Chennai', 'Gurugram', 'Gurgaon', 'Noida', 'Greater Noida', 'Delhi', 'New Delhi', 'Kolkata', 'Ahmedabad', 'Kalyan', 'Panvel', 'Ghaziabad'];
const title = t => t.toLowerCase().replace(/\b[a-z]/g, c => c.toUpperCase());
function findFacts(pages, name) {
  const full = pages.join('\n'), f = {};
  let m = full.match(/\b(P5\d{10})\b/) || full.match(/\b(PR\/[A-Z]{2}\/[A-Z0-9\/]+|PRM\/KA\/RERA\/[0-9\/A-Z]+|[A-Z]{2,4}\/RERA\/[A-Z0-9\/-]+)\b/) || full.match(/RERA\s*(?:Reg(?:istration)?\.?\s*)?(?:No\.?|Number)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\/-]{6,})/i);
  if (m) f.rera = m[1];
  /* developer: "developed by Raymond Realty", "A project by ...", "Developer: ..." (same line only) */
  for (const re of [/(?:developed|marketed|promoted|presented) by[ \t]*:?[ \t]*([A-Z][A-Za-z&.'-]*(?:[ \t]+[A-Z&][A-Za-z&.'-]*){0,4})/, /a project (?:by|of)[ \t]*:?[ \t]*([A-Z][A-Za-z&.'-]*(?:[ \t]+[A-Z&][A-Za-z&.'-]*){0,4})/i, /developer[ \t]*:[ \t]*([A-Z][^\n\t]{2,40})/i]) {
    m = full.match(re); if (m && !/^(nobroker|resale|homes?)\b/i.test(m[1])) { f.developer = m[1].replace(/[ .;,-]+$/, '').replace(/\s+(Ltd|Limited|Pvt)\.?$/i, ' $1'); break; }
  }
  /* address: a line with a 6-digit PIN code */
  for (const line of full.split('\n')) { const c = cells(line).find(x => /\b[1-9]\d{5}\b/.test(x) && /[A-Za-z]{3}/.test(x) && x.length <= 150 && !/phone|tel|mobile|\+91/i.test(x)); if (c) { f.address = c.replace(/\s+/g, ' '); break; } }
  if (f.address) {
    const before = f.address.replace(/[-–,\s]*\b[1-9]\d{5}\b.*$/, ''), segs = before.split(',').map(x => x.trim()).filter(Boolean), last = segs[segs.length - 1] || '';
    if (last && last.length <= 30) f.locality = title(last);
    const city = CITIES.find(c => new RegExp('\\b' + c + '\\b', 'i').test(f.address)); if (city) f.city = city === 'Bangalore' ? 'Bengaluru' : city === 'Gurgaon' ? 'Gurugram' : city;
  }
  /* about: the best paragraph (after an "About / Overview / The community" heading, or naming the project) */
  const tk = tokens(name); let best = '', bestScore = 0;
  pages.slice(0, 6).forEach(pg => { let after = false; pg.split(/\n\s*\n/).forEach(para => {
    let p = para.replace(/\t/g, ' ').replace(/\s*\n\s*/g, ' ').trim();
    const isHead = /^(about|overview|the (project|community|address|township)|introducing|welcome)\b[^.]{0,40}$/i.test(p);
    if (isHead) { after = true; return; }
    const headed = after || /^(about|overview|the (project|community|address|township)|introducing|welcome)\b/i.test(p); after = false;
    p = p.replace(/^((?:[A-Z][A-Z&'-]+\s+)+)(?=[A-Z]?[a-z]|[A-Z]\s+[a-z])/, '');   /* drop an ALL-CAPS heading in front */
    p = p.replace(/^(About( the)? (Property|Project|Us)|Overview)\s*/i, '');
    if (p.length < 90 || p.length > 750 || !/\./.test(p) || /₹|disclaimer|terms|rera|[“”"]|customer|testimonial/i.test(p)) return;
    const sc = (headed ? 3 : 0) + (tk.some(t => p.toLowerCase().includes(t)) ? 2 : 0) + Math.min(p.length, 500) / 500;
    if (sc > bestScore) { bestScore = sc; best = p; }
  }); });
  if (best) {   /* a short first sentence is a tagline: "A township that breathes." */
    const first = best.match(/^([^.!?]{8,45}[.!?])\s+(.{60,})$/);
    if (first && first[1].split(/\s+/).length <= 7) { f.tagline = first[1]; best = first[2]; }
    f.about = best;
  }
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
  for (const b of Object.keys(cfg).map(Number).sort((a, c) => a - c)) { const C = cfg[b], ar = C.areas, mn = Math.round(Math.min(...ar)), mx = Math.round(Math.max(...ar));
    const rooms = C.rooms.filter((r, i, A) => A.findIndex(x => x[0] === r[0] && x[1] === r[1]) === i).slice(0, 14);
    const vastu = [C.facing ? `${C.facing} facing.` : '', rooms.length ? 'Room sizes (sq ft): ' + rooms.map(r => `${r[0]} ${r[1]}`).join(' · ') + '.' : ''].filter(Boolean).join(' ');
    data.plans.push({type: bhkLabel(b), bhk: b, carpet: ar.length ? (mn !== mx ? `${mn}-${mx}` : `${mn}`) : '', canvas: null, rooms, facing: C.facing, vastu});
    R.push([`layout ${bhkLabel(b)}`, ar.length ? `carpet ${data.plans.at(-1).carpet} sq ft` : 'no carpet area found', 'pages ' + [...C.pages].sort((a, c) => a - c).map(p => p + 1).join(', ')]);
    if (rooms.length) R.push([`rooms ${bhkLabel(b)}`, rooms.map(r => r.join(' ')).join(', '), 'room size table']);
    if (C.facing) R.push([`facing ${bhkLabel(b)}`, C.facing, 'from the text']); }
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
  for (const k of ['developer', 'address', 'locality', 'city', 'tagline', 'about', 'rera']) R.push([k, (data.facts[k] || '').slice(0, 90) || 'NOT FOUND', data.facts[k] ? 'found in the text' : 'fill in by hand']);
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
  add('society', [['key', 'value'], ['name', data.name || 'Imported society'], ['locality', f.locality || ''], ['city', f.city || ''], ['developer', f.developer || ''], ['tagline', f.tagline || ''],
    ['about_society', f.about || ''], ['address', f.address || ''], ['rera', f.rera || ''], ['floors', (data.highlights.find(h => h[1] === 'floors') || [''])[0]]]);
  add('units', [['unit_id', 'tower', 'floor', 'bhk', 'floor_plan_type', 'area_sqft', 'facing', 'parking', 'price_lac', 'status']]);
  add('floor_plans', [['floor_plan_type', 'bhk', 'carpet_sqft', 'builtup_sqft', 'vastu', 'rooms'], ...data.plans.map(p => [p.type, p.bhk, p.carpet, '', p.vastu || '', (p.rooms || []).map(r => r.join('|')).join(';')])]);
  add('amenities', [['name', 'category'], ...data.amenities]);
  add('location', [['category', 'name', 'time'], ...data.location]);
  add('highlights', [['value', 'label'], ...data.highlights]);
  add('nearby', [['name', 'locality', 'from_2bhk_lac', 'from_3bhk_lac', 'show_bhk']]);
  add('images', [['slot', 'what to put', 'page', 'link_or_file'], ...Object.entries(links).map(([s, l]) => [s, '', '', l])]);
  add('import_report', [['field', 'value', 'where / status'], ...data.report]);
  return wb;
}

/* a quick look at a PDF: first pages as small pictures, page count, how much of the building name it mentions */
async function glance(bytes, name, n = 4, width = 170) {
  const doc = await Doc.open(bytes), thumbs = [];
  for (let i = 0; i < Math.min(n, doc.n); i++) {
    const p = await doc.page(i), v1 = p.getViewport({scale: 1}), vp = p.getViewport({scale: width * 2 / v1.width}), c = document.createElement('canvas');
    c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height); const ctx = c.getContext('2d'); ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
    await p.render({canvasContext: ctx, viewport: vp}).promise; thumbs.push(c.toDataURL('image/jpeg', 0.8));
  }
  let txt = ''; for (let i = 1; i <= Math.min(doc.n, 6); i++) { const tc = await (await doc.pdf.getPage(i)).getTextContent(); txt += ' ' + tc.items.map(t => t.str).join(' '); }
  const tk = tokens(name || ''), low = txt.toLowerCase(), match = tk.length ? tk.filter(k => low.includes(k)).length / tk.length : null;
  const plans = /floor\s*plan|unit\s*plan|carpet\s*area|\bbhk\b/i.test(txt), scanned = txt.replace(/\s/g, '').length < 40 * Math.min(doc.n, 6);
  return {pages: doc.n, size: bytes.length, thumbs, match, plans, scanned};
}

root.NBImport = {glance, canSearch, findCandidates, download, extract, images, workbook, tokens, slug};
})(window);
