/* Brochure Studio renderer.
   Every page type (cover, why, society, masterplan, amenities, layout, details, similar societies,
   thank you, back cover) exists in 6 designs: a = Signature (the team's Canva template), b..f = new.
   Pages are mixed per page: picks = {cover:'a', why:'b', ...}. Text and photos come from ctx only. */
(function (root) {
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const A = 'assets/', SG = 'assets/signature/', NBI = 'assets/nb/';
const PAGE_KEYS = ['cover','why','soc','mp','am','lay','det','nb','ty','bk'];
const PAGE_NAMES = {cover:'Cover', why:'Why NoBroker', soc:'The society', mp:'Masterplan', am:'Amenities', lay:'Floor plan', det:'Home details', nb:'Similar societies', ty:'Thank you', bk:'Back cover'};
const STYLES = [
  {id:'a', name:'Signature', note:'Your Canva template'},
  {id:'b', name:'Brandbook', note:'Cream paper, red side band'},
  {id:'c', name:'Minimal', note:'Grey, serif accents, red blocks'},
  {id:'d', name:'Atelier', note:'Warm paper, charcoal panels'},
  {id:'e', name:'Profile', note:'Diagonal cuts, hex badges'},
  {id:'f', name:'Column', note:'Red column, beige panels'}
];

/* ---------- layout tables for designs b..f: part -> [x, y, w, h, shape] ---------- */
const R = (x, y, w, h, c) => [x, y, w, h, c || ''];
const row = (n, x, y, w, h, gap) => Array.from({length:n}, (_, i) => { const cw = (w - gap*(n-1)) / n; return R(Math.round(x + i*(cw+gap)), y, Math.round(cw), h); });
const stats = (x, y, w, h1, y2, h2, gap) => { const a = row(4, x, y, w, h1, gap || 8), b = row(3, x, y2, w, h2, gap || 8); return {st0:a[0], st1:a[1], st2:a[2], st3:a[3], st4:b[0], st5:b[1], st6:b[2]}; };
const four = (a, b, c, d) => ({c0:a, c1:b, c2:c, c3:d});
const L = {};

/* ---- B Brandbook: cream paper, red band at the right edge ---- */
L.b = {
  cover:{ph:R(0,330,742,793,'bw'), logo:R(40,38,0,0), kick:R(40,128,640,16), name:R(40,148,660,110), chips:R(40,266,660,40), hl:R(48,925,660,50), sub:R(48,980,660,22)},
  why:{name:R(40,98,660,92), about:R(40,200,660,118), sh1:R(40,330,660,22), facts:R(40,358,660,84,'row'), sh2:R(40,458,660,22), s0:R(40,488,660,84), s1:R(40,580,660,84), s2:R(40,672,660,84), s3:R(40,764,660,84), cta:R(40,868,660,180), qr:R(560,886,124,124), web:R(60,1006,300,24)},
  soc:{kick:R(40,96,420,16), name:R(40,114,660,92), about:R(40,218,660,80), hero:R(40,312,660,440,'cutbr'), tag:R(40,704,340,92), tagt:R(58,712,300,48), tagp:R(58,764,300,22), ...stats(40,812,660,106,930,106)},
  soc4:{hero:R(40,312,660,560,'cutbr'), tag:R(40,824,340,92), tagt:R(58,832,300,48), tagp:R(58,884,300,22), ...Object.fromEntries(row(4,40,934,660,112,8).map((r,i)=>['st'+i,r]))},
  mp:{kick:R(40,96,420,16), name:R(40,114,660,92), fp:R(40,222,660,844)},
  am:{kick:R(40,96,420,16), name:R(40,114,660,92), l0:R(40,226,414,240), p0:R(466,226,246,240,'cutbr'), p1:R(40,478,246,240), l1:R(298,478,414,240), lc:R(40,730,414,326), pc:R(466,730,246,326)},
  lay:{kick:R(40,96,380,16), x:R(40,112,320,100), c0:R(430,112,138,78), c1:R(574,112,138,78), fp:R(40,214,660,850)},
  det:{kick:R(40,96,500,16), name:R(40,114,660,92), ...four(R(40,222,156,84),R(208,222,156,84),R(376,222,156,84),R(544,222,168,84)), ttlA:R(40,326,400,22), tiles:R(40,356,424,240), ttlK:R(486,326,226,22), kh:R(486,356,226,240), ph0:R(40,622,212,434), ph1:R(264,622,212,434), ph2:R(488,622,224,434)},
  nb:{kick:R(40,96,420,16), name:R(40,114,660,92), n0:R(40,226,324,402), n1:R(376,226,336,402), n2:R(40,644,324,412), n3:R(376,644,336,412)},
  ty:{logo:R(40,38,0,0), kick:R(40,98,420,16), name:R(40,116,660,104), ph:R(40,232,660,320,'cutbr'), svc:R(40,578,660,114), sh3:R(40,714,660,22), wy:R(40,744,660,188), sub:R(40,958,660,56)},
  bk:{logo:R(40,420,0,0), waves:R(0,0,742,1123), gp:R(40,1030,0,0), as:R(204,1030,0,0), qr:R(560,950,150,150), site:R(40,500,660,24), appt:R(40,540,500,60), ct:R(40,650,500,150)}
};

/* ---- C Minimal: grey paper, B&W photos, red offset blocks, thin outlines ---- */
L.c = {
  cover:{ph:R(40,300,714,620,'bw'), logo:R(40,40,0,0), kick:R(40,112,640,16), name:R(40,132,714,140), hl:R(40,956,714,60), sub:R(40,1020,714,24), chips:R(40,1056,714,38)},
  why:{name:R(40,98,714,92), about:R(40,200,714,112), sh1:R(40,326,714,22), facts:R(40,354,714,84,'row'), sh2:R(40,452,714,22), s0:R(40,482,350,160), s1:R(404,482,350,160), s2:R(40,652,350,160), s3:R(404,652,350,160), cta:R(40,832,714,200), qr:R(616,860,124,124), web:R(60,990,300,24)},
  soc:{kick:R(40,92,420,16), name:R(40,110,714,72), hero:R(40,198,466,610), tag:R(530,198,224,128), tagt:R(544,210,196,70), tagp:R(544,286,196,24), about:R(530,344,224,464), ...stats(40,846,714,96,958,96)},
  soc4:{hero:R(40,198,466,690), about:R(530,344,224,544), ...Object.fromEntries(row(4,40,930,714,120,10).map((r,i)=>['st'+i,r]))},
  mp:{kick:R(40,92,420,16), name:R(40,110,714,92), fp:R(40,218,714,846)},
  am:{kick:R(40,92,420,16), name:R(40,110,714,92), l0:R(40,218,350,244), p0:R(404,218,350,244), p1:R(40,476,350,244), l1:R(404,476,350,244), lc:R(40,734,350,322), pc:R(404,734,350,322)},
  lay:{kick:R(40,92,380,16), x:R(40,108,320,100), c0:R(410,110,164,78), c1:R(588,110,166,78), fp:R(40,210,714,854)},
  det:{kick:R(40,92,500,16), name:R(40,110,714,92), ...four(...row(4,40,220,714,84,10)), ttlA:R(40,326,400,22), tiles:R(40,356,440,244), ttlK:R(500,326,254,22), kh:R(500,356,254,244), ph0:R(40,626,230,430), ph1:R(282,626,230,430), ph2:R(524,626,230,430)},
  nb:{kick:R(40,92,420,16), name:R(40,110,714,92), n0:R(40,218,351,420), n1:R(403,218,351,420), n2:R(40,652,351,404), n3:R(403,652,351,404)},
  ty:{logo:R(40,36,0,0), kick:R(40,96,420,16), name:R(40,112,714,112), ph:R(40,244,700,316), svc:R(40,598,714,114), sh3:R(40,734,714,22), wy:R(40,764,714,184), sub:R(40,970,714,50)},
  bk:{logo:R(40,430,0,0), gp:R(40,1030,0,0), as:R(204,1030,0,0), qr:R(604,950,150,150), site:R(40,510,714,24), appt:R(40,550,600,60), ct:R(40,660,500,150)}
};

/* ---- D Atelier: warm paper, charcoal panels, serif display, big outlined page number ---- */
L.d = {
  cover:{ph:R(0,0,794,600,'col'), logo:R(40,40,0,0), kick:R(48,642,500,16), name:R(48,666,540,150), hl:R(48,830,560,46), sub:R(48,884,560,24), chips:R(48,936,700,38), site:R(48,1066,500,16), art:R(548,650,200,0)},
  why:{name:R(40,98,520,100), about:R(40,214,392,200), sh1:R(40,430,392,22), facts:R(40,458,392,336), sh2:R(454,214,300,22), s0:R(454,244,300,130), s1:R(454,384,300,130), s2:R(454,524,300,130), s3:R(454,664,300,130), cta:R(40,818,714,230), qr:R(610,842,124,124), web:R(70,1000,300,24)},
  soc:{hero:R(0,90,794,430,'col'), kick:R(64,440,380,16), name:R(64,460,392,100), tag:R(40,426,440,214), tagt:R(64,570,392,34), tagp:R(64,608,392,22), about:R(504,540,250,230), ...stats(40,806,714,112,934,112)},
  soc4:{hero:R(0,90,794,560,'col'), tag:R(40,556,440,214), kick:R(64,574,380,16), name:R(64,596,392,100), tagt:R(64,702,392,34), tagp:R(64,740,392,22), about:R(504,672,250,140), ...Object.fromEntries(row(4,40,836,714,190,10).map((r,i)=>['st'+i,r]))},
  mp:{kick:R(40,98,420,16), name:R(40,116,520,92), fp:R(40,222,714,840)},
  am:{kick:R(40,98,420,16), name:R(40,116,520,76), p0:R(40,206,300,290,'col'), l0:R(352,206,402,290), l1:R(40,508,402,290), p1:R(454,508,300,290,'col'), lc:R(40,810,402,246), pc:R(454,810,300,246,'col')},
  lay:{kick:R(40,92,380,16), x:R(40,108,340,100), c0:R(440,110,150,78), c1:R(604,110,150,78), fp:R(40,212,714,850)},
  det:{kick:R(40,98,500,16), name:R(40,116,520,76), ...four(...row(4,40,206,714,84,10)), ttlA:R(40,312,400,22), tiles:R(40,342,440,246), ttlK:R(500,312,254,22), kh:R(500,342,254,246), ph0:R(40,614,230,442,'col'), ph1:R(282,614,230,442,'col'), ph2:R(524,614,230,442,'col')},
  nb:{kick:R(40,98,420,16), name:R(40,116,520,76), n0:R(40,206,351,424), n1:R(403,206,351,424), n2:R(40,644,351,412), n3:R(403,644,351,412)},
  ty:{ph:R(0,0,794,420,'col'), logo:R(40,40,0,0), kick:R(48,452,420,16), name:R(48,472,714,104), svc:R(40,596,714,128), sh3:R(48,742,706,22), wy:R(40,772,714,188), sub:R(48,982,714,50)},
  bk:{logo:R(40,420,0,0), waves:R(0,0,794,1123), gp:R(40,1030,0,0), as:R(204,1030,0,0), qr:R(604,950,150,150), site:R(40,500,714,24), appt:R(40,540,600,60), ct:R(40,650,500,150)}
};

/* ---- E Profile: white, red diagonals, dark panels, hexagon badges ---- */
L.e = {
  cover:{ph:R(0,0,794,640,'diagr'), logo:R(40,40,0,0), kick:R(48,712,500,16), name:R(48,736,640,130), hl:R(48,884,640,54), sub:R(48,942,640,24), chips:R(48,988,700,38), site:R(48,1070,500,16)},
  why:{name:R(40,98,640,92), about:R(40,200,714,150), sh1:R(40,364,714,22), facts:R(40,392,714,92,'row'), sh2:R(40,498,714,22), s0:R(40,526,350,134), s1:R(404,526,350,134), s2:R(40,670,350,134), s3:R(404,670,350,134), cta:R(40,826,714,222), qr:R(610,850,124,124), web:R(70,996,300,24)},
  soc:{hero:R(0,56,794,436,'diagr'), tag:R(40,396,380,112), tagt:R(60,408,330,60), tagp:R(60,474,330,22), kick:R(40,516,420,16), name:R(40,534,714,72), about:R(40,616,714,120), ...stats(40,782,714,112,914,112)},
  soc4:{hero:R(0,56,794,480,'diagr'), tag:R(40,440,380,112), tagt:R(60,452,330,60), tagp:R(60,518,330,22), kick:R(40,570,420,16), name:R(40,588,714,72), about:R(40,670,714,130), ...Object.fromEntries(row(4,40,906,714,130,10).map((r,i)=>['st'+i,r]))},
  mp:{kick:R(40,98,420,16), name:R(40,116,640,92), fp:R(40,222,714,838)},
  am:{kick:R(40,98,420,16), name:R(40,116,640,76), p0:R(40,204,330,256,'diagr'), l0:R(386,204,368,256), l1:R(40,476,368,256), p1:R(424,476,330,256,'diagl'), lc:R(40,748,368,308), pc:R(424,748,330,308,'diagr')},
  lay:{kick:R(40,98,380,16), x:R(40,114,340,100), c0:R(420,116,164,78), c1:R(596,116,158,78), fp:R(40,216,714,846)},
  det:{kick:R(40,98,500,16), name:R(40,116,640,76), ...four(...row(4,40,206,714,84,10)), ttlA:R(40,314,400,22), tiles:R(40,344,440,244), ttlK:R(500,314,254,22), kh:R(500,344,254,244), ph0:R(40,616,230,440,'diagr'), ph1:R(282,616,230,440,'chev'), ph2:R(524,616,230,440,'diagl')},
  nb:{kick:R(40,98,420,16), name:R(40,116,640,76), n0:R(40,206,351,424), n1:R(403,206,351,424), n2:R(40,644,351,412), n3:R(403,644,351,412)},
  ty:{ph:R(0,0,794,410,'diagr'), logo:R(40,40,0,0), kick:R(48,452,420,16), name:R(48,472,714,104), svc:R(40,596,714,128), sh3:R(48,742,706,22), wy:R(40,772,714,188), sub:R(48,982,714,50)},
  bk:{logo:R(40,420,0,0), gp:R(40,1030,0,0), as:R(204,1030,0,0), qr:R(604,950,150,150), site:R(40,500,714,24), appt:R(40,540,600,60), ct:R(40,650,500,150)}
};

/* ---- F Column: red column, beige panels, condensed caps, B&W photos ---- */
L.f = {
  cover:{ph:R(96,0,698,690,'bw'), logo:R(14,36,0,0,'w'), kick:R(130,730,500,16), name:R(130,752,640,160), hl:R(130,930,640,46), sub:R(130,980,640,24), chips:R(130,1034,640,40), site:R(130,1090,500,16)},
  why:{name:R(130,98,624,100), about:R(130,206,624,112), sh1:R(130,330,624,22), facts:R(130,358,624,84,'row'), sh2:R(130,458,624,22), s0:R(130,488,624,84), s1:R(130,580,624,84), s2:R(130,672,624,84), s3:R(130,764,624,84), cta:R(130,868,624,180), qr:R(616,886,124,124), web:R(150,1006,300,24)},
  soc:{hero:R(130,90,624,380,'bw'), kick:R(130,486,420,16), name:R(130,504,624,86), about:R(130,600,376,120), tag:R(524,600,230,120), tagt:R(538,610,202,64), tagp:R(538,680,202,24), ...stats(130,742,624,148,904,148)},
  soc4:{hero:R(130,90,624,470,'bw'), kick:R(130,576,420,16), name:R(130,594,624,86), about:R(130,690,376,130), tag:R(524,690,230,130), tagt:R(538,700,202,70), tagp:R(538,776,202,24), ...Object.fromEntries(row(4,130,880,624,170,8).map((r,i)=>['st'+i,r]))},
  mp:{kick:R(130,98,420,16), name:R(130,116,624,92), fp:R(130,222,624,838)},
  am:{kick:R(130,98,420,16), name:R(130,116,624,76), l0:R(130,208,300,256), p0:R(442,208,312,256), p1:R(130,476,312,256), l1:R(454,476,300,256), lc:R(130,744,300,312), pc:R(442,744,312,312)},
  lay:{kick:R(130,98,380,16), x:R(130,114,320,110), c0:R(440,116,150,80), c1:R(604,116,150,80), fp:R(130,216,624,846)},
  det:{kick:R(130,98,500,16), name:R(130,116,624,76), ...four(...row(4,130,206,624,84,8)), ttlA:R(130,312,400,22), tiles:R(130,342,372,248), ttlK:R(518,312,236,22), kh:R(518,342,236,248), ph0:R(130,616,200,440), ph1:R(342,616,200,440), ph2:R(554,616,200,440)},
  nb:{kick:R(130,98,420,16), name:R(130,116,624,76), n0:R(130,206,306,424), n1:R(448,206,306,424), n2:R(130,644,306,412), n3:R(448,644,306,412)},
  ty:{ph:R(96,0,698,380,'bw'), logo:R(14,36,0,0,'w'), kick:R(130,404,420,16), name:R(130,424,624,108), svc:R(130,552,624,114), sh3:R(130,686,624,22), wy:R(130,716,624,188), sub:R(130,930,624,50)},
  bk:{logo:R(130,420,0,0), gp:R(130,1030,0,0), as:R(294,1030,0,0), qr:R(604,950,150,150), site:R(130,500,624,24), appt:R(130,540,600,60), ct:R(130,650,500,150)}
};

/* amenity photo 2 and 3 share the second photo block */
for (const v of 'bcdef') { const T = L[v].am, r = T.p1; if (r && !T.p2) { const g = v === 'c' ? 26 : 8, h1 = Math.round((r[3] - g) / 2);
  T.p1 = [r[0], r[1], r[2], h1, r[4]]; T.p2 = [r[0], r[1] + h1 + g, r[2], r[3] - h1 - g, r[4]]; } }

/* ---------- text-fit rules: part -> "min size" + flags (autofit.js shrinks inside the fixed box) ---------- */
const FIT = {kick:'7 one', name:'18', hl:'16 one', sub:'10 one', about:'10', tagt:'12', tagp:'9 one', l0:'9 li', l1:'9 li', lc:'9 .ct', facts:'10', cta:'', web:'8 one', site:'7 one', appt:'10', ttlA:'9 one', ttlK:'9 one', sh1:'9 one', sh2:'9 one', sh3:'9 one', sub:'10 one'};
const PHOTO = /^(ph|hero|p0|p1|p2|pc|ph0|ph1|ph2)$/;

/* ---------- shared bits ---------- */
const im = (src, label) => src ? `<img src="${esc(src)}">` : `<div class="ph">[ ${esc(label)} ]</div>`;
const pi = (src, label) => `<div class="n-pi">${im(src, label)}</div>`;

/* floor plans and maps: portrait sheet that hugs the picture; landscape pictures are turned 90 degrees */
function fpBox(src, reg, o, slot, label, extra) {
  const [x, y, w, h] = reg, cls = 'fpbox ' + (extra || '');
  if (!src) return `<div class="${cls}" style="left:${x}px;top:${y}px;width:${w}px;height:${h}px"><div class="ph">[ ${esc(label)} ]</div></div>`;
  const d = o.dims && o.dims[src], ov = o.rot && o.rot[slot];
  const rot = (ov === true || ov === false) ? ov : !!(d && d.w > d.h * 1.08);
  const ar = d ? (rot ? d.h / d.w : d.w / d.h) : w / h;
  let bw = Math.min(w, h * ar), bh = bw / ar; if (bh > h) { bh = h; bw = bh * ar; }
  bw = Math.round(bw); bh = Math.round(bh);
  const bx = Math.round(x + (w - bw) / 2), by = Math.round(y + (h - bh) / 2);
  const inner = rot
    ? `<img style="position:absolute;left:50%;top:50%;width:${bh}px;height:${bw}px;max-width:none;transform:translate(-50%,-50%) rotate(90deg);object-fit:contain" src="${esc(src)}">`
    : `<img style="width:100%;height:100%;object-fit:contain" src="${esc(src)}">`;
  return `<div class="${cls}" style="left:${bx}px;top:${by}px;width:${bw}px;height:${bh}px">${inner}</div>`;
}

function place(v, key, parts, o, T) {
  T = T || L[v][key]; let out = '';
  for (const name in parts) {
    const r = T[name]; if (!r) continue;
    const [x, y, w, h, c] = r;
    if (name === 'fp') { out += parts.fp(r); continue; }
    const f = FIT[name] ? FIT[name].split(' ') : null;
    const fit = f ? ` data-fit data-min="${f[0]}"${f[1] && f[1] !== 'one' ? ` data-trim="${f.slice(1).join(' ')}"` : ''}` : '';
    const one = f && f.includes('one') ? ' one' : '';
    const sz = (w ? `width:${w}px;` : '') + (h ? `height:${h}px;` : '');
    out += `<div class="p n-${name}${PHOTO.test(name) ? ' n-photo' : ''}${one} ${c}"${fit} style="left:${x}px;top:${y}px;${sz}">${parts[name]}</div>`;
  }
  return out;
}

/* similar societies: 1 card centred, 2 side by side centred, 3 = two on top + one centred below, 4 = the 2x2 grid */
function nbLayout(T, k) {
  const [a, b, c] = [T.n0, T.n1, T.n2]; if (!a || !b || !c || k >= 4) return T;
  const X0 = a[0], X1 = b[0] + b[2], Y0 = a[1], Y1 = c[1] + c[3], w = a[2], h = Math.max(a[3], c[3]);
  const cx = Math.round((X0 + X1 - w) / 2), cy = Math.round((Y0 + Y1 - h) / 2), R = Object.assign({}, T);
  if (k === 1) R.n0 = [cx, cy, w, h, a[4]];
  if (k === 2) { R.n0 = [a[0], cy, a[2], h, a[4]]; R.n1 = [b[0], cy, b[2], h, b[4]]; }
  if (k === 3) R.n2 = [cx, c[1], w, c[3], c[4]];
  return R;
}

const LOGO_DARK_ON = {f:true};
function chrome(v, key, label, num, o) {
  const white = !!LOGO_DARK_ON[v];
  return `<i class="n-d n-d1"></i><i class="n-d n-d2"></i><i class="n-d n-d3"></i><div class="n-bignum">${num}</div>
<div class="n-vl"><span>${esc(label)}</span><b>${num}</b></div>
<img class="n-logo" src="${white ? A + 'nobroker-logo-white.svg' : A + 'nobroker-logo.svg'}">
<div class="n-pt">${esc(label)}<b>${num}</b></div>
<div class="n-ft">NoBroker \u00b7 ${esc(o.siteName || '')} \u00b7 ${esc(o.web || '')}</div>`;
}
const wrap = (v, key, inner, o, label, num, hdr) => `<section class="page n v-${v} p-${key}" data-key="${key.split(' ')[0]}" data-v="${v}">${hdr === false ? `<i class="n-d n-d1"></i><i class="n-d n-d2"></i><i class="n-d n-d3"></i><div class="n-vl"><span>${esc(label)}</span><b>${num}</b></div>` : chrome(v, key, label, num, o)}${inner}</section>`;

/* ---------- parts: one builder per page type, shared by designs b..f ---------- */
function ptsCover(x, o, v) {
  const s = x.s, C = o.C, white = (L[v].cover.logo[4] === 'w');
  return {
    ph: pi(s.cover_image, 'cover photo'),
    logo: `<img src="${A}${white || ['d','e'].includes(v) ? 'nobroker-logo-white.svg' : 'nobroker-logo.svg'}" style="height:26px">`,
    kick: `Resale homes \u00b7 ${esc(s.locality)}`, name: esc(s.name),
    hl: esc(C.cover_headline.replace(/\./g, '')), sub: esc(C.cover_sub),
    chips: `<span class="r">${esc(x.cover_bhk)}</span>${x.from_price ? `<span>From ${esc(x.from_price)}</span>` : ''}<span>0% brokerage</span>`,
    site: esc(C.tagline.toUpperCase()), art: `<img src="${SG}building_white.png" style="width:100%">`
  };
}
function ptsWhy(x, o) {
  const C = o.C, p = {
    name: `Why NoBroker?<br><em>About us</em>`,
    about: C.about_us.map(t => `<p>${esc(t)}</p>`).join(''),
    cta: `<b>No broker. No brokerage. <em>Just home.</em></b><span>Talk to the owner directly, see the home, close the deal.</span>`,
    qr: `<img src="${x.qr}">`, web: `<img src="${SG}globe.png" style="height:18px;width:18px;margin-right:8px">${esc(C.web)}`,
    facts: C.stats.map(([v, l]) => `<div><b class="one" data-fit data-min="14">${esc(v)}</b><span>${esc(l)}</span></div>`).join(''),
    sh1: esc(C.stats_title), sh2: esc(C.steps_title)
  };
  const ill = ['step1_shortlist', 'step2_visit', 'step3_meet', 'step4_close'];
  C.steps.forEach((t, i) => { p['s' + i] = `<span class="n-no">${i + 1}</span><img class="n-ill" src="${SG}${ill[i]}.png"><div class="n-sb" data-fit data-min="8"><b>${esc(t.title)}</b><span>${esc(t.text)}</span></div>`; });
  return p;
}
function ptsSoc(x) {
  const s = x.s, p = {hero: pi(s.hero_image, 'society photo'), tag: '',
    kick: `Resale homes \u00b7 ${esc(s.locality)}`, name: esc(s.name), about: esc(s.about_society),
    tagt: esc(s.tagline || 'Resale homes'), tagp: x.from_price ? `Starting from ${esc(x.from_price)}` : ''};
  x.highlights.forEach(([v, l], i) => { p['st' + i] = `<b class="one" data-fit data-min="18">${esc(v)}</b><span data-fit data-min="9">${esc(l)}</span>`; });
  return p;
}
function ptsMp(x, o) {
  return {kick: 'Where it all fits in', name: 'Masterplan &amp;<br>connectivity',
    fp: r => fpBox(x.s.site_plan_image, r, o, 'masterplan', 'masterplan / map with connectivity', 'n-fpb')};
}
function ptsAm(x) {
  const cats = x.amenities, ul = n => `<ul>${n.map(a => `<li>${esc(a)}</li>`).join('')}</ul>`;
  return {kick: 'Ways to spend', name: 'Lifestyle &amp;<br>amenities',
    l0: cats[0] ? `<h3>${esc(cats[0][0])}</h3>${ul(cats[0][1])}` : '',
    l1: (cats[1] ? `<h3>${esc(cats[1][0])}</h3>${ul(cats[1][1])}` : '') + cats.slice(2).map(([k, vv]) => `<h3 class="sub">${esc(k)}</h3>${ul(vv)}`).join(''),
    lc: `<h3>Connectivity</h3>${x.close_by.map(v => `<div class="ct"><span>${esc(v.name)}</span><b>${esc(v.time)}</b></div>`).join('')}`,
    p0: pi(x.amen_slots[0].image, 'amenity photo 1'), p1: pi(x.amen_slots[1].image, 'amenity photo 2'),
    p2: pi(x.amen_slots[2].image, 'amenity photo 3'), pc: pi(x.s.connectivity_image, 'connectivity photo')};
}
function ptsLay(x, o, fp) {
  return {kick: `${esc(fp.type)} layout`, x: `${esc(fp.bhk || 'X')}<em>BHK</em>`,
    c0: `<b class="one" data-fit data-min="11">${esc(fp.area_label)}</b><span>sq ft</span>`,
    c1: `<b class="one" data-fit data-min="11">${esc(fp.pmin.replace('\u20b9', ''))}</b><span>starting price</span>`,
    fp: r => fpBox(fp.plan_image, r, o, fp.slug + '_layout', fp.type + ' floor plan', 'n-fpb')};
}
function ptsDet(x, o, fp) {
  const bu = fp.builtup ? fp.builtup + ' sq ft' : '\u2013', ch = (v, l, c) => `<b class="one" data-fit data-min="12">${esc(v)}</b><span>${l}</span>`;
  const kh = [['building', 'Configuration', fp.type], ['stack-2', 'Carpet Area', fp.carpet + ' sq ft'], ['stack', 'Builtup Area', bu], ['compass', 'Facing', fp.top_facing], ['building-skyscraper', 'Floors', fp.floors_text], ['parking', 'Parking', fp.parking_text]];
  const p = {kick: `${esc(fp.type)} \u00b7 what you get`, name: 'Lifestyle &amp;<br>amenities',
    c0: ch(fp.type, 'Configuration'), c1: ch(fp.avg_price, 'Request price'), c2: ch(fp.carpet + ' sq ft', 'Carpet area'), c3: ch(bu, 'Built-up area'),
    ttlA: 'Lifestyle &amp; Amenities', ttlK: 'Key Highlights',
    tiles: x.amen_icons.map(([n, svg]) => `<div class="n-tile">${svg}<span class="n-tn" data-fit data-min="8">${esc(n)}</span></div>`).join(''),
    kh: kh.map(([i, l, v]) => `<div>${o.icon(i, 'currentColor')}<span>${l}</span><b class="one" data-fit data-min="9">${esc(v)}</b></div>`).join('')};
  fp.photos.forEach((ph, i) => { p['ph' + i] = pi(ph, `${fp.type} photo ${i + 1}`); });
  return p;
}
function ptsNb(x) {
  const p = {kick: 'Also worth a visit', name: 'Similar<br>societies'};
  x.nearby.slice(0, 4).forEach((n, i) => {
    p['n' + i] = `<div class="n-ci">${im(n.image, 'society photo')}<i>0% brokerage</i></div><div class="n-cb"><h3 class="one" data-fit data-min="13">${esc(n.name)}</h3><div class="l one" data-fit data-min="8">${esc(n.locality || 'Location')}</div><div class="pr">${n.rows.slice(0, 3).map(r => `<div><b class="one" data-fit data-min="11">${esc(r.price.replace(/ /g, '\u00a0'))}</b><span>${r.bhk} BHK</span></div>`).join('')}</div></div>`;
  });
  return p;
}
const ptsTy = (x, o, v) => {
  const C = o.C, white = ['d', 'e'].includes(v) || (L[v].ty.logo && L[v].ty.logo[4] === 'w');
  return {ph: pi(x.s.back_image || x.s.cover_image, 'thank-you photo'),
    logo: `<img src="${A}${white ? 'nobroker-logo-white.svg' : 'nobroker-logo.svg'}" style="height:26px">`,
    kick: 'Thank you for reading', name: 'Thank you.',
    svc: C.ty_services.map(sv => `<div class="sv"><i class="bd">${esc(sv.badge)}</i><div class="ico"><img src="${NBI}${sv.icon}"></div><span class="nm" data-fit data-min="9">${esc(sv.name)}</span></div>`).join(''),
    sh3: esc(C.ty_why_title),
    wy: C.ty_why.map(w => `<div class="wyi"><div class="ico"><img src="${NBI}${w.icon}"></div><h4 class="one" data-fit data-min="11">${esc(w.title)}</h4><p data-fit data-min="9">${esc(w.text)}</p></div>`).join(''),
    sub: esc(C.closing)};
};
const ptsBk = (x, o, v) => {
  const white = v !== 'f';
  return {logo: `<img src="${A}${white ? 'nobroker-logo-white.svg' : 'nobroker-logo.svg'}" style="height:60px">`, waves: `<img src="${SG}back_waves.png">`,
    gp: `<img src="${SG}google_play.png" style="height:42px">`, as: `<img src="${SG}app_store.png" style="height:42px">`,
    qr: `<img src="${x.qr}">`, ct: `<h4>${esc(o.C.contact.title)}</h4>${o.C.contact.rows.map(r => `<div><span>${esc(r.label)}</span><b>${esc(r.value)}</b></div>`).join('')}`, site: esc(o.C.tagline), appt: 'Find a new home on the go.<br>Download the NoBroker app.'};
};

/* ---------- Signature (a): the team's Canva template, positions as designed ---------- */
let WEB = 'www.nobroker.in';
const deco = () => `<div class="ring"></div><div class="disc"></div><div class="bar"><span class="bw"><img src="${SG}globe.png">${esc(WEB)}</span></div>`;
const imA = (src, label, fit) => src ? `<img class="${fit ? 'fit' : 'cov'}" src="${esc(src)}">` : `<div class="ph">[ ${esc(label)} ]</div>`;
const headA = (t, n) => `<img class="logo" src="${A}nobroker-logo.svg"><div class="pt"><span class="one" data-fit data-min="7">${esc(t)}</span><b>${n}</b></div>`;
const A_PAGES = {
  cover(x, o) { const s = x.s, c = o.C; return `<section class="page cover" data-key="cover" data-v="a"><div class="photo duo">${imA(s.cover_image, 'cover photo')}</div><div class="top"></div>
<img class="logo" src="${A}nobroker-logo-white.svg"><img class="bigicon" src="${SG}nobroker-icon.svg">
<div class="kick one" data-fit data-min="7">Resale homes \u00b7 ${esc(s.locality)}</div><div class="name" data-fit data-min="20">${esc(s.name)}</div>
<img class="art" src="${SG}building_white.png">
<div class="tag"><b class="one" data-fit data-min="20">${esc(c.cover_headline.replace(/\./g, ''))}</b><span class="one" data-fit data-min="10">${esc(c.cover_sub)}</span></div>
<div class="chips"><span class="r">${esc(x.cover_bhk)}</span>${x.from_price ? `<span>From ${esc(x.from_price)}</span>` : ''}<span>0% brokerage</span></div>
<div class="site">${esc(c.tagline.toUpperCase())}</div></section>`; },
  why(x, o, n) { const c = o.C, cx = [68, 236, 400, 564], cy = [638, 623, 635, 623], nx = [123, 289, 450, 612], ny = [735, 695, 735, 696];
    return `<section class="page why" data-key="why" data-v="a">${deco()}<img class="logo" src="${A}nobroker-logo.svg"><div class="pt"><span class="one">${esc(c.tagline)}</span><b>${n}</b></div>
<div class="band"><h1>WHY NOBROKER?<br><span>ABOUT US</span></h1><div class="ptxt" data-fit data-min="12">${c.about_us.map(p => `<p>${esc(p)}</p>`).join('')}</div></div>
<img class="wave" src="${SG}wave_line.png" style="top:641.5px;height:auto">
${c.steps.map((t, i) => { const cx = [132.3, 308.8, 485.3, 661.8][i], wy = [767.6, 772.3, 771.7, 766.2][i], ill = ['step1_shortlist', 'step2_visit', 'step3_meet', 'step4_close'][i];
  return `<div class="card" style="left:${(cx - 78).toFixed(1)}px;top:612px" data-fit data-min="8"><b>${esc(t.title)}</b>${esc(t.text)}</div><i class="cp" style="left:${(cx - 8).toFixed(1)}px;top:704px"></i><i class="stem" style="left:${(cx - 1).toFixed(1)}px;top:712px;height:${(wy - 22 - 712).toFixed(1)}px"></i><div class="num" style="left:${(cx - 22).toFixed(1)}px;top:${(wy - 22).toFixed(1)}px">${i + 1}</div><div class="ill" style="left:${(cx - 52).toFixed(1)}px;top:${(wy + 25).toFixed(1)}px;width:104px;height:76px"><img class="fit" src="${SG}${ill}.png"></div>`; }).join('')}
<div class="cta"><b>No broker. No brokerage. <em>Just home</em>.</b><span>Talk to the owner directly, see the home, close the deal.</span></div>
<div class="lh" style="top:366px"><i class="ln"></i><i class="dt"></i><h3>${esc(c.stats_title)}</h3><i class="dt"></i><i class="ln"></i></div>
<div class="lh" style="top:556px"><i class="ln"></i><i class="dt"></i><h3>${esc(c.steps_title)}</h3><i class="dt"></i><i class="ln"></i></div>
${c.stats.map(([v, l], i) => `<div class="dstat" style="left:${(46.7 + 235.3 * i).toFixed(1)}px"><div class="c"><b class="one" data-fit data-min="12">${esc(v)}</b></div><span class="one" data-fit data-min="10">${esc(l)}</span></div>`).join('')}
<div class="qr"><img class="fit" src="${x.qr}"></div></section>`; },
  soc(x, o, n) { const s = x.s, sx = [27, 219, 411, 587, 123, 315, 507], sy = [860, 860, 860, 860, 965, 965, 965];
    const few = x.highlights.length <= 4, cell = 706 / (x.highlights.length || 1);
    return `<section class="page soc${few ? ' few' : ''}" data-key="soc" data-v="a">${deco()}${headA('The society', n)}
<div class="kick one sk" data-fit data-min="7">Resale homes \u00b7 ${esc(s.locality)}</div><div class="title sn" data-fit data-min="18">${esc(s.name)}</div>
<div class="rule"></div><div class="about" data-fit data-min="10">${esc(s.about_society)}</div>
<div class="hero">${imA(s.hero_image, 'society photo')}</div>
<div class="tl"><b data-fit data-min="13">${esc(s.tagline || 'Resale homes')}</b>${x.from_price ? `<span class="one" data-fit data-min="10">Starting from ${esc(x.from_price)}</span>` : ''}</div>
${x.highlights.map(([v, l], i) => few ? `<div class="st big${i ? ' dv' : ''}" style="left:${(44 + cell * i + 6).toFixed(1)}px;width:${(cell - 12).toFixed(1)}px"><b class="one" data-fit data-min="20">${esc(v)}</b><span data-fit data-min="10">${esc(l)}</span></div>` : `<div class="st" style="left:${sx[i]}px;top:${sy[i]}px"><b class="one" data-fit data-min="20">${esc(v)}</b><span data-fit data-min="10">${esc(l)}</span></div>`).join('')}</section>`; },
  mp(x, o, n) { return `<section class="page mp" data-key="mp" data-v="a">${deco()}${headA('Masterplan', n)}<div class="ttl"><div class="kick">Where it all fits in</div><div class="title">Masterplan &amp;<br>connectivity</div></div>
${fpBox(x.s.site_plan_image, [40, 240, 714, 826], o, 'masterplan', 'masterplan / map with connectivity', 'fpa')}</section>`; },
  am(x, o, n) { const cats = x.amenities, ul = c => `<ul>${c.map(a => `<li>${esc(a)}</li>`).join('')}</ul>`;
    return `<section class="page am" data-key="am" data-v="a">${deco()}${headA('Amenities', n)}<div class="ttl"><div class="kick">Ways to spend</div><div class="title">Lifestyle &amp;<br>amenities</div></div>
<div class="row" style="left:50px;top:271px;width:603px;height:238px;border-radius:0 8px 8px 0"></div>
<div class="slot" style="left:50px;top:271px;width:193px;height:238px;border-radius:0 0 95px 0">${imA(x.amen_slots[0].image, 'amenity photo 1')}</div>
<div class="list" style="left:258px;top:283px;width:292px;height:214px" data-fit data-min="9" data-trim="li">${cats[0] ? `<h3>${esc(cats[0][0])}</h3>${ul(cats[0][1])}` : ''}</div>
<div class="slot" style="left:557px;top:296px;width:192px;height:192px;border-radius:50%">${imA(x.amen_slots[1].image, 'amenity photo 2')}</div>
<div class="row" style="left:51px;top:546px;width:698px;height:237px;border-radius:8px 0 0 8px"></div>
<div class="list" style="left:76px;top:558px;width:392px;height:213px" data-fit data-min="9" data-trim="li">${cats[1] ? `<h3>${esc(cats[1][0])}</h3>${ul(cats[1][1])}` : ''}${cats.slice(2).map(([k, v]) => `<h3 class="sub">${esc(k)}</h3>${ul(v)}`).join('')}</div>
<div class="slot" style="left:484px;top:546px;width:265px;height:237px;border-radius:0 0 0 95px">${imA(x.amen_slots[2].image, 'amenity photo 3')}</div>
<div class="row" style="left:50px;top:816px;width:699px;height:237px;border-radius:0 8px 8px 0"></div>
<div class="slot" style="left:50px;top:816px;width:257px;height:237px;border-radius:0 0 95px 0">${imA(x.s.connectivity_image, 'connectivity photo')}</div>
<div class="list" style="left:326px;top:828px;width:400px;height:213px" data-fit data-min="9" data-trim=".ct"><h3>Connectivity</h3>${x.close_by.map(v => `<div class="ct"><span>${esc(v.name)}</span><b>${esc(v.time)}</b></div>`).join('')}</div></section>`; },
  lay(x, o, n, fp) { return `<section class="page lay" data-key="lay" data-v="a">${deco()}${headA(fp.type + ' layout', n)}<div class="x">${esc(fp.bhk || 'X')}<em>BHK</em></div>
<div class="chip" style="left:487px;width:135px;background:#F2F4F7"><b class="one" data-fit data-min="12">${esc(fp.area_label)}</b><span>sqft</span></div>
<div class="chip" style="left:637px;width:112px;background:var(--red);color:#fff;text-align:right"><b class="one" data-fit data-min="12">${esc(fp.pmin.replace('\u20b9', ''))}</b><span>starting price</span></div>
${fpBox(fp.plan_image, [40, 226, 714, 840], o, fp.slug + '_layout', fp.type + ' floor plan', 'fpa')}</section>`; },
  det(x, o, n, fp) { const s = x.s, d = v => (v === undefined || v === null || v === '' ? '–' : v), has = v => v && v !== '–';
    const st2 = [[fp.units_label, 'homes listed'], [fp.avg_price, 'average price'], [fp.carpet, 'sq ft carpet'], [fp.emi, 'EMI per month']];
    return `<section class="page d2 v3" data-key="det" data-v="a">${deco()}${headA(fp.type + ' details', n)}
<div class="kick one sk" data-fit data-min="7">${esc(fp.type)} · what you get</div><div class="title sn" data-fit data-min="18">${esc(fp.type)}<br>homes</div>
<div class="rule"></div><div class="about why3" data-fit data-min="10"><div class="kick">Why buy this home</div>${fp.why.map(w => `<p>${esc(w)}</p>`).join('')}</div>
${st2.map(([v, l], i) => `<div class="st${i ? ' dv' : ''}" style="left:${44 + 177 * i}px"><b class="one" data-fit data-min="18">${esc(d(v))}</b><span class="one" data-fit data-min="10">${l}</span></div>`).join('')}
<div class="row" style="left:50px;top:392px;width:699px;height:232px;border-radius:0 8px 8px 0"></div>
<div class="slot" style="left:50px;top:392px;width:262px;height:232px;border-radius:0 0 95px 0">${imA(fp.photos[0], `${fp.type} photo 1`)}</div>
<div class="list" style="left:336px;top:404px;width:390px;height:208px" data-fit data-min="9" data-trim=".ct"><h3>The home</h3>
<div class="ct"><span>Configuration</span><b>${esc(fp.type)}</b></div><div class="ct"><span>Carpet area</span><b>${esc(d(fp.carpet))} sq ft</b></div>
${fp.builtup ? `<div class="ct"><span>Built-up area</span><b>${esc(fp.builtup)} sq ft</b></div>` : ''}
<div class="ct"><span>Facing</span><b>${esc(d(fp.facing_text))}</b></div><div class="ct"><span>Floors</span><b>${esc(d(fp.floors_text))}</b></div>
<div class="ct"><span>Parking</span><b>${esc(d(fp.parking_text))}</b></div></div>
<div class="row" style="left:51px;top:654px;width:698px;height:232px;border-radius:8px 0 0 8px"></div>
<div class="list" style="left:76px;top:666px;width:392px;height:208px" data-fit data-min="9"><h3>Vastu &amp; layout</h3>
${fp.vastu ? `<p class="vs">${esc(fp.vastu)}</p>` : ''}<div class="ct"><span>Most homes face</span><b>${esc(d(fp.top_facing))}</b></div>
${fp.high_text ? `<div class="ct"><span>Homes on floor 20 and up</span><b>${esc(fp.high_text)}</b></div>` : ''}
${fp.vastu ? '' : '<p class="vs">Ask us for the vastu details of any home: entrance, kitchen and master bedroom placement are listed per home.</p>'}</div>
<div class="slot" style="left:484px;top:654px;width:265px;height:232px;border-radius:0 0 0 95px">${imA(fp.photos[1], `${fp.type} photo 2`)}</div>
<div class="pr"><div class="kick">Price range</div><div class="trk"><i style="width:${fp.avg_pos}%"></i><em style="left:${fp.avg_pos}%"></em></div>
<div class="pl"><span><b>${esc(fp.pmin)}</b>lowest</span><span class="c"><b>${esc(fp.avg_price)}</b>average</span><span class="r"><b>${esc(fp.pmax)}</b>highest</span></div>
<div class="cta"><span>${esc(fp.visit_text)}</span><b>${esc(fp.phone_text)}</b></div></div>
<div class="slot p3">${imA(fp.photos[2], `${fp.type} photo 3`)}</div></section>`; },
  nb(x, o, n) { const g = nbLayout({n0:[55, 264, 314, 367], n1:[421, 264, 314, 367], n2:[55, 668, 314, 367], n3:[421, 668, 314, 367]}, Math.min(x.nearby.length, 4));
    const px = [0, 1, 2, 3].map(i => g['n' + i][0]), py = [0, 1, 2, 3].map(i => g['n' + i][1]);
    return `<section class="page nb" data-key="nb" data-v="a">${deco()}${headA('Similar societies', n)}<div class="ttl"><div class="kick">Also worth a visit</div><div class="title">Similar<br>societies</div></div>
${x.nearby.slice(0, 4).map((nn, i) => `<div class="card" style="left:${px[i]}px;top:${py[i]}px"><div class="im">${imA(nn.image, 'society photo')}</div><h3 class="one" data-fit data-min="13">${esc(nn.name)}</h3><div class="l one" data-fit data-min="8">${esc(nn.locality || 'Location')}</div>
<div class="pr" style="grid-template-columns:repeat(${Math.min(nn.rows.length, 3)},1fr)">${nn.rows.slice(0, 3).map(r => `<div><b class="one" data-fit data-min="12">${esc(r.price.replace(/ /g, '\u00a0'))}</b><span>${r.bhk} BHK pricing</span></div>`).join('')}</div></div>`).join('')}</section>`; },
  ty(x, o, n) { const c = o.C; return `<section class="page ty" data-key="ty" data-v="a">${deco()}${headA('Thank you', n)}<div class="card"><h1>THANK<br>YOU</h1><div class="im duo">${imA(x.s.back_image || x.s.cover_image, 'thank-you photo')}</div></div>
${c.ty_services.map((sv, i) => `<div class="sv" style="left:${(44 + 117.67 * i).toFixed(1)}px"><div class="bd">${esc(sv.badge)}</div><div class="ico"><img src="${NBI}${sv.icon}"></div><div class="nm" data-fit data-min="10">${esc(sv.name)}</div></div>`).join('')}
<div class="lh" style="top:690px"><i class="ln"></i><i class="dt"></i><h3>${esc(c.ty_why_title)}</h3><i class="dt"></i><i class="ln"></i></div>
${c.ty_why.map((w, i) => `<div class="wy" style="left:${(47 + 176.5 * i).toFixed(1)}px"><div class="ico"><img src="${NBI}${w.icon}"></div><h4 class="one" data-fit data-min="12">${esc(w.title)}</h4><p data-fit data-min="9">${esc(w.text)}</p></div>`).join('')}
<div class="closer"><b>${esc(c.closing)}</b><span>${esc(c.web)}</span></div></section>`; },
  bk(x, o) { return `<section class="page back" data-key="bk" data-v="a"><img class="waves" src="${SG}back_waves.png"><img class="logo-big" src="${A}nobroker-logo-white.svg">
<img class="badge" src="${SG}google_play.png" style="left:42px"><img class="badge" src="${SG}app_store.png" style="left:206px"><div class="ct"><h4>${esc(o.C.contact.title)}</h4>${o.C.contact.rows.map(r => `<div><span>${esc(r.label)}</span><b>${esc(r.value)}</b></div>`).join('')}</div>
<div class="qr"><img class="fit" src="${x.qr}"></div></section>`; }
};

/* ---------- assemble ---------- */
const PARTS = {cover:ptsCover, why:ptsWhy, soc:ptsSoc, mp:ptsMp, am:ptsAm, lay:ptsLay, det:ptsDet, nb:ptsNb, ty:ptsTy, bk:ptsBk};
const LABEL = {cover:'Resale homes', why:'Why NoBroker', soc:'The society', mp:'Masterplan', am:'Amenities', nb:'Similar societies', ty:'Thank you', bk:'NoBroker'};

function pageHTML(x, key, v, o, num, fp) {
  const n = String(num).padStart(2, '0');
  if (v === 'a') return A_PAGES[key](x, o, n, fp);
  const label = fp ? (key === 'lay' ? fp.type + ' layout' : fp.type + ' details') : LABEL[key];
  const parts = (key === 'lay' || key === 'det') ? PARTS[key](x, o, fp) : PARTS[key](x, o, v);
  const few = key === 'soc' && x.highlights.length <= 4 && L[v].soc4;
  const T = few ? Object.assign({}, L[v].soc, L[v].soc4) : key === 'nb' ? nbLayout(L[v].nb, Math.min(x.nearby.length, 4)) : L[v][key];
  return wrap(v, key + (few ? ' few' : ''), place(v, key, parts, o, T), o, label, n, !(key === 'cover' || key === 'bk' || key === 'ty'));
}

/* list of pages for a brochure: [{key, label, fp, v, html}] */
function build(x, picks, o) {
  WEB = (o.C && o.C.web) || WEB;
  const list = [], push = (key, fp) => list.push({key, fp});
  push('cover'); push('why'); push('soc'); push('mp'); push('am');
  x.plans.forEach(fp => { push('lay', fp); push('det', fp); });
  if (x.nearby.length) push('nb');
  push('ty'); push('bk');
  return list.map((p, i) => {
    const v = (picks && picks[p.key]) || 'a';
    return {key: p.key, fp: p.fp, v, num: i + 1, label: p.fp ? `${PAGE_NAMES[p.key]} \u00b7 ${p.fp.type}` : PAGE_NAMES[p.key], html: pageHTML(x, p.key, v, o, i + 1, p.fp)};
  });
}

root.Studio = {STYLES, PAGE_KEYS, PAGE_NAMES, build, pageHTML, esc};
})(window);
