// ▶ Play on a runnable model that is NOT downloaded: the app downloads it, then plays or says "Get the game first".
// Usage (empty data root, real sidecar); press Download, then check ▶ Play shows: node play_autodownload_ui.js SIDECAR_URL TOKEN REPO_DIR [title]  (OUT=dir)
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const want = process.argv[5] || 'Miniworld';
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 } });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 });
  await page.click('.ms-chip:has-text("Runnable")'); await page.waitForTimeout(500);
  const card = page.locator('.ms-card', { hasText: want }).first();
  console.log('before:', await card.locator('button').allTextContents());
  await card.locator('button:has-text("Download")').click();
  await page.waitForFunction((w) => [...document.querySelectorAll('.ms-card')].some((c) => c.textContent.includes(w) && c.textContent.includes('Installed')), want, { timeout: 180000 });
  await page.waitForTimeout(1500);
  console.log('after:', await card.locator('button').allTextContents());
  console.log('message:', await page.$eval('#ms-live', (x) => x.textContent).catch(() => null));
  await page.screenshot({ path: S + 'autodownload.png' });
  console.log('page errors:', errors.length ? errors : 'none');
  await b.close();
})();
