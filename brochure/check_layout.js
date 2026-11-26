// Reports text that spills outside its box. Usage: node check_layout.js page.html
const { chromium } = require('playwright');
const { pathToFileURL } = require('url');
(async () => {
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 794, height: 1123 } });
  await p.goto(pathToFileURL(process.argv[2]).href, { waitUntil: 'load' });
  await p.evaluate(() => document.fonts.ready);
  await p.waitForFunction(() => window.__fitDone !== false, null, { timeout: 15000 }).catch(() => {});
  const out = await p.evaluate(() => {
    const res = [];
    const pages = [...document.querySelectorAll('section.page')];
    pages.forEach((pg, pi) => {
      const pr = pg.getBoundingClientRect();
      pg.querySelectorAll('*').forEach(el => {
        const cs = getComputedStyle(el);
        const boxed = cs.position === 'absolute' || cs.overflow !== 'visible' || el.parentElement && getComputedStyle(el.parentElement).display === 'grid';
        if (!boxed || el.matches('img,svg,svg *')) return;
        const r = el.getBoundingClientRect(); if (r.width < 2 || r.height < 2) return;
        const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
        let n, L = 1e9, T = 1e9, R = -1e9, Bt = -1e9, txt = '';
        while ((n = walker.nextNode())) {
          if (!n.textContent.trim()) continue;
          const rg = document.createRange(); rg.selectNodeContents(n);
          for (const q of rg.getClientRects()) { L = Math.min(L, q.left); T = Math.min(T, q.top); R = Math.max(R, q.right); Bt = Math.max(Bt, q.bottom); }
          txt += n.textContent.trim() + ' ';
        }
        if (R < 0) return;
        const fs = parseFloat(cs.fontSize) || 12, vt = fs * 0.45;
        const over = Math.max(r.left - L, R - r.right, (r.top - T) - vt, (Bt - r.bottom) - vt, pr.left - L, R - pr.right, (Bt - pr.bottom));
        if (over > 1.5) res.push({ page: pi + 1, cls: el.className || el.tagName, over: Math.round(over), text: txt.slice(0, 60) });
      });
    });
    return res;
  });
  console.log(JSON.stringify(out, null, 1)); await b.close();
})();
