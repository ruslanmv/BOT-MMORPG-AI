// Runnable cards show only Download / ▶ Play; ▶ Play without the game opens the "You need the game first" box
// (Install it for me / Game website / Cancel). Usage: node play_install_ui.js SIDECAR_URL TOKEN REPO_DIR  (OUT=dir)
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 } });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 });
  await page.click('.ms-chip:has-text("Runnable")'); await page.waitForTimeout(500);
  console.log('help line:', await page.$eval('.ms-devnote', (x) => x.textContent).catch(() => null));
  console.log('cards:', JSON.stringify(await page.$$eval('.ms-card', (cs) => cs.map((c) => [c.querySelector('h4').textContent,
    [...c.querySelectorAll('button')].map((x) => x.textContent + (x.disabled ? ' (off)' : ''))]))));
  await page.screenshot({ path: S + 'install-1-runnable.png' });
  await page.locator('.ms-card', { hasText: 'CarRacing' }).first().locator('.ms-btn--play').click();
  await page.waitForSelector('#ms-game-h');
  console.log('box:', await page.$eval('.ms-dialog', (x) => x.innerText.replace(/\n+/g, ' | ')));
  await page.screenshot({ path: S + 'install-2-needgame.png' });
  await page.click('.ms-dialog button:has-text("Cancel")'); await page.waitForTimeout(200);
  console.log('box closed:', !(await page.$('#ms-game-h')));
  console.log('page errors:', errors.length ? errors : 'none');
  await b.close();
})();
