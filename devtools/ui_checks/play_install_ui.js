// 📥 Install game / 🌐 Get the game ↗ / ▶ Play in the Model Store (real sidecar), then the "Installing…" state
// (intercepted, nothing is installed). Usage: node play_install_ui.js SIDECAR_URL TOKEN REPO_DIR  (OUT=dir)
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  let fake = false;
  const intercept = async (method, p) => {
    if (fake && p === '/premium/play/install') return { ok: true, body: JSON.stringify({ state: 'installing', game_id: 'miniworld' }) };
    return null;
  };
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 }, intercept });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 });
  await page.click('.ms-chip:has-text("Runnable")'); await page.waitForTimeout(500);
  console.log('help line:', await page.$eval('.ms-devnote', (x) => x.textContent).catch(() => null));
  console.log('cards:', await page.$$eval('.ms-card', (cs) => cs.map((c) => [c.querySelector('h4').textContent,
    [...c.querySelectorAll('.ms-playwhy')].map((x) => x.textContent).join(''),
    [...c.querySelectorAll('button')].map((x) => x.textContent + (x.disabled ? ' (off)' : ''))])));
  await page.screenshot({ path: S + 'install-1-runnable.png' });
  console.log('page errors:', errors.length ? errors : 'none');
  await b.close();
})();
