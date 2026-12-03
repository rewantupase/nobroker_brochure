/* NoBroker builder-brochure importer for the browser and the Android app.
   Same rules as brochure/import_builder.py (the Windows app), rewritten for PDF.js:
   find a brochure PDF on the web (Android app only: browsers block other sites), download it, check it is the right
   building, then read floor-plan types + carpet areas, floor-plan drawings, masterplan, amenities, connectivity,
   key numbers, developer/address/RERA/about text and photos. The result is a brochure Excel (SheetJS) + images.
   Builder brochures are the builder's copyrighted material: use them with permission. */
(function (root) {
'use strict';
const PDFJS = new URL('vendor/', document.baseURI).href;   /* pdf.js 3.11.174, bundled with the studio */
const STOP = new Set(['the', 'of', 'by', 'and', 'at', 'in', 'a', 'an']);
const tokens = n => (String(n).toLowerCase().match(/[a-z0-9]+/g) || []).filter(t => t.length > 1 && !STOP.has(t));
/* how much of the building name a text mentions (0..1): whole words only ("ten" does not match "content"),
   and joined spellings count ("Raymond TenX" covers "Raymond Ten X"); one-letter words only count when joined */
function nameMatch(text, name) {
  const words = (String(name).toLowerCase().match(/[a-z0-9]+/g) || []).filter(w => !STOP.has(w));
  const need = words.map((w, i) => i).filter(i => words[i].length > 1); if (!need.length) return 1;
  const tw = new Set(String(text).toLowerCase().match(/[a-z0-9]+/g) || []), hit = new Set();
  words.forEach((w, i) => { if (w.length > 1 && tw.has(w)) hit.add(i);
    for (let j = i + 1; j < Math.min(words.length, i + 3); j++) if (tw.has(words.slice(i, j + 1).join(''))) for (let k = i; k <= j; k++) hit.add(k); });
  return need.filter(i => hit.has(i)).length / need.length;
}
/* a result is about the building: every word of a short name (1-2 words), 60% of a longer one */
const aboutName = (text, name) => { const n = (String(name).toLowerCase().match(/[a-z0-9]+/g) || []).filter(w => !STOP.has(w) && w.length > 1).length;
  return nameMatch(text, name) >= (n <= 2 ? 1 : 0.6); };
const slug = t => String(t).toLowerCase().replace(/[^a-z0-9]+/g, '') || 'type';
const sleep = ms => new Promise(r => setTimeout(r, ms));

/* ------------------------------------------------------------------ web access */
const canSearch = () => !!((root.NBAndroid && root.NBAndroid.http) || root.NBDesktop);   /* Android app, or the Windows app's local server */
const waiting = {};
root.__nbHttpDone = (id, status, type, size, url) => { const w = waiting[id]; if (w) { delete waiting[id]; w({status, type, size, url}); } };
root.__nbRenderDone = (id, ok, url, size) => { const w = waiting[id]; if (w) { delete waiting[id]; w({ok, url, size}); } };
function readStored(id, size) {   /* bytes the Android app keeps for us, read in base64 pieces */
  const bytes = new Uint8Array(size), STEP = 3 * 1024 * 1024;
  for (let o = 0; o < size; o += STEP) { const b = atob(root.NBAndroid.chunk(id, o, Math.min(STEP, size - o))); for (let i = 0; i < b.length; i++) bytes[o + i] = b.charCodeAt(i); }
  root.NBAndroid.drop(id); return bytes;
}
/* background browser: opens a page invisibly so its scripts run, then returns the finished HTML (null when not available) */
const canRender = () => !!((root.NBAndroid && root.NBAndroid.render) || root.NBDesktop);
async function renderPage(url) {
  if (root.NBAndroid && root.NBAndroid.render) {
    const id = 'r' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6), done = new Promise(r => { waiting[id] = r; });
    root.NBAndroid.render(id, url); const r = await done;
    return r.ok ? {html: new TextDecoder('utf-8').decode(readStored(id, r.size)), url: r.url || url} : null;
  }
  if (root.NBDesktop) {
    const res = await fetch('/api/render', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({url})});
    return res.ok ? {html: await res.text(), url: res.headers.get('X-Url') || url} : null;
  }
  return null;
}
/* the built-in browser, used by the person (search Google, open any site, fill a builder's form) */
const canBrowse = () => !!((root.NBAndroid && root.NBAndroid.browse) || root.NBDesktop);
async function browse(url) {
  if (root.NBAndroid && root.NBAndroid.browse) { root.NBAndroid.browse(url || ''); return 'app'; }
  if (root.NBDesktop) { const r = await fetch('/api/browse', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({url})}); if (!r.ok) throw new Error(await r.text()); return 'window'; }
  throw new Error('The built-in browser is in the Android and Windows apps.');
}


/* GET/POST any address. In the Android app this goes through the app (no browser limits); elsewhere plain fetch. */
async function http(url, {method = 'GET', body = '', type = '', timeout = 0} = {}) {
  if (root.NBDesktop) {   /* Windows app: its local server fetches the address */
    const res = await fetch('/api/http', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({method, url, body, type, timeout})});
    if (res.status !== 200) throw new Error((await res.text()) || 'no connection');
    return {status: +res.headers.get('X-Status') || 200, type: res.headers.get('X-Type') || '', url: res.headers.get('X-Url') || url, bytes: new Uint8Array(await res.arrayBuffer())};
  }
  if (canSearch()) {
    const id = 'h' + Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
    const done = new Promise(r => { waiting[id] = r; });
    root.NBAndroid.http(id, method, url, body, type);
    const r = await done;
    if (r.status < 0) throw new Error(r.type || 'no connection');
    return {status: r.status, type: r.type || '', url: r.url || url, bytes: readStored(id, r.size)};
  }
  const res = await fetch(url, {method, body: method === 'POST' ? body : undefined, headers: type ? {'Content-Type': type} : undefined});
  return {status: res.status, type: res.headers.get('content-type') || '', url: res.url || url, bytes: new Uint8Array(await res.arrayBuffer())};
}
const text = r => new TextDecoder('utf-8').decode(r.bytes);
const visibleText = html => { const d = new DOMParser().parseFromString(html, 'text/html'); d.querySelectorAll('script,style,noscript,template').forEach(x => x.remove()); return (d.body ? d.body.textContent : '').replace(/\s+/g, ' ').trim(); };

/* free search: DuckDuckGo (html, then lite). Google's result page is not scraped (it answers with a CAPTCHA). */
/* skip: engines already tried for this search (their results were not about the building) */
async function searchWeb(query, skip = new Set()) {
  if (root.NBDesktop) {   /* the Windows / Mac app can use the search API keys from its Settings, then the free engines */
    const r = await fetch('/api/search?q=' + encodeURIComponent(query) + '&skip=' + encodeURIComponent([...skip].join(','))); const j = await r.json();
    if (!r.ok) throw new Error(j.error || 'Web search did not work.'); return j;
  }
  /* free engines, no key: each is tried in turn; a busy or blocked engine is skipped */
  const errs = [], q = encodeURIComponent(query);
  const cleanUrl = u => {   /* the engines' own redirect links -> the real address */
    let m = u.match(/[?&]uddg=([^&]+)/); if (m) u = decodeURIComponent(m[1]);
    m = u.match(/^https?:\/\/(?:www\.)?bing\.com\/ck\/a\?.*[?&]u=a1([^&]+)/); if (m) { try { u = atob(decodeURIComponent(m[1]).replace(/-/g, '+').replace(/_/g, '/')); } catch { /* keep */ } }
    m = u.match(/\/RU=([^/]+)\/R[KS]=/); if (m) u = decodeURIComponent(m[1]);   /* Yahoo */
    if (u.startsWith('//')) u = 'https:' + u; return u; };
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
    ['Yahoo', () => http('https://search.yahoo.com/search?p=' + q + '&n=20'), r => html(r, 'div.algo h3 a, h3.title a, .compTitle a', /yahoo\.com|bing\.com/)],
  ];
  for (let round = 0; round < 2; round++) {
    for (const [name, get, parse] of ENGINES) {
      if (skip.has(name) || (round && errs.some(e => e.startsWith(name + ': no connection')))) continue;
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
  if (skip.size && !errs.length) throw new Error('No more search engines to try.');
  throw new Error((busy ? 'The search engines are busy right now (they limit searches from one phone or network). ' : 'Web search found nothing. ')
    + 'Try again in a minute, or paste the brochure link under Link. Details: ' + [...new Set(errs)].join('; '));
}
const score = (r, name) => { const u = r.url.toLowerCase(), t = (r.title || '').toLowerCase(); let s = 0;
  if (u.split('?')[0].endsWith('.pdf')) s += 6; if (u.includes('brochure') || t.includes('brochure')) s += 3;
  s += Math.round(nameMatch(u.replace(/[-_/.]+/g, ' ') + ' ' + t, name) * tokens(name).length);
  if (/complian|form[-_ ]?v|\bec[-_]|report|approval|noc\b|certificate|disclos|format|annexure|agreement|sanction|environment|quarterly|financial|audit/i.test(u + ' ' + t)) s -= 8;   /* paperwork, not brochures */
  return s; };

/* PDF links on a builder's project page */
function pdfLinks(html, base, name, max = 6) {
  const doc = new DOMParser().parseFromString(html, 'text/html'), found = [];
  doc.querySelectorAll('a[href]').forEach(a => {
    let href; try { href = new URL(a.getAttribute('href'), base).href; } catch { return; }
    if (!href.toLowerCase().split('?')[0].includes('.pdf')) return;
    const txt = (a.textContent + ' ' + href).toLowerCase();
    found.push([(txt.includes('brochure') ? 3 : 0) + Math.round(nameMatch(txt.replace(/[-_/.]+/g, ' '), name) * 3), href]);
  });
  return [...new Set(found.sort((a, b) => b[0] - a[0]).map(x => x[1]))].slice(0, max);
}

/* search -> candidate PDF links (direct PDFs, or PDFs linked from result pages) */
/* brochure PDFs first, then web pages about the building (read when there is no PDF).
   opts.exclude: hosts already read (for "Read another website"); opts.web: look for web pages only */
/* Windows / Mac app: hybrid ranking (BM25 + fuzzy name + sentence embeddings, desktop/semantic.py) instead of exact word matching */
async function rankDesktop(name, city, results, web) {
  if (!root.NBDesktop || !results.length) return null;
  try {
    const r = await fetch('/api/rank', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name, city, mode: web ? 'web' : 'pdf', results: results.map(x => ({url: x.url, title: x.title || '', snippet: x.snippet || ''}))})});
    if (!r.ok) return null; const j = await r.json(); return j.ranked ? j : null;
  } catch { return null; }
}
async function findCandidates(name, city, log, opts = {}) {
  const skipHosts = new Set(opts.exclude || []), tried = new Set(), pool = new Map();
  const queries = opts.web ? [`${name} ${city}`.trim(), `${name} ${city} amenities floor plan`.trim()] : [`${name} ${city} brochure pdf`.trim(), `${name} ${city} floor plan brochure filetype:pdf`.trim()];
  const about = r => aboutName(decodeURIComponent(r.url).replace(/[-_/.+=%]+/g, ' ') + ' ' + (r.title || ''), name);
  const SOCIAL = /\b(youtube|youtu\.be|facebook|instagram|twitter|x\.com|linkedin|pinterest|wikipedia|quora|reddit|whatsapp|telegram|google|bing|yahoo|duckduckgo|amazon|flipkart)\.|:\d{2,5}\//i;
  const isPdf = u => /\.pdf(\?|$)/i.test(u);
  let lastErr = null, lastRk = null;
  /* one engine at a time; the results of every engine tried are pooled and ranked together */
  for (let attempt = 0; attempt < 5; attempt++) {
    const seen = new Map(); let provider = '';
    try {
      for (const q of queries) {
        const r = await searchWeb(q, tried); provider = r.provider;
        r.results.forEach(x => { let h = ''; try { h = new URL(x.url).host; } catch { return; } if (!skipHosts.has(h) && !seen.has(x.url) && !SOCIAL.test(x.url)) seen.set(x.url, x); });
        if ([...seen.values()].filter(x => about(x) && (opts.web || isPdf(x.url))).length >= (opts.web ? 6 : 3)) break;   /* enough: skip the second search */
      }
    } catch (e) { lastErr = e; break; }
    tried.add(provider);
    seen.forEach((x, u) => { if (!pool.has(u)) pool.set(u, x); });
    const rk = await rankDesktop(name, city, [...pool.values()], opts.web); if (rk) lastRk = rk;
    const info = rk ? new Map(rk.ranked.map((x, i) => [x.url, {...x, i}])) : null;
    const isAbout = r => info ? !!(info.get(r.url) || {}).about : about(r);
    const all = [...(rk ? pool : seen).values()], relevant = all.filter(r => isAbout(r) || (!rk && isPdf(r.url)));
    log(`Search (${provider}): ${seen.size} results${rk ? ', ' + pool.size + ' ranked' + (rk.semantic ? ' (keyword + fuzzy + meaning)' : ' (keyword + fuzzy)') : ''}, ${relevant.length} about ${name}`);
    const ranked = relevant.sort((a, b) => info ? info.get(a.url).i - info.get(b.url).i : score(b, name) - score(a, name)), cands = [], pages = [];
    for (const r of ranked.slice(0, 10)) {
      if (isPdf(r.url.toLowerCase().split('?')[0] + '')) { if (!opts.web) cands.push({url: r.url, title: r.title}); continue; }
      if (SOCIAL.test(r.url)) continue;
      if (isAbout(r)) pages.push({url: r.url, title: r.title, web: true});
      if (!opts.web && cands.length < 8) {
        try { const p = await http(r.url); if (/html/i.test(p.type)) pdfLinks(text(p), p.url, name, 3).forEach(u => cands.push({url: u, title: r.title})); } catch { /* skip */ }
      }
      if (cands.length >= 8) break;
    }
    const uniq = new Map(); cands.forEach(c => { if (!uniq.has(c.url)) uniq.set(c.url, c); });
    const pdfs = [...uniq.values()].sort((a, b) => score(b, name) - score(a, name)).slice(0, 8);
    const out = [...pdfs, ...pages.filter(p => !uniq.has(p.url)).slice(0, opts.web ? 8 : 4)];
    if (out.length) return out;
    log(`${provider} had nothing sure about ${name}: asking another search engine…`);
  }
  /* nothing was sure: show the closest few instead of an empty list (marked "Closest match") */
  if (lastRk) { const maybe = lastRk.ranked.filter(x => x.maybe || x.about).slice(0, 4).map(x => ({url: x.url, title: x.title, web: !isPdf(x.url), maybe: true}));
    if (maybe.length) { log('Not sure about any result: showing the closest matches.'); return maybe; } }
  if (lastErr && !/No more search engines/.test(lastErr.message)) throw lastErr;
  return [];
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
/* bundled copy first (works offline and behind firewalls), then two public CDNs */
const PDFJS_SRC = [PDFJS, 'https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/', 'https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/'];
const PDFJS_FILE = (base, f) => base + f;
function addScript(src) {
  return new Promise((ok, bad) => { const s = document.createElement('script'); s.src = src; s.onload = ok;
    s.onerror = () => { s.remove(); bad(new Error('load ' + src)); }; (document.head || document.documentElement).appendChild(s); });
}
function loadPdfJs() {
  if (root.pdfjsLib && root.pdfjsLib.GlobalWorkerOptions.workerSrc) return Promise.resolve(root.pdfjsLib);
  if (!pdfjsReady) pdfjsReady = (async () => {
    let base = null;
    for (const b of PDFJS_SRC) { try { if (!root.pdfjsLib) await addScript(PDFJS_FILE(b, 'pdf.min.js')); if (root.pdfjsLib) { base = b; break; } } catch {} }
    if (!root.pdfjsLib) { pdfjsReady = null; throw new Error('Could not load the PDF reader (the bundled copy and the internet copies both failed). Reload the page and try again.'); }
    const G = root.pdfjsLib.GlobalWorkerOptions;
    for (const b of [base, ...PDFJS_SRC.filter(x => x !== base)]) {   /* the worker must come from this page's origin: load it as a blob */
      try { const r = await fetch(PDFJS_FILE(b, 'pdf.worker.min.js')); if (!r.ok) continue; const w = await r.text(); if (w.length < 100000) continue;
        G.workerSrc = URL.createObjectURL(new Blob([w], {type: 'text/javascript'})); break; } catch {}
    }
    if (!G.workerSrc) G.workerSrc = PDFJS_FILE(base, 'pdf.worker.min.js');   /* PDF.js then runs it in the page itself if it must */
    return root.pdfjsLib;
  })();
  return pdfjsReady;
}

class Doc {
  /* pages rendered by the desktop app (PyMuPDF) when the built-in PDF reader cannot start */
  static server(native) { const d = new Doc(); d.pdf = null; d.n = native.pages || (native.text || []).length; d.text = []; d.renders = {}; d.key = native.key; d.native = native; return d; }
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
    if (!this.pdf) {
      if (!this.renders[i]) this.renders[i] = (async () => { const b = await (await fetch(`/api/pdf/page/${this.key}/${i + 1}.png?dpi=${Math.round(72 * scale)}`)).blob(), bmp = await createImageBitmap(b);
        const c = document.createElement('canvas'); c.width = bmp.width; c.height = bmp.height; c.getContext('2d').drawImage(bmp, 0, 0); return {canvas: c, vp: null}; })();
      return this.renders[i];
    }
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
  /* Windows / Mac app: the original embedded images from the pdf_extractor pipeline (PyMuPDF), with their place on the page */
  async nativePictures(i) {
    const list = (this.native.images || []).flatMap(im => im.pages.filter(pl => pl.page === i + 1 && pl.share).map(pl => ({im, share: pl.share})));
    const out = [];
    for (const {im, share} of list) {
      if (share < 0.03) continue;
      try {
        if (!this.nativeCache) this.nativeCache = {};
        if (!this.nativeCache[im.file]) this.nativeCache[im.file] = (async () => { const b = await (await fetch(im.url)).blob(), bmp = await createImageBitmap(b);
          const k = Math.min(1, 2600 / Math.max(bmp.width, bmp.height)), c = document.createElement('canvas'); c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
          c.getContext('2d').drawImage(bmp, 0, 0, c.width, c.height); return c; })();
        out.push({share, canvas: await this.nativeCache[im.file], native: true});
      } catch { /* that one picture could not be loaded */ }
    }
    return out.sort((a, b) => b.share - a.share);
  }
  async pictures(i) {
    if (this.native && this.native.images && this.native.images.length) { const n = await this.nativePictures(i); if (n.length) return n; }
    if (!this.pdf) return [];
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
function looksLikePlan(c) {   /* drawings (floor plans, maps, site plans) vs photos, including bright white interiors */
  const k = Math.min(1, 160 / Math.max(c.width, c.height)), w = Math.max(3, Math.round(c.width * k)), h = Math.max(3, Math.round(c.height * k));
  const o = document.createElement('canvas'); o.width = w; o.height = h; const x = o.getContext('2d'); x.drawImage(c, 0, 0, w, h);
  const d = x.getImageData(0, 0, w, h).data, n = w * h, g = new Float32Array(n);
  let sat = 0, white = 0, pure = 0;
  for (let i = 0, j = 0; i < d.length; i += 4, j++) { const r = d[i], gg = d[i + 1], b = d[i + 2], mx = Math.max(r, gg, b), mn = Math.min(r, gg, b), s = mx ? (mx - mn) / mx : 0;
    sat += s; if (mx > 215 && s * 255 < 40) white++; if (mn >= 248) pure++; g[j] = 0.299 * r + 0.587 * gg + 0.114 * b; }
  if (!(sat / n < 0.22 && white / n > 0.40)) return false;
  if (pure / n >= 0.25) return true;            /* a drawing on a clean white sheet */
  let strong = 0, soft = 0;                     /* edges: drawings are sharp lines, photos soft gradients */
  for (let yy = 1; yy < h - 1; yy++) for (let xx = 1; xx < w - 1; xx++) { const j = yy * w + xx;
    const e = Math.abs(8 * g[j] - g[j - 1] - g[j + 1] - g[j - w] - g[j + w] - g[j - w - 1] - g[j - w + 1] - g[j + w - 1] - g[j + w + 1]);
    if (e > 60) strong++; else if (e > 8) soft++; }
  return strong >= 1.6 * soft;
}
/* share of a crop that is plain white (a picture mostly covered by white shapes, or empty margins) */
function blankShare(c) { const d = small(c, 100); let w = 0; const n = d.length / 4;
  for (let i = 0; i < d.length; i += 4) { const mx = Math.max(d[i], d[i + 1], d[i + 2]), mn = Math.min(d[i], d[i + 1], d[i + 2]); if (mx > 232 && mx - mn < 14) w++; } return w / n; }
/* a usable picture: not a thin strip or panel, not mostly blank, not the whole page background */
/* share of an 8x8 grid that is completely empty: a picture mostly covered by white shapes has big empty blocks,
   a drawing has lines spread over the sheet */
function emptyCells(c) { const d = small(c, 96), w = Math.round(c.width * Math.min(1, 96 / Math.max(c.width, c.height))) || 1, h = d.length / 4 / w;
  const cw = w / 8, ch = h / 8, full = Array(64).fill(true);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) { const i = (y * w + x) * 4, mx = Math.max(d[i], d[i + 1], d[i + 2]);
    if (mx < 232 || mx - Math.min(d[i], d[i + 1], d[i + 2]) > 14) full[Math.min(7, Math.floor(y / ch)) * 8 + Math.min(7, Math.floor(x / cw))] = false; }
  return full.filter(Boolean).length / 64; }
const goodPic = p => { const r = p.canvas.width / p.canvas.height; if (!(r > 0.38 && r < 2.9)) return false;
  const drawing = looksLikePlan(p.canvas) && emptyCells(p.canvas) < 0.45;   /* a plan may fill the whole page */
  if (p.share >= 0.93 && !drawing) return false;
  return drawing || blankShare(p.canvas) < 0.62; };
/* a cover may fill the whole page (full-bleed photo); it must still not be a strip or mostly blank */
const coverPic = p => { const r = p.canvas.width / p.canvas.height; return r > 0.38 && r < 2.9 && blankShare(p.canvas) < 0.62; };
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
    /* an area written just BEFORE its BHK label ("500–1,050 sq ft · Floors 3–41" then "2 BHK") belongs to that label,
       unless it sits right after the previous label ("1 BHK 408 sq ft · 2 BHK 515 sq ft") */
    const AREA_AT = /\d[\d,.]*\s*(?:(?:[-–—]|to)\s*\d[\d,.]*\s*)?(?:sq\.?\s*(?:ft|feet|mt|m)\b|sft\b|sqft\b|square\s*feet)/i;
    const before = ms.map((m, k) => { const prevEnd = k ? ms[k - 1].index + ms[k - 1][0].length : 0, lo = Math.max(prevEnd, m.index - 70);
      const seg = flat.slice(lo, m.index), at = seg.search(AREA_AT);
      return at >= 0 && (k === 0 || lo + at - prevEnd > 12) ? {from: lo + at, areas: areasIn(seg.slice(at))} : null; });
    ms.forEach((m, k) => {
      const b = parseFloat(m[1]); all.add(b); const c = ensure(b); c.pages.add(pi); c.mentions++;
      if (before[k]) before[k].areas.forEach(v => c.areas.push(v));
      /* the area that belongs to this BHK: right after it, before the next BHK mention (or the next one's own area) */
      let stop = k + 1 < ms.length ? ms[k + 1].index : flat.length; if (before[k + 1]) stop = Math.min(stop, before[k + 1].from);
      const ctx = flat.slice(m.index + m[0].length, Math.min(stop, m.index + 200));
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
/* the masterplan has many names in builder brochures */
const MASTER_RE = /master\s*-?\s*plan|site\s*plan|layout\s*plan|project\s*layout|development\s*plan|township\s*plan|site\s*layout|master\s*layout|concept\s*plan|project\s*plan/i;
function planPages(pages) {
  const out = [];
  pages.forEach((txt, i) => { const flat = txt.replace(/\n/g, ' ');
    if (!/floor\s*plans?|unit\s*plans?|typical\s*plans?|apartment\s*plans?|flat\s*plans?|unit\s*layouts?|carpet\s*area/i.test(flat)) return;
    const b = [...new Set([...flat.matchAll(/(?<![\d.])(\d(?:\.\d)?)\s*(?:-|\s)?\s*(?:BHK|BR\b)/gi)].map(m => parseFloat(m[1])).filter(v => v >= 1 && v <= 6))].sort();
    if (b.length) out.push([i, b]);
    else if (/typical\s*floor\s*plan|floor\s*plan/i.test(flat) && !MASTER_RE.test(flat)) out.push([i, []]); });   /* a tower plan with no BHK count: given to a layout that still has no picture */
  return out;
}
/* the plan on a plan page: a line drawing if there is one, else the main picture (3D plans and aerial layouts are colourful),
   else the page itself without its header and footer bands */
async function pickPlan(doc, i) {
  const pics = (await doc.pictures(i)).filter(goodPic);
  const line = pics.find(p => p.share >= 0.08 && looksLikePlan(p.canvas)); if (line) return [line.canvas, `page ${i + 1}, drawing`];
  const big = pics.filter(p => p.share >= 0.12).sort((a, b) => b.share - a.share);
  if (big.length) return [big[0].canvas, `page ${i + 1}, main picture`];
  const {canvas} = await doc.render(i), cut = Math.round(canvas.height * 0.07);
  return [trim(crop(canvas, 0, cut, canvas.width, canvas.height - 2 * cut)), `page ${i + 1}, whole page`];
}

/* ------------------------------------------------------------------ extract */
async function extract(bytes, name, only, log) {
  const R = []; let native = null, doc = null;
  if (root.NBDesktop) {   /* the desktop app reads the PDF with PyMuPDF: page text, original pictures, tables */
    try {
      log('Reading the PDF with PyMuPDF (text, original pictures, tables)…');
      const r = await fetch('/api/pdf/analyze', {method: 'POST', body: bytes}); if (!r.ok) throw new Error(await r.text());
      native = await r.json();
      R.push(['pdf analysis', `${(native.images || []).length} original pictures, ${(native.tables || []).length} tables`, 'PyMuPDF + tables (desktop app)']);
      if ((native.ocr_pages || []).length) R.push(['text in pictures (OCR)', `read on page${native.ocr_pages.length > 1 ? 's' : ''} ${native.ocr_pages.join(', ')}`, 'offline OCR model']);
      else if (native.ocr === false && native.ocr_error) log('OCR is not available: ' + native.ocr_error);
    } catch (e) { log('PyMuPDF reading not available (' + e.message + '): using the built-in reader'); }
  }
  log('Opening the PDF…');
  try { doc = await Doc.open(bytes); }
  catch (e) { if (!native || !native.key) throw e; log('Using PyMuPDF for the pages too (' + e.message + ')'); doc = Doc.server(native); }
  doc.native = native;
  const mu = native && native.text ? native.text.join('').replace(/\s+/g, '').length : 0;
  if (mu > 150 && !root.NB_TEXT_PDFJS) { doc.text = native.text.slice(0, doc.n); while (doc.text.length < doc.n) doc.text.push('');
    R.push(['text', `${mu} characters on ${doc.n} pages`, 'PyMuPDF']); }
  else if (doc.pdf) { await doc.readText((i, n) => { if (i === 1 || i === n || i % 5 === 0) log(`Reading text: page ${i} of ${doc.n}`); });
    if (native) R.push(['text', 'PyMuPDF found little text', 'read with the built-in reader']); }
  if (native) for (const t of native.tables || []) {   /* tables the text does not already hold */
    const rows = t.data.map(row => row.filter(Boolean).join('\t')).filter(Boolean), pg = doc.text[t.page - 1];
    if (pg !== undefined && rows.length && !rows.slice(0, 2).every(rw => pg.includes(rw))) doc.text[t.page - 1] += '\n' + rows.join('\n') + '\n';
  }
  if (!doc.text.join('').trim()) R.push(['text', 'no selectable text (scanned pages?)', 'CHECK: fill the details by hand']);
  /* optional: an AI model reads the whole brochure (text + page pictures) and says what is where (Settings > AI key) */
  let ai = null;
  if (root.NBDesktop && native && native.key) {
    try {
      const st = await (await fetch('/api/ai/status')).json();
      if (st.configured) {
        log(`The AI model (${st.provider}) is reading the brochure…`);
        const r = await fetch('/api/ai/extract', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({key: native.key, name})});
        const j = await r.json(); if (!r.ok) throw new Error(j.error || 'AI reading failed');
        ai = j; R.push(['AI reading', `${ai.plans.length} home types, ${ai.amenities.length} amenities, ${ai.connectivity.length} places`, ai.model + (ai.notes ? ' · ' + ai.notes : '')]);
      }
    } catch (e) { log('AI reading skipped: ' + e.message); R.push(['AI reading', 'not used', e.message]); }
  }
  const pages = doc.text;
  if (name) { const rel = nameMatch(pages.slice(0, 8).join(' '), name);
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
  /* the AI's home types: fill or add, and remember which page it says holds the drawing */
  const roomsAI = ap => (ap.rooms || []).filter(r => r.sqft).map(r => [r.name, String(Math.round(r.sqft))]);
  const vastuAI = (facing, notes, rooms) => [facing ? `${facing} facing.` : '', notes || '', rooms.length ? 'Room sizes (sq ft): ' + rooms.map(r => r.join(' ')).join(' · ') + '.' : ''].filter(Boolean).join(' ');
  if (ai) for (const ap of ai.plans) {
    const carpet = ap.carpet_min ? (ap.carpet_max && ap.carpet_max !== ap.carpet_min ? `${Math.round(ap.carpet_min)}-${Math.round(ap.carpet_max)}` : `${Math.round(ap.carpet_min)}`) : '';
    const rooms = roomsAI(ap); let pl = data.plans.find(x => x.bhk === ap.bhk);
    if (!pl) { pl = {type: bhkLabel(ap.bhk), bhk: ap.bhk, carpet: '', canvas: null, rooms: [], facing: '', vastu: ''}; data.plans.push(pl); }
    if (carpet) pl.carpet = carpet;
    if (rooms.length) pl.rooms = rooms;
    if (ap.facing) pl.facing = ap.facing;
    if (ap.facing || ap.vastu || rooms.length) pl.vastu = vastuAI(pl.facing, ap.vastu, pl.rooms || []);
    if (ap.page) pl.aiPage = ap.page;
    R.push([`layout ${pl.type} (AI)`, `${carpet ? 'carpet ' + carpet + ' sq ft' : 'no carpet area'}${rooms.length ? ', ' + rooms.length + ' rooms' : ''}${ap.facing ? ', ' + ap.facing + ' facing' : ''}`, ap.page ? `plan on page ${ap.page}` : 'no plan page given']);
  }
  data.plans.sort((a, b) => a.bhk - b.bhk);
  log('Looking for floor plans…');
  const done = new Set(), planIdx = new Set();   /* pages that show plans: their pictures are never photos */
  const PP = planPages(pages); PP.forEach(([i]) => planIdx.add(i));
  if (ai) for (const p of data.plans) if (p.aiPage && !p.canvas) {
    try { const [c, where] = await pickPlan(doc, p.aiPage - 1); used.push(ahash(c)); p.canvas = c; planIdx.add(p.aiPage - 1); done.add(p.aiPage - 1);
      R.push([`floor plan ${p.type}`, `${c.width}×${c.height}`, where + ' (page chosen by the AI)']); } catch { /* the rules try */ }
  }
  for (const [i, bhks] of PP) {
    if (done.has(i)) continue;
    const types = bhks.length ? data.plans.filter(p => bhks.includes(p.bhk) && !p.canvas) : data.plans.filter(p => !p.canvas).slice(0, 1);   /* no BHK on the page: the first layout without a picture */
    if (!types.length && bhks.length && !data.plans.some(p => p.bhk === bhks[0])) { data.plans.push({type: bhkLabel(bhks[0]), bhk: bhks[0], carpet: '', canvas: null}); types.push(data.plans.at(-1)); }
    if (!types.length) continue;
    const [c, where] = await pickPlan(doc, i); used.push(ahash(c));
    for (const p of (bhks.length === 1 || !bhks.length ? types.slice(0, 1) : types)) { p.canvas = c; R.push([`floor plan ${p.type}`, `${c.width}×${c.height}`, bhks.length ? where : where + ', typical floor plan (whole tower)']); }
    done.add(i);
  }
  /* 3D / colour plans on a page without the words "floor plan": the page shows a compass (N, S, E, W), an entrance mark or
     "... facing home", or sits next to a room-size table: its main picture is the plan */
  if (data.plans.some(p => !p.canvas)) {
    const roomTable = t => (t.match(/(?:bed|kitchen|living|bath|toilet|dining|balcony|passage)[^\n\t]*\t\s*\d{2,4}(?:\.\d+)?\s*$/gim) || []).length >= 3;
    const cues = t => { const L = t.split('\n').map(x => x.trim());
      const compass = new Set(L.flatMap(x => x.split('\t')).filter(x => /^[NSEW]$/.test(x))).size >= 3;
      return compass || (/\bentrance\b/i.test(t) && /facing/i.test(t)) || /facing\s+(?:home|apartment|flat|unit)/i.test(t); };
    for (let i = 1; i < doc.n && data.plans.some(p => !p.canvas); i++) {
      if (done.has(i)) continue;
      const near = roomTable(pages[i]) || roomTable(pages[i - 1] || '') || roomTable(pages[i + 1] || '');
      if (!cues(pages[i]) && !(near && !pages[i].replace(/\s+/g, '').length)) continue;
      const asp = p => p.canvas.width / p.canvas.height;   /* a 3D plan on a white sheet is mostly white: only the shape is checked here */
      const pic = (await doc.pictures(i)).filter(p => p.share >= 0.2 && p.share < 0.93 && asp(p) > 0.38 && asp(p) < 2.9 && !used.some(u => same(u, ahash(p.canvas)))).sort((a, b) => b.share - a.share)[0];
      if (!pic) continue;
      const m = pages[i].replace(/\n/g, ' ').match(/(?<![\d.])(\d(?:\.\d)?)\s*-?\s*BHK/i);
      const p = (m && data.plans.find(x => x.bhk === parseFloat(m[1]) && !x.canvas)) || data.plans.find(x => !x.canvas);
      p.canvas = pic.canvas; used.push(ahash(pic.canvas)); planIdx.add(i); done.add(i);
      R.push([`floor plan ${p.type}`, `${pic.canvas.width}×${pic.canvas.height}`, `page ${i + 1}, plan page (compass / entrance / room table)`]);
    }
  }
  /* a plan drawing on a page that never says "floor plan": give it to a layout still without a picture */
  if (data.plans.some(p => !p.canvas)) {
    const mpPage = pages.findIndex(t => MASTER_RE.test(t) && !/floor\s*plans?/i.test(t));
    for (let i = 1; i < doc.n && data.plans.some(p => !p.canvas); i++) {
      if (done.has(i) || i === mpPage) continue;
      const pic = (await doc.pictures(i)).find(p => p.share >= 0.08 && goodPic(p) && looksLikePlan(p.canvas) && !used.some(u => same(u, ahash(p.canvas))));
      if (!pic) continue;
      const flat = pages[i].replace(/\n/g, ' '), m = flat.match(/(?<![\d.])(\d(?:\.\d)?)\s*-?\s*BHK/i);
      const p = (m && data.plans.find(x => x.bhk === parseFloat(m[1]) && !x.canvas)) || data.plans.find(x => !x.canvas);
      p.canvas = pic.canvas; used.push(ahash(pic.canvas)); planIdx.add(i); done.add(i);
      R.push([`floor plan ${p.type}`, `${pic.canvas.width}×${pic.canvas.height}`, `page ${i + 1}, drawing`]);
    }
  }
  if (ai && ai.pages.typical_floor_plan && data.plans.some(p => !p.canvas) && !done.has(ai.pages.typical_floor_plan - 1)) {
    try { const i = ai.pages.typical_floor_plan - 1, [c, where] = await pickPlan(doc, i), p = data.plans.find(x => !x.canvas); p.canvas = c; planIdx.add(i); done.add(i);
      R.push([`floor plan ${p.type}`, `${c.width}×${c.height}`, where + ', typical floor plan of the tower (page chosen by the AI)']); } catch { /* none */ }
  }
  data.plans.forEach(p => { if (!p.canvas) R.push([`floor plan ${p.type}`, 'NOT FOUND', 'add the picture by hand']); });
  let mp = pages.findIndex(t => MASTER_RE.test(t) && !/floor\s*plans?/i.test(t));
  if (ai && ai.pages.masterplan) mp = ai.pages.masterplan - 1;   /* the AI looked at the pictures: trust its page */
  if (mp >= 0) { log('Masterplan on page ' + (mp + 1)); planIdx.add(mp); const [c, where] = await pickPlan(doc, mp); keep('masterplan', c, where, 'plan'); }
  else R.push(['picture: masterplan', 'NOT FOUND', 'no page mentions a master / site / development plan']);
  if (only === 'plans') return data;
  /* text */
  data.facts = findFacts(pages, name);
  const fromAI = new Set();
  if (ai) {
    for (const k of ['developer', 'address', 'locality', 'city', 'tagline', 'about']) if (ai[k]) { data.facts[k] = ai[k]; fromAI.add(k); }
    if (ai.rera.length) { data.facts.rera = ai.rera.join(', '); fromAI.add('rera'); }
    if (!data.name && ai.building_name) data.name = ai.building_name;
  }
  for (const k of ['developer', 'address', 'locality', 'city', 'tagline', 'about', 'rera']) R.push([k, (data.facts[k] || '').slice(0, 90) || 'NOT FOUND', data.facts[k] ? (fromAI.has(k) ? 'read by the AI' : 'found in the text') : 'fill in by hand']);
  const aiNum = !!(ai && ai.key_numbers.length >= 3), aiAm = !!(ai && ai.amenities.length >= 4), aiLoc = !!(ai && ai.connectivity.length >= 3);
  data.highlights = aiNum ? ai.key_numbers.map(k => [k.value, k.label]) : findHighlights(pages);
  R.push(['key numbers', data.highlights.map(([v, l]) => `${v} ${l}`).join(', ') || 'NOT FOUND', aiNum ? 'read by the AI' : 'from the text']);
  data.amenities = aiAm ? ai.amenities.map(a => [a.name[0].toUpperCase() + a.name.slice(1), catOf(a.name, CATS, 'Community')]) : findAmenities(pages);
  R.push(['amenities', `${data.amenities.length} found`, aiAm ? 'read by the AI' : 'amenities pages']);
  data.location = aiLoc ? ai.connectivity.map(c => { const m = c.time_or_distance.match(/(\d+(?:\.\d+)?)\s*(min|km|hr)/i), t = m ? `${num(m[1])} ${m[2].toLowerCase()}` : c.time_or_distance;
    return [catOf(c.name, LOC_CATS, c.category || 'Nearby'), c.name, t]; }) : findLocations(pages);
  R.push(['connectivity', `${data.location.length} places with time or distance`, aiLoc ? 'read by the AI' : 'location pages']);
  /* photos */
  log('Picking photos…');
  const aiPhoto = async (pg, slot, plansOk) => {   /* the biggest real picture on the page the AI named */
    if (!pg || (!plansOk && planIdx.has(pg - 1))) return false;
    const pics = (await doc.pictures(pg - 1)).filter(p => p.share >= 0.06 && (goodPic(p) || coverPic(p)) && (plansOk || !looksLikePlan(p.canvas))).sort((a, b) => b.share - a.share);   /* the AI vouches for the page: full-page pictures are fine */
    return pics.length ? keep(slot, pics[0].canvas, `page ${pg} (page chosen by the AI)`) : false; };
  const coverAI = ai ? await aiPhoto(ai.pages.cover, 'cover') : false, socAI = ai ? await aiPhoto(ai.pages.society_photo, 'society') : false;
  let nAI = 0; if (ai) for (const pg of ai.pages.amenity_photos) if (await aiPhoto(pg, `amenity_${nAI + 1}`)) nAI++;
  if (ai && ai.pages.connectivity_map) await aiPhoto(ai.pages.connectivity_map, 'connectivity', true);
  const early = [];
  for (let i = 0; i < Math.min(doc.n, 4); i++) { if (planIdx.has(i)) continue; for (const p of await doc.pictures(i)) if (p.share >= 0.12 && coverPic(p) && !looksLikePlan(p.canvas)) early.push({...p, i}); }
  early.sort((a, b) => (b.share - b.i * 0.08 + (b.i === 0 ? 0.25 : 0)) - (a.share - a.i * 0.08 + (a.i === 0 ? 0.25 : 0)));   /* big photos, earlier pages first: the front page photo is the cover */
  if (coverAI) { /* the AI chose it */ } else if (early.length) keep('cover', early[0].canvas, `page ${early[0].i + 1}, largest photo`); else if (doc.n) keep('cover', (await doc.render(0)).canvas, 'page 1');
  const h0 = early.length ? ahash(early[0].canvas) : null, soc = early.slice(1).find(p => !h0 || !same(ahash(p.canvas), h0));
  if (soc && !socAI) keep('society', soc.canvas, `page ${soc.i + 1}, second photo`);
  const ph = [];
  for (const [i, t] of pages.entries()) if (!planIdx.has(i) && /amenit|lifestyle|club\s*house|facilit/i.test(t)) for (const p of await doc.pictures(i)) if (p.share >= 0.04 && goodPic(p) && !looksLikePlan(p.canvas)) ph.push({...p, i});
  ph.sort((a, b) => b.share - a.share); let n = nAI;
  for (const p of ph) { if (n >= 3) break; if (keep(`amenity_${n + 1}`, p.canvas, `page ${p.i + 1}`)) n++; }
  if (!data.images.connectivity) for (const [i, t] of pages.entries()) if (!planIdx.has(i) && /location|connectivity|neighbourhood|neighborhood/i.test(t)) { const pics = (await doc.pictures(i)).filter(p => p.share >= 0.06 && goodPic(p)); if (pics.length && keep('connectivity', pics[0].canvas, `page ${i + 1}`)) break; }
  return data;
}


/* ------------------------------------------------------------------ bigger, sharper pictures
   Small pictures are enlarged to print size (long side up to ~1800 px) in steps with smooth resampling, then lightly sharpened.
   This is a clean enlargement, not an AI re-draw: it removes blockiness, it cannot invent detail that was never in the picture. */
const ENH = {target: 1800, below: 1500, maxScale: 4};
function enhanceOn() { try { return localStorage.getItem('nb_enhance') !== '0'; } catch { return true; } }
function enhanceCanvas(src) {
  const long = Math.max(src.width, src.height);
  if (long >= ENH.below || long < 40) return src;
  let scale = Math.min(ENH.maxScale, ENH.target / long), c = src;
  while (scale > 1.01) {   /* steps of at most 2x keep edges smooth */
    const k = Math.min(2, scale), n = document.createElement('canvas');
    n.width = Math.round(c.width * k); n.height = Math.round(c.height * k);
    const x = n.getContext('2d'); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'; x.drawImage(c, 0, 0, n.width, n.height);
    c = n; scale /= k;
  }
  /* unsharp-style 3x3 sharpen on the colour channels */
  const x = c.getContext('2d'), w = c.width, h = c.height, id = x.getImageData(0, 0, w, h), d = id.data, o = new Uint8ClampedArray(d), a = 0.45;
  for (let y = 1; y < h - 1; y++) for (let xx = 1; xx < w - 1; xx++) {
    const i = (y * w + xx) * 4;
    for (let ch = 0; ch < 3; ch++) { const v = d[i + ch] * (1 + 4 * a) - a * (d[i + ch - 4] + d[i + ch + 4] + d[i + ch - w * 4] + d[i + ch + w * 4]); o[i + ch] = v; }
  }
  id.data.set(o); x.putImageData(id, 0, 0); return c;
}
async function enhanceBlob(blob) {
  if (!enhanceOn() || !blob || !/^image\/(jpeg|png|webp)/.test(blob.type)) return blob;
  try {
    const bmp = await createImageBitmap(blob), long = Math.max(bmp.width, bmp.height);
    if (long >= ENH.below) { bmp.close && bmp.close(); return blob; }
    const c = document.createElement('canvas'); c.width = bmp.width; c.height = bmp.height; c.getContext('2d').drawImage(bmp, 0, 0); bmp.close && bmp.close();
    const e = enhanceCanvas(c), png = blob.type === 'image/png';
    return await new Promise(r => e.toBlob(b => r(b || blob), png ? 'image/png' : 'image/jpeg', 0.92));
  } catch { return blob; }
}

/* ------------------------------------------------------------------ results: images + workbook */
async function images(data) {   /* -> {files: {'cover.jpg': Blob}, links: {slot: 'images/cover.jpg'}} */
  const files = {}, links = {};
  const put = async (slot, c, kind) => { if (enhanceOn()) c = enhanceCanvas(c); const f = `${slot}.${kind === 'photo' ? 'jpg' : 'png'}`; files[f] = await toBlob(c, kind); links[slot] = 'images/' + f; };
  for (const [slot, v] of Object.entries(data.images)) await put(slot, v.canvas, v.kind);
  for (const p of data.plans) if (p.canvas) await put(`${slug(p.type)}_layout`, p.canvas, 'plan');
  return {files, links};
}
function workbook(data, links) {
  if (!root.XLSX) throw new Error('The Excel library did not load. Reload the page and try again.');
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
  let txt = '';
  if (root.NBDesktop) {   /* the app's own reading (PyMuPDF + OCR for text drawn as pictures); cached, so the import afterwards does not read twice */
    try { const r = await fetch('/api/pdf/analyze', {method: 'POST', body: bytes}); if (r.ok) txt = ((await r.json()).text || []).slice(0, 6).join(' '); } catch { /* use the PDF's own text */ }
  }
  if (txt.replace(/\s/g, '').length < 40) for (let i = 1; i <= Math.min(doc.n, 6); i++) { const tc = await (await doc.pdf.getPage(i)).getTextContent(); txt += ' ' + tc.items.map(t => t.str).join(' '); }
  const match = name ? nameMatch(txt, name) : null;
  const plans = /floor\s*plan|unit\s*plan|carpet\s*area|\bbhk\b/i.test(txt), scanned = txt.replace(/\s/g, '').length < 40 * Math.min(doc.n, 6);
  return {pages: doc.n, size: bytes.length, thumbs, match, plans, scanned};
}

/* ================================================================== builder project WEB PAGES (when there is no PDF) */
const SKIPTAG = /^(SCRIPT|STYLE|NOSCRIPT|SVG|IFRAME|FORM|BUTTON|SELECT|OPTION|TEMPLATE|CANVAS|VIDEO|AUDIO)$/;
const BLOCK = /^(P|DIV|SECTION|ARTICLE|LI|UL|OL|H[1-6]|TR|TABLE|TBODY|THEAD|BR|HEADER|FOOTER|MAIN|ASIDE|DT|DD|DL|FIGURE|FIGCAPTION|BLOCKQUOTE|NAV)$/;
/* page text with the same shape as a PDF page: lines, table cells as tabs, a blank line after paragraphs and headings */
function htmlText(doc) {
  const out = [];
  const walk = n => {
    if (n.nodeType === 3) { out.push(n.nodeValue.replace(/\s+/g, ' ')); return; }
    if (n.nodeType !== 1 || SKIPTAG.test(n.tagName) || n.getAttribute('aria-hidden') === 'true' || /display:\s*none/i.test(n.getAttribute('style') || '')) return;
    const t = n.tagName, cell = t === 'TD' || t === 'TH';
    if (cell) out.push('\t'); else if (BLOCK.test(t)) out.push('\n');
    for (const c of n.childNodes) walk(c);
    if (/^(P|H[1-6]|SECTION|ARTICLE)$/.test(t)) out.push('\n\n'); else if (BLOCK.test(t)) out.push('\n');
  };
  walk(doc.body || doc.documentElement);
  return out.join('').split('\n').map(l => l.split('\t').map(c => c.replace(/\s+/g, ' ').trim()).filter(Boolean).join('\t')).join('\n').replace(/\n{3,}/g, '\n\n').trim() + '\n';
}
function meta(doc, k) { const m = doc.querySelector(`meta[property="${k}"], meta[name="${k}"]`); return m ? (m.getAttribute('content') || '').trim() : ''; }
function jsonLd(doc) {   /* schema.org data many builder sites carry: name, address, geo position, description */
  const out = {};
  const visit = o => { if (!o || typeof o !== 'object') return; if (Array.isArray(o)) { o.forEach(visit); return; }
    if (o['@graph']) visit(o['@graph']);
    const a = o.address; if (a && typeof a === 'object' && !out.address) out.address = [a.streetAddress, a.addressLocality, a.addressRegion, a.postalCode].filter(Boolean).join(', ');
    if (a && typeof a === 'object' && a.addressLocality && !out.locality) out.locality = a.addressLocality;
    const g = o.geo; if (g && g.latitude && !out.geo) out.geo = {lat: +g.latitude, lon: +g.longitude};
    if (o.latitude && o.longitude && !out.geo) out.geo = {lat: +o.latitude, lon: +o.longitude};
    if (/Residence|Apartment|Place|Product|Accommodation|RealEstate/i.test(String(o['@type'])) && o.name && !out.name) out.name = o.name;
    if (o.description && !out.description && String(o.description).length > 80) out.description = String(o.description); };
  doc.querySelectorAll('script[type="application/ld+json"]').forEach(s => { try { visit(JSON.parse(s.textContent)); } catch { /* bad json */ } });
  return out;
}
const BADIMG = /logo|icon|sprite|favicon|whatsapp|facebook|twitter|instagram|linkedin|youtube|badge|flag|arrow|loader|spinner|placeholder|blank|pixel|tracking|qr[-_]?code|rera[-_]?logo|\.svg(\?|$)|\.gif(\?|$)/i;
function pageImages(doc, base) {
  const out = new Map(), add = (u, alt, w = 0) => { if (!u || /^data:/.test(u)) return; try { u = new URL(u.trim(), base).href; } catch { return; }
    if (BADIMG.test(u) || BADIMG.test(alt || '') || !/\.(jpe?g|png|webp)(\?|$)|\/image|\/img|\/media|\/uploads|\/wp-content/i.test(u)) return;
    const o = out.get(u); if (!o) out.set(u, {url: u, alt: alt || '', w}); else if (alt && !o.alt) o.alt = alt; };
  const og = meta(doc, 'og:image'); if (og) add(og, 'cover og', 9999);
  doc.querySelectorAll('img, source').forEach(im => {
    const anc = im.closest('[class]'), alt = (im.getAttribute('alt') || im.getAttribute('title') || '') + ' ' + (anc ? anc.getAttribute('class') || '' : '');
    const ss = im.getAttribute('srcset') || im.getAttribute('data-srcset');
    if (ss) { const best = ss.split(',').map(x => x.trim().split(/\s+/)).sort((a, b) => parseInt(b[1] || 0) - parseInt(a[1] || 0))[0]; if (best) add(best[0], alt, parseInt(best[1] || 0)); }
    for (const k of ['data-src', 'data-lazy-src', 'data-original', 'data-large', 'src']) { const v = im.getAttribute(k); if (v) { add(v, alt, +im.getAttribute('width') || 0); break; } }
  });
  doc.querySelectorAll('a[href]').forEach(a => { const h = a.getAttribute('href'); if (/\.(jpe?g|png|webp)(\?|$)/i.test(h)) add(h, a.getAttribute('title') || a.textContent, 1); });
  doc.querySelectorAll('[style*="background"]').forEach(el => { const m = (el.getAttribute('style') || '').match(/url\(['"]?([^'")]+)['"]?\)/); if (m) add(m[1], el.getAttribute('class') || ''); });
  return [...out.values()];
}
const imgKind = im => { const t = (im.url + ' ' + im.alt).toLowerCase();
  if (/master[-_ ]?plan|site[-_ ]?plan|layout[-_ ]?plan|masterplan|siteplan/.test(t)) return 'master';
  if (/floor[-_ ]?plan|unit[-_ ]?plan|typical|\d\s*-?\s*bhk|carpet/.test(t)) return 'plan';
  if (/amenit|club|pool|gym|garden|lounge|play|court|lobby|yoga|deck|spa/.test(t)) return 'amenity';
  if (/location|map/.test(t)) return 'map';
  return 'photo'; };
async function loadPicture(url, timeout = 15) {
  const r = await http(url, {timeout}); if (r.status >= 400 || r.bytes.length < 3000) throw new Error('bad image');
  const type = /png/i.test(r.type) || /\.png/i.test(url) ? 'image/png' : /webp/i.test(r.type) || /\.webp/i.test(url) ? 'image/webp' : 'image/jpeg';
  const bmp = await createImageBitmap(new Blob([r.bytes], {type}));
  const c = document.createElement('canvas'); c.width = bmp.width; c.height = bmp.height; c.getContext('2d').drawImage(bmp, 0, 0); return c;
}
/* fetch an address: a PDF (bytes) or a web page (html) */
async function fetchSource(url, name, log) {
  const r = await http(url);
  const isPdf = b => b.length > 4 && b[0] === 0x25 && b[1] === 0x50 && b[2] === 0x44 && b[3] === 0x46;
  if (isPdf(r.bytes)) return {kind: 'pdf', bytes: r.bytes, url: r.url};
  const html = text(r);
  if (!(/html/i.test(r.type) || /<html|<body|<div/i.test(html.slice(0, 5000)))) throw new Error('That address is neither a PDF nor a web page.');
  for (const u of pdfLinks(html, r.url, name || 'brochure')) {
    log('Brochure link on the page: ' + u);
    try { const p = await http(u); if (isPdf(p.bytes)) return {kind: 'pdf', bytes: p.bytes, url: p.url}; } catch { /* next */ }
  }
  /* a page built by scripts arrives nearly empty: open it in the background browser */
  if (visibleText(html).length < 800 && canRender()) {
    log('The page is built by scripts: opening it in the background browser…');
    try { const rr = await renderPage(r.url); if (rr && visibleText(rr.html).length > visibleText(html).length) {
      for (const u of pdfLinks(rr.html, rr.url, name || 'brochure')) { try { const p = await http(u); if (isPdf(p.bytes)) return {kind: 'pdf', bytes: p.bytes, url: p.url}; } catch { /* next */ } }
      return {kind: 'web', html: rr.html, url: rr.url, rendered: true}; } } catch (e) { log('Background browser: ' + e.message); }
  }
  return {kind: 'web', html, url: r.url};
}
const SUBPAGE = /amenit|feature|facilit|floor|plan|layout|configur|location|connectiv|neighbo|gallery|specification|overview|about|highlight|price/i;
async function extractWeb(src, name, only, log) {
  const R = [], first = new DOMParser().parseFromString(src.html, 'text/html'), host = new URL(src.url).host;
  const docs = [{doc: first, url: src.url}];
  /* read up to 5 more pages of the same site: amenities, floor plans, location, gallery... */
  const links = [...new Set([...first.querySelectorAll('a[href]')].map(a => { try { const u = new URL(a.getAttribute('href'), src.url); u.hash = '';
    return u.host === host && u.href !== src.url && (SUBPAGE.test(u.pathname) || SUBPAGE.test(a.textContent)) && !/\.(pdf|jpe?g|png|zip)(\?|$)/i.test(u.pathname) ? u.href : ''; } catch { return ''; } }).filter(Boolean))].slice(0, 5);
  for (const u of links) { try { log('Reading ' + u); const r = await http(u); if (!(/html/i.test(r.type) || /<html/i.test(text(r).slice(0, 3000)))) continue;
    let h = text(r), at = r.url;
    if (src.rendered && visibleText(h).length < 800) { const rr = await renderPage(u).catch(() => null); if (rr) { h = rr.html; at = rr.url; } }
    docs.push({doc: new DOMParser().parseFromString(h, 'text/html'), url: at}); } catch { /* skip */ } }
  const pages = docs.map(d => htmlText(d.doc)), ld = jsonLd(first);
  const title = (ld.name || meta(first, 'og:title') || (first.querySelector('h1') || {}).textContent || first.title || '').replace(/\s*[|–—-]\s*[^|–—-]*$/, '').trim();
  name = name || title;
  const rel = nameMatch(pages.join(' '), name);
  R.push(['source', `web page${docs.length > 1 ? `s (${docs.length})` : ''}`, src.url]);
  R.push(['name check', `${Math.round(rel * 100)}% of the name's words found`, rel >= 0.6 ? 'looks right' : 'CHECK: this may be another building']);
  const data = {name, plans: [], images: {}, amenities: [], location: [], highlights: [], facts: {}, report: R, pages: docs.length, geo: ld.geo || null};
  const cfg = findConfigs(pages);
  for (const b of Object.keys(cfg).map(Number).sort((a, c) => a - c)) { const C = cfg[b], ar = C.areas, mn = Math.round(Math.min(...ar)), mx = Math.round(Math.max(...ar));
    data.plans.push({type: bhkLabel(b), bhk: b, carpet: ar.length ? (mn !== mx ? `${mn}-${mx}` : `${mn}`) : '', canvas: null, rooms: C.rooms, facing: C.facing, vastu: C.facing ? `${C.facing} facing.` : ''});
    R.push([`layout ${bhkLabel(b)}`, ar.length ? `carpet ${data.plans.at(-1).carpet} sq ft` : 'no carpet area found', 'web page text']); }
  /* pictures */
  let imgs = []; docs.forEach(d => pageImages(d.doc, d.url).forEach(im => { if (!imgs.some(x => x.url === im.url)) imgs.push(im); }));
  const order = {master: 0, plan: 1, amenity: 3, photo: 2, map: 4};
  imgs = imgs.map(im => ({...im, kind: imgKind(im)})).sort((a, b) => (b.alt.includes('cover og') - a.alt.includes('cover og')) || order[a.kind] - order[b.kind]).slice(0, only === 'plans' ? 14 : 26);
  log(`Downloading ${imgs.length} pictures…`);
  const got = [];
  { /* six at a time, 15 s each, 90 s in all; a site that blocks pictures is given up on early */
    const out = new Array(imgs.length), t0 = Date.now(); let next = 0, done = 0, fails = 0, ok = 0, stop = false;
    const worker = async () => { while (!stop) {
      const i = next++; if (i >= imgs.length) return;
      if (Date.now() - t0 > 90000) { stop = true; return; }
      try { out[i] = await loadPicture(imgs[i].url, 15); ok++; } catch { fails++; if (fails >= 8 && !ok) stop = true; }
      done++; if (done % 4 === 0 || done === imgs.length) log(`Pictures: ${done} of ${imgs.length} (${ok} downloaded)…`); } };
    await Promise.all(Array.from({length: Math.min(6, imgs.length)}, worker));
    if (stop) log(ok ? 'The site is slow: using the pictures that arrived.' : 'The site does not give out its pictures (blocked or offline): continuing without them. Add them by hand, or read the brochure PDF instead.');
    imgs.forEach((im, i) => { const c = out[i]; if (c && c.width >= 300 && c.height >= 220) got.push({...im, canvas: c, area: c.width * c.height, planLike: looksLikePlan(c)}); });
  }
  const used = []; const keep = (slot, c, where, kind = 'photo') => { const h = ahash(c); if (used.some(u => same(u, h))) return false; used.push(h); data.images[slot] = {canvas: c, kind}; R.push([`picture: ${slot}`, `${c.width}×${c.height}`, where]); return true; };
  const short = u => u.split('/').pop().split('?')[0].slice(0, 60);
  /* masterplan */
  const mp = got.find(g => g.kind === 'master') || got.find(g => g.kind !== 'plan' && g.planLike && /layout|site|master/i.test(g.url + g.alt));
  if (mp) keep('masterplan', mp.canvas, short(mp.url), 'plan'); else R.push(['picture: masterplan', 'NOT FOUND', 'add it by hand']);
  /* floor plans: by the BHK named in the file name or caption */
  for (const g of got.filter(g => g !== mp && (g.kind === 'plan' || g.planLike))) {
    const m = (g.url + ' ' + g.alt).match(/(\d(?:\.\d)?)\s*[-_ ]?\s*bhk/i), b = m ? parseFloat(m[1]) : null;
    let p = b ? data.plans.find(x => x.bhk === b) : data.plans.find(x => !x.canvas);
    if (!p && b) { data.plans.push({type: bhkLabel(b), bhk: b, carpet: '', canvas: null, rooms: [], facing: '', vastu: ''}); p = data.plans.at(-1); }
    if (p && !p.canvas) { p.canvas = g.canvas; used.push(ahash(g.canvas)); R.push([`floor plan ${p.type}`, `${g.canvas.width}×${g.canvas.height}`, short(g.url)]); }
  }
  data.plans.sort((a, b) => a.bhk - b.bhk).forEach(p => { if (!p.canvas) R.push([`floor plan ${p.type}`, 'NOT FOUND', 'add the picture by hand']); });
  if (only === 'plans') return data;
  /* text */
  data.facts = findFacts(pages, name);
  if (ld.address && !data.facts.address) data.facts.address = ld.address;
  if (ld.locality && !data.facts.locality) data.facts.locality = ld.locality;
  if (!data.facts.about) { const d = ld.description || meta(first, 'og:description') || meta(first, 'description'); if (d && d.length > 60) data.facts.about = d; }
  if (data.facts.address && !data.facts.city) { const c = CITIES.find(c => new RegExp('\\b' + c + '\\b', 'i').test(data.facts.address)); if (c) data.facts.city = c; }
  for (const k of ['developer', 'address', 'locality', 'city', 'tagline', 'about', 'rera']) R.push([k, (data.facts[k] || '').slice(0, 90) || 'NOT FOUND', data.facts[k] ? 'found on the page' : 'fill in by hand']);
  data.highlights = findHighlights(pages); R.push(['key numbers', data.highlights.map(([v, l]) => `${v} ${l}`).join(', ') || 'NOT FOUND', 'from the page']);
  data.amenities = findAmenities(pages); R.push(['amenities', `${data.amenities.length} found`, 'amenities section']);
  data.location = findLocations(pages); R.push(['connectivity', `${data.location.length} places with time or distance`, 'location section']);
  /* photos: the page's share picture first, then the largest photos; amenity photos by name */
  const photos = got.filter(g => !g.planLike && g.kind !== 'plan' && g.kind !== 'master' && g.kind !== 'map').sort((a, b) => (b.alt.includes('cover og') - a.alt.includes('cover og')) || b.area - a.area);
  const am = photos.filter(g => g.kind === 'amenity'), rest = photos.filter(g => g.kind !== 'amenity');
  for (const [slot, pool] of [['cover', rest.length ? rest : am], ['society', rest.length > 1 ? rest : photos]]) for (const g of pool) if (keep(slot, g.canvas, short(g.url))) break;
  let n = 0; for (const g of [...am, ...rest]) { if (n >= 3) break; if (keep(`amenity_${n + 1}`, g.canvas, short(g.url))) n++; }
  return data;
}
async function glanceWeb(url) {
  const r = await http(url), doc = new DOMParser().parseFromString(text(r), 'text/html'), base = r.url;
  const img = meta(doc, 'og:image'); let thumb = '';
  if (img) { try { const c = await loadPicture(new URL(img, base).href), k = Math.min(1, 480 / c.width), o = document.createElement('canvas'); o.width = c.width * k; o.height = c.height * k; o.getContext('2d').drawImage(c, 0, 0, o.width, o.height); thumb = o.toDataURL('image/jpeg', 0.8); } catch { /* no picture */ } }
  return {title: (meta(doc, 'og:title') || doc.title || '').trim(), description: (meta(doc, 'og:description') || meta(doc, 'description')).slice(0, 220), thumb,
    pictures: pageImages(doc, base).length, pdfs: pdfLinks(text(r), base, 'brochure').length};
}

/* ================================================================== CONNECTIVITY from OpenStreetMap (free)
   Nominatim finds the project, Overpass lists nearby stations, schools, hospitals, malls and the airport,
   OSRM gives driving times (a distance-based estimate if OSRM does not answer). Map data © OpenStreetMap contributors. */
const R_EARTH = 6371;
const haversine = (a, b) => { const r = x => x * Math.PI / 180, dLat = r(b.lat - a.lat), dLon = r(b.lon - a.lon);
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(dLon / 2) ** 2; return 2 * R_EARTH * Math.asin(Math.sqrt(h)); };
async function geocode(queries, log) {
  for (const q of queries.filter(Boolean)) {
    try { const r = await http('https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=in&q=' + encodeURIComponent(q));
      const j = JSON.parse(text(r)); if (j[0]) { log(`Found on the map: ${j[0].display_name.slice(0, 90)}`); return {lat: +j[0].lat, lon: +j[0].lon, label: j[0].display_name}; } }
    catch (e) { log('Map search: ' + e.message); }
    await sleep(1100);   /* Nominatim allows one request a second */
  }
  return null;
}
async function osmNearby({name, address, locality, city, geo}, log = () => {}) {
  const pt = geo && geo.lat ? geo : await geocode([address, [name, locality, city].filter(Boolean).join(', '), [locality, city].filter(Boolean).join(', ')], log);
  if (!pt) throw new Error('Could not find the society on the map. Add its address or locality under Text, then try again.');
  const A = `${pt.lat},${pt.lon}`;
  /* light query (nodes + ways, small radii, airport only as nodes/ways with an IATA code) asked of three mirrors at once; the first useful answer wins */
  const q = `[out:json][timeout:15];(nw(around:4000,${A})[railway=station][name];nw(around:4000,${A})[station=subway][name];nw(around:3000,${A})[amenity=school][name];` +
    `nw(around:4000,${A})[amenity=hospital][name];nw(around:5000,${A})[shop=mall][name];nw(around:30000,${A})[aeroway=aerodrome][iata];);out center 250;`;
  let els = [];
  const ask = ep => http(ep, {method: 'POST', body: 'data=' + encodeURIComponent(q), type: 'application/x-www-form-urlencoded'})
    .then(r => { const e = JSON.parse(text(r)).elements || []; if (!e.length) throw new Error('no places'); return e; });
  try { els = await Promise.any(['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter', 'https://overpass.private.coffee/api/interpreter'].map(ask)); }
  catch (e) { log('Map places: ' + ((e.errors || []).map(x => x.message).join('; ') || e.message)); }
  if (!els.length) throw new Error('The map service did not answer. Try again in a minute.');
  const cat = t => t.aeroway ? 'Airport' : t.station === 'subway' || t.subway === 'yes' || /metro/i.test(`${t.name} ${t.network || ''} ${t.operator || ''}`) ? 'Metro'
    : t.railway === 'station' ? 'Railway' : t.amenity === 'school' ? 'Schools' : t.amenity === 'hospital' ? 'Hospitals' : t.shop === 'mall' ? 'Malls' : '';
  const places = []; const seen = new Set();
  for (const e of els) { const t = e.tags || {}, c = cat(t), lat = e.lat ?? (e.center || {}).lat, lon = e.lon ?? (e.center || {}).lon, nm = (t['name:en'] || t.name || '').trim();
    if (!c || !nm || lat === undefined || seen.has(c + nm.toLowerCase())) continue; seen.add(c + nm.toLowerCase()); places.push({cat: c, name: nm, lat, lon, km: haversine(pt, {lat, lon})}); }
  const per = {Metro: 2, Railway: 1, Schools: 2, Hospitals: 2, Malls: 2, Airport: 1}, pick = [];
  for (const c of Object.keys(per)) pick.push(...places.filter(p => p.cat === c).sort((a, b) => a.km - b.km).slice(0, per[c]));
  if (!pick.length) throw new Error('No stations, schools, hospitals or malls found near this address on the map.');
  /* driving times */
  let mins = null;
  try { const coords = [pt, ...pick].map(p => `${p.lon.toFixed(5)},${p.lat.toFixed(5)}`).join(';');
    const r = await http(`https://router.project-osrm.org/table/v1/driving/${coords}?sources=0&annotations=duration`);
    const j = JSON.parse(text(r)); if (j.code === 'Ok') mins = j.durations[0].slice(1); } catch (e) { log('Driving times: ' + e.message + ' (using an estimate)'); }
  const rows = pick.map((p, i) => { const sec = mins && mins[i] ? mins[i] * 1.4 : (p.km * 1.35 / 22) * 3600;   /* city traffic allowance */
    return [p.cat, p.name.slice(0, 60), `${Math.max(1, Math.round(sec / 60))} min`, +p.km.toFixed(1)]; });
  return {rows, point: pt, timed: !!mins};
}

/* a picture from an address (Excel picture links). The apps fetch it themselves; a plain browser can only open links that allow it. */
function sniffImage(b) {
  if (b.length > 12 && b[0] === 0xFF && b[1] === 0xD8) return 'image/jpeg';
  if (b.length > 8 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4E && b[3] === 0x47) return 'image/png';
  if (b.length > 12 && b[0] === 0x52 && b[1] === 0x49 && b[2] === 0x46 && b[3] === 0x46 && b[8] === 0x57 && b[9] === 0x45) return 'image/webp';
  if (b.length > 6 && b[0] === 0x47 && b[1] === 0x49 && b[2] === 0x46) return 'image/gif';
  if (/^\s*(<\?xml[^>]*>\s*)?<svg[\s>]/i.test(new TextDecoder().decode(b.slice(0, 400)))) return 'image/svg+xml';
  return '';
}
async function fetchImage(url, timeout = 20) {
  let r;
  try { r = await http(url, {timeout}); }
  catch (e) { throw new Error(root.NBDesktop || canSearch() ? (e.message || 'could not reach the link') : 'A web browser is not allowed to open that link. Use the desktop or phone app, or upload the picture.'); }
  if (r.status >= 400) throw new Error(`the link answered ${r.status}: is it public (Anyone with the link)?`);
  const type = sniffImage(r.bytes);
  if (!type) throw new Error('the link did not give a picture: is sharing set to "Anyone with the link"?');
  return {bytes: r.bytes, type};
}
root.NBImport = {enhanceBlob, enhanceOn, enhanceCanvas, fetchImage, canRender, renderPage, canBrowse, browse, readStored, fetchSource, extractWeb, glanceWeb, osmNearby, glance, canSearch, findCandidates, download, extract, images, workbook, tokens, slug};
})(window);
