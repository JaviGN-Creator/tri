// Mercusys: the "Comprar ahora" popup lives on listing pages. Opens a listing, clicks the button of
// each card (default pack) and prints the retailer links the popup shows.
// Usage: node tools/mercusys_popup_check.js <listing-url> [model ...]
const { chromium } = require('playwright');

(async () => {
  const [url, ...models] = process.argv.slice(2);
  const browser = await chromium.launch();
  const page = await browser.newPage({ locale: 'es-ES' });
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 60000 });
  await page.waitForTimeout(3000);
  const out = {};
  const n = (await page.$$('li.product-item')).length;
  for (let i = 0; i < n; i++) {
    const card = (await page.$$('li.product-item'))[i];
    const model = await card.$eval('.product-model', e => e.textContent.trim());
    if (models.length && !models.includes(model)) continue;
    const btn = await card.$('a.product-buy');
    if (!btn) { out[model] = null; continue; }
    await btn.evaluate(el => el.click());
    await page.waitForTimeout(1500);
    const links = await page.evaluate(() => [...document.querySelectorAll('a[href]')]
      .filter(a => a.offsetParent !== null && !a.closest('.product-item')
        && /amazon|mediamarkt|pccomponentes|elcorteingles|fnac|carrefour|worten|alcampo/.test(a.href))
      .map(a => a.href));
    out[model] = [...new Set(links)];
    await page.reload({ waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(2500);
  }
  console.log(JSON.stringify(out, null, 1));
  await browser.close();
})();
