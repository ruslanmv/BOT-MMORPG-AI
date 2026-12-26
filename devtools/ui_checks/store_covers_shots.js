// Model Store with offline covers: browse (all), Runnable, Strategy, a details drawer, phone width.
// Usage: OUT=<dir> node devtools/ui_checks/store_covers_shots.js <sidecar-url> <token> <repo-root>
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 } });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 90000 });
  await page.waitForTimeout(800);
  const covers = await page.$$eval('.ms-cover img', xs => xs.map(i => i.naturalWidth > 0));
  console.log('cards:', await page.$$eval('.ms-card h4', h => h.map(x => x.textContent)));
  console.log('covers loaded:', covers.filter(Boolean).length, 'of', covers.length);
  await page.screenshot({ path: S + 'store-1-all.png' });
  await page.click('.ms-chip:has-text("Runnable")'); await page.waitForTimeout(400);
  await page.screenshot({ path: S + 'store-2-runnable.png' });
  await page.click('.ms-chip:has-text("Strategy")'); await page.waitForTimeout(400);
  console.log('strategy:', await page.$$eval('.ms-card h4', h => h.map(x => x.textContent)));
  await page.screenshot({ path: S + 'store-3-strategy.png' });
  await page.click('.ms-card[data-repo="ruslanmv/autoteach-starcraft2-bot"]');
  await page.waitForSelector('.ms-drawer-cover', { timeout: 60000 }); await page.waitForTimeout(800);
  await page.screenshot({ path: S + 'store-4-details.png' });
  await page.keyboard.press('Escape'); await page.setViewportSize({ width: 420, height: 900 });
  await page.click('.ms-chip:has-text("All")'); await page.waitForTimeout(500);
  await page.screenshot({ path: S + 'store-5-narrow.png' });
  console.log('page errors:', JSON.stringify(errors));
  await b.close();
})();
