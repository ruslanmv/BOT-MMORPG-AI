// Labelling screen with real gameplay frames (label_sidecar_real.py). Usage: node label_real_ui.js SIDECAR TOKEN REPO OUT.png
const { open } = require('./bridge.js');
(async () => {
  const [,, sidecar, token, repo, out] = process.argv;
  const { b, page, errors } = await open(sidecar, token, repo, { viewport: { width: 1200, height: 1400 } });
  await page.click('#btn-premium'); await page.waitForTimeout(600);
  await page.click('summary:has-text("Label your own frames")'); await page.waitForSelector('#lb-name', { timeout: 20000 });
  await page.fill('#lb-name', 'xonotic-catharsis');
  await page.selectOption('#lb-game', '_default');
  await page.fill('#lb-classes', 'fighting, exploring, respawn, scoreboard');
  await page.selectOption('#lb-every', '1'); await page.selectOption('#lb-mins', '10');
  await page.click('button:has-text("Start collecting")');
  await page.waitForSelector('#lb-img', { timeout: 120000 }); await page.waitForTimeout(1500);
  await page.locator('details:has(summary:has-text("Label your own frames"))').screenshot({ path: out });
  console.log('choices:', await page.$$eval('.lb-choice', h => h.map(x => x.textContent.trim())), 'errors:', errors.length ? errors : 'none');
  await b.close();
})();
