/* The ONE-TAB input form (one column per society): reading it and turning each society into the sheets the designs already use.
   Mirrors brochure/batch_input.py (keep both in step). Needs window.NB_BATCH_FIELDS (batch_fields.js) and XLSX.
   window.NBBatch = { detect(wb), societies(wb), toWorkbook(society), directUrl(url) } */
(function (root) {
  'use strict';
  const FIRST_COL = 4;   // E (0-based)
  const norm = t => String(t == null ? '' : t).toLowerCase().replace(/[^a-z0-9]/g, '');
  const F = () => root.NB_BATCH_FIELDS || [];
  const fieldBy = () => { const m = new Map(); F().forEach(([sec, key, label]) => m.set(norm(sec) + '|' + norm(label), key)); return m; };
  const labels = () => new Set(F().map(f => norm(f[2])));
  const LINK_KEY = /^(ph_|qr_url$|t\d_plan$|n\d_photo$)/;

  function sheetOf(wb) {
    const L = labels();
    for (const name of wb.SheetNames) {
      const ws = wb.Sheets[name]; if (!ws || !ws['!ref']) continue;
      const rg = XLSX.utils.decode_range(ws['!ref']); let hit = 0;
      for (let r = rg.s.r; r <= Math.min(rg.e.r, 150); r++) { const c = ws[XLSX.utils.encode_cell({r, c: 1})]; if (c && L.has(norm(c.v))) hit++; }
      if (hit >= 6) return ws;
    }
    return null;
  }
  const detect = wb => !!sheetOf(wb) && !(wb.Sheets.society && wb.Sheets.units);

  function societies(wb) {
    const ws = sheetOf(wb); if (!ws) throw new Error('This is not the one-tab brochure form.');
    const rg = XLSX.utils.decode_range(ws['!ref']), FB = fieldBy(), rowkey = {}; let sec = '';
    for (let r = rg.s.r; r <= rg.e.r; r++) {
      const a = ws[XLSX.utils.encode_cell({r, c: 0})]; if (a && a.v !== '' && a.v != null) sec = norm(a.v);
      const b = ws[XLSX.utils.encode_cell({r, c: 1})]; const k = b ? FB.get(sec + '|' + norm(b.v)) : null; if (k) rowkey[r] = k;
    }
    const nameRow = +Object.keys(rowkey).find(r => rowkey[r] === 'name'), out = [];
    for (let c = FIRST_COL; c <= rg.e.c; c++) {
      const nc = ws[XLSX.utils.encode_cell({r: nameRow, c})]; if (!nc || String(nc.v).trim() === '') continue;
      const v = {};
      for (const r in rowkey) {
        const cell = ws[XLSX.utils.encode_cell({r: +r, c})]; if (!cell) continue;
        let x = typeof cell.v === 'string' ? cell.v.trim() : cell.v;
        if (LINK_KEY.test(rowkey[r]) && cell.l && cell.l.Target) x = cell.l.Target;   // a link typed as "click here"
        if (x !== '' && x != null) v[rowkey[r]] = x;
      }
      out.push({index: out.length + 1, column: XLSX.utils.encode_col(c), name: String(v.name), v});
    }
    return out;
  }

  /* ---------- converting ---------- */
  function priceLac(x) {   // 98 -> 98 | '1.25 Cr' -> 125 | '98 L' -> 98
    if (x === '' || x == null) return null; if (typeof x === 'number') return x;
    const t = String(x).toLowerCase().replace(/,/g, '').replace(/₹|rs\.?/g, '').trim();
    let m = t.match(/^([\d.]+)\s*(cr|crore|crores)\b/); if (m) return Math.round(parseFloat(m[1]) * 100 * 100) / 100;
    m = t.match(/^([\d.]+)\s*(l|lac|lacs|lakh|lakhs)?\b/); return m ? parseFloat(m[1]) : null;
  }
  const split = (t, re) => String(t == null ? '' : t).split(re).map(s => s.trim()).filter(Boolean);
  const AMEN = [['Sports', 'court cricket tennis badminton basketball squash skate cycl jogging track football swim pool golf sports arena pitch rink games'],
    ['Wellness', 'gym yoga meditation spa steam sauna jacuzzi reflexology wellness fitness walking hammock butterfly aerobics'], ['Kids', 'play creche kids children child']];
  const PLACE = [['Metro', 'metro station railway rail'], ['Malls', 'mall market plaza retail hypercity dmart d-mart'], ['Schools', 'school college academy university institute vidyalaya'],
    ['Hospitals', 'hospital clinic medical nursing healthcare'], ['Highways', 'highway expressway road bridge nh link flyover'], ['Airport', 'airport'], ['Business', 'bkc business it park tech park office sez']];
  const cat = (t, table, dflt) => { t = t.toLowerCase(); for (const [c, ws] of table) if (ws.split(' ').some(w => t.includes(w))) return c; return dflt; };
  const slug = t => String(t).toLowerCase().replace(/[^a-z0-9]+/g, '') || 'type';

  function amenityRows(text) { const seen = new Set(), out = []; for (const a of split(text, /[,;\n•]+/)) if (!seen.has(a.toLowerCase())) { seen.add(a.toLowerCase()); out.push([a[0].toUpperCase() + a.slice(1), cat(a, AMEN, 'Community')]); } return out; }
  function placeRows(text) {
    const out = [];
    for (const p of split(text, /[;\n]+/)) {
      const m = p.match(/^(.*?)\s*[-–—:|]\s*([\d.]+\s*(?:min|mins|minutes|km|kms|hr|hrs)?)\s*$/i); if (!m) continue;
      let name = m[1].trim(), t = m[2].trim().toLowerCase().replace(/\s+/g, ' ');
      if (/^[\d.]+$/.test(t)) t += ' min'; t = t.replace(/\b(mins|minutes)\b/, 'min').replace(/\bkms\b/, 'km');
      if (name) out.push([cat(name, PLACE, 'Nearby'), name, t]);
    }
    return out;
  }

  function toLegacy(s) {
    const v = s.v, g = (k, d = '') => (v[k] == null ? d : v[k]);
    const soc = [['key', 'value']];
    [['name', 'name'], ['locality', 'locality'], ['city', 'city'], ['developer', 'developer'], ['tagline', 'tagline'], ['about_society', 'about'], ['address', 'address'], ['rera', 'rera'], ['qr_url', 'qr_url'],
     ['floors', 'floors'], ['amenities_count', 'amenities_count'], ['project_size_acres', 'project_size_acres'], ['towers', 'towers'], ['total_apartments', 'total_apartments'], ['open_space_pct', 'open_space_pct']]
      .forEach(([k, src]) => { if (g(src) !== '') soc.push([k, g(src)]); });
    const fp = [['floor_plan_type', 'bhk', 'carpet_sqft', 'builtup_sqft', 'vastu', 'rooms', 'plan_image', 'homes_available', 'price_min_lac', 'price_max_lac', 'facing_text']];
    const images = [['slot', 'what to put', 'page', 'link_or_file']];
    for (let n = 1; n <= 4; n++) {
      const t = g(`t${n}_type`); if (t === '') continue;
      const bm = String(t).match(/(\d(?:\.\d)?)/);
      fp.push([t, bm ? parseFloat(bm[1]) : '', g(`t${n}_carpet`), g(`t${n}_builtup`), g(`t${n}_notes`), '', g(`t${n}_plan`), g(`t${n}_homes`), priceLac(g(`t${n}_price_from`)) || '', priceLac(g(`t${n}_price_to`)) || '', g(`t${n}_facing`)]);
      if (g(`t${n}_plan`) !== '') images.push([`${slug(t)}_layout`, '', '', g(`t${n}_plan`)]);
    }
    const near = [['name', 'locality', 'from_2bhk_lac', 'from_3bhk_lac', 'show_bhk', 'image']];
    for (let n = 1; n <= 3; n++) {
      if (g(`n${n}_name`) === '') continue;
      const p2 = priceLac(g(`n${n}_p2`)), p3 = priceLac(g(`n${n}_p3`));
      near.push([g(`n${n}_name`), g(`n${n}_area`), p2 || '', p3 || '', [[2, p2], [3, p3]].filter(x => x[1]).map(x => x[0]).join(',') || '2,3', g(`n${n}_photo`)]);
      if (g(`n${n}_photo`) !== '') images.push([`nearby_${near.length - 1}`, '', '', g(`n${n}_photo`)]);
    }
    [['cover', 'ph_cover'], ['society', 'ph_society'], ['masterplan', 'ph_masterplan'], ['connectivity', 'ph_connectivity'], ['amenity_1', 'ph_amenity_1'], ['amenity_2', 'ph_amenity_2'], ['amenity_3', 'ph_amenity_3'], ['thankyou', 'ph_thankyou']]
      .forEach(([slot, key]) => { if (g(key) !== '') images.push([slot, '', '', g(key)]); });
    const gallery = [['image', 'caption'], ...['ph_home_1', 'ph_home_2', 'ph_home_3'].filter(k => g(k) !== '').map(k => [g(k), ''])];
    return {gallery, society: soc, units: [['unit_id', 'tower', 'floor', 'bhk', 'floor_plan_type', 'area_sqft', 'facing', 'parking', 'price_lac', 'status']], floor_plans: fp,
      amenities: [['name', 'category'], ...amenityRows(g('amenities'))], location: [['category', 'name', 'time'], ...placeRows(g('places'))], highlights: [['value', 'label']], nearby: near, images};
  }
  function toWorkbook(s) { const wb = XLSX.utils.book_new(), L = toLegacy(s); for (const [name, rows] of Object.entries(L)) XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(rows), name); return wb; }

  /* ---------- picture links: share links -> direct picture addresses (same rules as build.py direct_link) ---------- */
  function directUrl(url) {
    url = String(url).trim();
    let m = url.match(/drive\.google\.com\/(?:file\/d\/|open\?id=|uc\?(?:export=\w+&)?id=)([\w-]+)/);
    if (m) return `https://drive.google.com/uc?export=download&id=${m[1]}`;
    if (/dropbox\.com/.test(url)) return /[?&]dl=0/.test(url) ? url.replace(/([?&])dl=0/, '$1dl=1') : url + (url.includes('?') ? '&' : '?') + 'dl=1';
    m = url.match(/^https?:\/\/github\.com\/([^/]+)\/([^/]+)\/blob\/(.+)$/); if (m) return `https://raw.githubusercontent.com/${m[1]}/${m[2]}/${m[3]}`;
    return url;
  }
  root.NBBatch = {detect, societies, toWorkbook, toLegacy, directUrl, priceLac, amenityRows, placeRows};
})(window);
