/* Saves your work inside this app / browser (IndexedDB), so leaving the page, going Back, or a reload brings it back.
   Saved: the workbook, every picture, your edits and rotations, the page you were on. Nothing leaves the device. */
window.NBPersist = function (env) {
  const {st, $, render, showErr} = env;
  const DB = 'nobroker-studio', STORE = 'work', KEY = 'last', MAX_AGE = 6 * 3600 * 1000;
  const open = () => new Promise((res, rej) => { const r = indexedDB.open(DB, 1); r.onupgradeneeded = () => r.result.createObjectStore(STORE); r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  const tx = async (mode, fn) => { const db = await open(); return new Promise((res, rej) => { const t = db.transaction(STORE, mode), q = fn(t.objectStore(STORE)); t.oncomplete = () => { db.close(); res(q && q.result); }; t.onerror = () => { db.close(); rej(t.error); }; }); };
  const put = v => tx('readwrite', s => s.put(v, KEY)), get = () => tx('readonly', s => s.get(KEY)), del = () => tx('readwrite', s => s.delete(KEY));
  const blobOf = async u => { try { return await (await fetch(u)).blob(); } catch { return null; } };
  const mapBlobs = async o => { const r = {}; for (const [k, u] of Object.entries(o || {})) { const b = typeof u === 'string' && (u.startsWith('blob:') || u.startsWith('data:')) ? await blobOf(u) : null; if (b) r[k] = b; } return r; };
  const clone = v => { try { return JSON.parse(JSON.stringify(v ?? {})); } catch { return {}; } };

  let busy = false, off = false, lastSig = '', baseline = null;
  const sig = () => { if (!st.wb) return ''; let h = 0; const t = JSON.stringify([st.fileName, st.edits, st.rot, st.picks, Object.keys(st.files), Object.keys(st.uploads), st.wb.Sheets]); for (let i = 0; i < t.length; i += 7) h = (h * 31 + t.charCodeAt(i)) | 0; return t.length + ':' + h; };
  async function save() {
    if (busy || off || !st.wb || st.batch) return;
    const g = sig(); if (g === lastSig) return;
    if (baseline === null) { baseline = g; lastSig = g; if (st.fileName === 'Sample') return; }   /* the untouched sample is not saved over your own work */
    if (st.fileName === 'Sample' && g === baseline) return;
    busy = true; lastSig = g;
    try {
      await put({t: Date.now(), name: st.fileName || '', base: st.base || '', wb: XLSX.write(st.wb, {type: 'array', bookType: 'xlsx'}), files: await mapBlobs(st.files), uploads: await mapBlobs(st.uploads),
        linkImgs: clone(st.linkImgs), rot: clone(st.rot), edits: clone(st.edits), picks: clone(st.picks), cur: st.cur || 0, scope: st.scope || 'all'});
    } catch (e) { off = true; console.warn('offline save is off:', e && e.message); }
    busy = false;
  }
  const url = b => URL.createObjectURL(b);
  async function restore(rec) {
    st.wb = XLSX.read(rec.wb, {type: 'array'}); st.fileName = rec.name; st.base = rec.base; st.batch = null;
    st.files = {}; for (const [k, b] of Object.entries(rec.files || {})) st.files[k] = url(b);
    st.uploads = {}; for (const [k, b] of Object.entries(rec.uploads || {})) st.uploads[k] = url(b);
    st.linkImgs = rec.linkImgs || {}; st.rot = rec.rot || {}; st.edits = rec.edits || {}; st.picks = rec.picks || {}; st.scope = rec.scope || 'all'; st.txDrawn = false; st.txOpen = null;
    showErr(''); st.cur = rec.cur || 0; render();
  }
  const ago = t => { const m = Math.round((Date.now() - t) / 60000); return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : Math.round(m / 60) + ' h ago'; };
  const fresh = $('resume');
  async function startup() {   /* true when your last work was brought back (then the sample is not loaded) */
    if (!window.indexedDB) return false;
    let rec; try { rec = await get(); } catch { return false; }
    if (!rec || !rec.wb) return false;
    const label = (rec.name || 'your brochure').replace(/\.xlsx$/i, '');
    if (Date.now() - rec.t < MAX_AGE) {
      try { await restore(rec); baseline = lastSig = sig(); } catch (e) { console.warn(e); return false; }
      fresh.hidden = false; fresh.innerHTML = `Back where you left off: <b>${label}</b> (saved ${ago(rec.t)}) · <a href="#" id="rsFresh" style="text-decoration:underline">Start fresh</a>`;
    } else {
      fresh.hidden = false; fresh.innerHTML = `Your last brochure <b>${label}</b> was saved ${ago(rec.t)}. <button class="pill sm" id="rsGo">Continue</button> <a href="#" id="rsFresh" style="text-decoration:underline">Start fresh</a>`;
      $('rsGo').onclick = async () => { await restore(rec); baseline = lastSig = sig(); fresh.hidden = true; };
    }
    $('rsFresh').onclick = async e => { e.preventDefault(); await del(); location.reload(); };
    return Date.now() - rec.t < MAX_AGE;
  }
  setInterval(save, 3000);
  addEventListener('pagehide', save); document.addEventListener('visibilitychange', () => { if (document.hidden) save(); });
  return {startup, save, clear: del};
};
