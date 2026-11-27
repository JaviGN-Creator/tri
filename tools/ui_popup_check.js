// Opens official product pages in a real browser, clicks "Dónde Comprar" and records the retailer
// links that the popup actually shows, so they can be compared with what the scraper extracted.
// Usage: node tools/ui_popup_check.js <out.json> <url> [<url> ...]
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const [out, ...urls] = process.argv.slice(2);
  const browser = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH } : {});
  const page = await browser.newPage({ locale: 'es-ES' });
  const results = {};
  for (const u of urls) {
    try {
      await page.goto(u, { waitUntil: 'domcontentloaded', timeout: 60000 });
      await page.waitForTimeout(2500 + Math.random() * 1000);
      const btn = page.locator('a:has-text("Dónde Comprar"), button:has-text("Dónde Comprar")').first();
      if (await btn.count() === 0) { results[u] = { button: false, links: [] }; continue; }
      await btn.evaluate(el => el.click());
      await page.waitForTimeout(1500);
      const links = await page.evaluate(() => [...document.querySelectorAll('a[href]')]
        .filter(a => a.offsetParent !== null && !a.closest('.buy-now-dialog-tpl') && !a.closest('footer')
          && !/(^|\.)tp-link\.com$/.test(new URL(a.href).hostname) && a.href !== 'https://es.store.tapo.com/'
          && a.closest('[class*=dialog], [class*=popup], [class*=modal], [class*=buy]'))
        .map(a => a.href));
      results[u] = { button: true, links: [...new Set(links)] };
    } catch (e) {
      results[u] = { error: String(e) };
    }
  }
  fs.writeFileSync(out, JSON.stringify(results, null, 1));
  await browser.close();
})();
