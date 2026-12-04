/* Saves your work inside this app / browser (IndexedDB), so leaving the page, going Back, or a reload brings it back.
   Every brochure you work on is kept as its own entry (the History card on the left): click one to switch to it.
   Saved: the workbook, every picture, your edits and rotations, the page you were on. Nothing leaves the device. */
window.NBPersist = function (env) {
  const {st, $, render, showErr} = env;
  const DB = 'nobroker-studio', STORE = 'work', MAX_AGE = 6 * 3600 * 1000, MAX_KEEP = 30;
  const open = () => new Promise((res, rej) => { const r = indexedDB.open(DB, 1); r.onupgradeneeded = () => r.result.createObjectStore(STORE); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const tx = async (mode, fn) => { const db = await open(); return new Promise((res, rej) => { const t = db.transaction(STORE, mode); let q; try { q = fn(t.objectStore(STORE)); } catch (e) { db.close(); rej(e); return; } t.oncomplete = () => { db.close(); res(q && q.result); }; t.onerror = () => { db.close(); rej(t.error); }; }); };
  const put = (k, v) => tx('readwrite', s => s.put(v, k)), get = k => tx('readonly', s => s.get(k)), del = k => tx('readwrite', s => s.delete(k));
  const entries = async () => { const db = await open(); return new Promise((res, rej) => { const out = [], c = db.transaction(STORE, 'readonly').objectStore(STORE).openCursor(); c.onsuccess = () => { const cur = c.result; if (cur) { out.push([cur.key, cur.value]); cur.continue(); } else { db.close(); res(out); } }; c.onerror = () => { db.close(); rej(c.error); }; }); };
  const blobOf = async u => { try { return await (await fetch(u)).blob(); } catch { return null; } };
  const mapBlobs = async o => { const r = {}; for (const [k, u] of Object.entries(o || {})) { const b = typeof u === 'string' && (u.startsWith('blob:') || u.startsWith('data:')) ? await blobOf(u) : null; if (b) r[k] = b; } return r; };
  const clone = v => { try { return JSON.parse(JSON.stringify(v ?? {})); } catch { return {}; } };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

  let busy = false, off = false, lastSig = '', baseline = null, curWb = null, curKey = null, sampleLike = false;
  const sig = () => { if (!st.wb) return ''; let h = 0; const t = JSON.stringify([st.fileName, st.edits, st.rot, st.picks, Object.keys(st.files), Object.keys(st.uploads), st.wb.Sheets]); for (let i = 0; i < t.length; i += 7) h = (h * 31 + t.charCodeAt(i)) | 0; return t.length + ':' + h; };
  const title = () => { const s = st.ctx && st.ctx.s; return (s && s.name) || String(st.fileName || 'Brochure').replace(/\.xlsx$/i, ''); };

  /* a small picture for the History list: the cover photo, else the society photo */
  async function thumb() {
    const pool = {...st.files, ...st.uploads}, k = ['cover', 'society'].map(w => Object.keys(pool).find(n => n.replace(/^(imp_|pick_)/, '').toLowerCase().startsWith(w))).find(Boolean);
    if (!k) return '';
    try {
      const bm = await createImageBitmap(await (await fetch(pool[k])).blob()), w = 112, h = Math.max(40, Math.round(w * bm.height / bm.width)), c = document.createElement('canvas');
      c.width = w; c.height = Math.min(h, 140); c.getContext('2d').drawImage(bm, 0, 0, w, h); return c.toDataURL('image/jpeg', 0.7);
    } catch { return ''; }
  }

  async function save(force) {
    if (busy || off || !st.wb || st.batch) return;
    const g = sig();
    if (st.wb !== curWb) { curWb = st.wb; curKey = null; baseline = g; lastSig = ''; sampleLike = st.fileName === 'Sample'; }   /* a different workbook = a new History entry */
    if (g === lastSig && !force) return;
    if (sampleLike && g === baseline) return;   /* the untouched sample is not kept */
    busy = true; lastSig = g;
    try {
      if (!curKey) curKey = 'b:' + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
      await put(curKey, {t: Date.now(), title: title(), city: (st.ctx && st.ctx.s && st.ctx.s.city) || '', pages: (st.pages || []).length, thumb: await thumb(),
        name: st.fileName || '', base: st.base || '', wb: XLSX.write(st.wb, {type: 'array', bookType: 'xlsx'}), files: await mapBlobs(st.files), uploads: await mapBlobs(st.uploads),
        linkImgs: clone(st.linkImgs), rot: clone(st.rot), edits: clone(st.edits), picks: clone(st.picks), cur: st.cur || 0, scope: st.scope || 'all'});
      prune().then(drawHist);
    } catch (e) { off = true; console.warn('offline save is off:', e && e.message); }
    busy = false;
  }
  async function prune() {   /* keep the newest MAX_KEEP brochures */
    const all = (await entries()).filter(([, v]) => v && v.wb).sort((a, b) => b[1].t - a[1].t);
    for (const [k] of all.slice(MAX_KEEP)) if (k !== curKey) await del(k);
  }
  const url = b => URL.createObjectURL(b);
  async function restore(rec, key) {
    st.wb = XLSX.read(rec.wb, {type: 'array'}); st.fileName = rec.name; st.base = rec.base; st.batch = null;
    st.files = {}; for (const [k, b] of Object.entries(rec.files || {})) st.files[k] = url(b);
    st.uploads = {}; for (const [k, b] of Object.entries(rec.uploads || {})) st.uploads[k] = url(b);
    st.linkImgs = rec.linkImgs || {}; st.rot = rec.rot || {}; st.edits = rec.edits || {}; st.picks = rec.picks || {}; st.scope = rec.scope || 'all'; st.txDrawn = false; st.txOpen = null;
    showErr(''); st.cur = rec.cur || 0; render();
    curWb = st.wb; curKey = key; baseline = lastSig = sig(); sampleLike = false;
  }

  /* ---- the History card */
  const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : new Date(t).toLocaleDateString(undefined, {day: 'numeric', month: 'short'}); };
  const dayGroup = t => { const d = new Date(), s0 = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(), day = 86400000; return t >= s0 ? 'Today' : t >= s0 - day ? 'Yesterday' : t >= s0 - 7 * day ? 'Previous 7 days' : 'Older'; };
  async function drawHist() {
    const box = $('hist'); if (!box) return;
    let list = []; try { list = (await entries()).filter(([, v]) => v && v.wb).map(([k, v]) => ({k, ...v, title: v.title || String(v.name || 'Brochure').replace(/\.xlsx$/i, '')})).sort((a, b) => b.t - a.t); } catch { /* storage not available */ }
    const q = ($('histQ') && $('histQ').value || '').trim().toLowerCase(); if (q) list = list.filter(x => (x.title + ' ' + (x.city || '')).toLowerCase().includes(q));
    if (!list.length) { box.innerHTML = `<p class="hint">${q ? 'No brochure matches.' : 'Nothing yet. Every brochure you open or import is kept here, so you can switch back to it.'}</p>`; return; }
    let last = '', html = '';
    for (const x of list) {
      const g = dayGroup(x.t); if (g !== last) { html += `<div class="hg">${g}</div>`; last = g; }
      html += `<div class="hrow${x.k === curKey ? ' on' : ''}" data-k="${esc(x.k)}"><button class="hgo" type="button" aria-label="Open ${esc(x.title)}">`
        + `<span class="hth">${x.thumb ? `<img src="${x.thumb}" alt="">` : esc((x.title || '?').trim().charAt(0).toUpperCase())}</span>`
        + `<span class="htx"><b>${esc(x.title)}</b><small>${esc([x.city, x.pages ? x.pages + ' pages' : '', ago(x.t)].filter(Boolean).join(' · '))}</small></span></button>`
        + `<button class="hdel" type="button" aria-label="Remove ${esc(x.title)} from history" title="Remove from history">×</button></div>`;
    }
    box.innerHTML = html;
  }
  /* the sidebar itself: open on wide screens, a drawer on phones */
  const phone = () => matchMedia('(max-width:768px)').matches;
  function setSide(on, keep) { document.body.classList.toggle('side', on); if (!keep) try { localStorage.setItem('nb_side', on ? '1' : '0'); } catch { /* fine */ } }
  (() => { let v = null; try { v = localStorage.getItem('nb_side'); } catch { /* fine */ } setSide(phone() ? false : v === null ? innerWidth >= 1100 : v === '1', true); })();
  $('sideX').addEventListener('click', () => setSide(false)); $('sideOpen').addEventListener('click', () => setSide(true));
  $('sideNew').addEventListener('click', async () => {   /* save what is open, then start clean: no restore, Import opens */
    try { await save(true); } catch { /* fine */ }
    try { sessionStorage.setItem('nb_skip_restore', '1'); sessionStorage.setItem('nb_new', '1'); } catch { /* fine */ }
    location.reload();
  });
  $('histQ').addEventListener('input', drawHist);
  async function switchTo(k) {
    if (k === curKey) return;
    await save(true);   /* what you have open now is saved first */
    const rec = await get(k); if (!rec || !rec.wb) { drawHist(); return; }
    await restore(rec, k); rec.t = Date.now(); try { await put(k, rec); } catch { /* fine */ } drawHist();
    const m = $('main'); if (m && m.scrollIntoView) m.scrollIntoView({behavior: 'smooth'});
  }
  document.addEventListener('click', async e => {
    const row = e.target.closest && e.target.closest('#hist .hrow'); if (!row) return;
    const k = row.dataset.k;
    if (e.target.closest('.hdel')) { if (!confirm('Remove this brochure from the history?')) return; await del(k); if (k === curKey) { curKey = null; baseline = lastSig = sig(); sampleLike = true; } drawHist(); }
    else if (e.target.closest('.hgo')) { switchTo(k); if (phone()) setSide(false, true); }
  });

  const fresh = $('resume');
  async function startup() {   /* true when your last work was brought back (then the sample is not loaded) */
    if (!window.indexedDB) return false;
    drawHist();
    let skip = false; try { skip = sessionStorage.getItem('nb_skip_restore') === '1'; sessionStorage.removeItem('nb_skip_restore'); } catch { /* fine */ }
    if (skip) return false;
    let all = []; try { all = (await entries()).filter(([, v]) => v && v.wb).sort((a, b) => b[1].t - a[1].t); } catch { return false; }
    if (!all.length) return false;
    const [key, rec] = all[0], label = rec.title || (rec.name || 'your brochure').replace(/\.xlsx$/i, '');
    if (Date.now() - rec.t < MAX_AGE) {
      try { await restore(rec, key); } catch (e) { console.warn(e); return false; }
      fresh.hidden = false; fresh.innerHTML = `Back where you left off: <b>${esc(label)}</b> (saved ${ago(rec.t)}) · <a href="#" id="rsFresh" style="text-decoration:underline">Start with the sample instead</a>`;
    } else {
      fresh.hidden = false; fresh.innerHTML = `Your last brochure <b>${esc(label)}</b> was saved ${ago(rec.t)}. <button class="pill sm" id="rsGo">Continue</button> <a href="#" id="rsFresh" style="text-decoration:underline">Not now</a>`;
      $('rsGo').onclick = async () => { await restore(rec, key); fresh.hidden = true; drawHist(); };
    }
    $('rsFresh').onclick = e => { e.preventDefault(); try { sessionStorage.setItem('nb_skip_restore', '1'); } catch { /* fine */ } location.reload(); };
    drawHist();
    return Date.now() - rec.t < MAX_AGE;
  }
  setInterval(save, 3000);
  addEventListener('pagehide', save); document.addEventListener('visibilitychange', () => { if (document.hidden) save(); });
  return {startup, save, drawHist, clear: async () => { for (const [k] of await entries()) await del(k); drawHist(); }};
};
