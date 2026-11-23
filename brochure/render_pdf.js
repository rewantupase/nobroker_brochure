const { chromium } = require('playwright');
const { pathToFileURL } = require('url');
(async () => {
  const [html, pdf] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage();
  await p.goto(pathToFileURL(html).href, { waitUntil: 'load' });
  await p.pdf({ path: pdf, format: 'A4', printBackground: true, preferCSSPageSize: true });
  await b.close();
})();
