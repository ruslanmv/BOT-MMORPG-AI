// ▶ Play in the Model Store: Runnable filter, badge, "install the game first" (real sidecar), then ▶ Play / ■ Stop
// (play state intercepted, no game is started). Usage: node play_ui.js SIDECAR_URL TOKEN REPO_DIR  (OUT=dir)
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  let fake = false;
  const intercept = async (method, p) => {
    if (!fake) return null;
    if (p === '/premium/play/packages') return { ok: true, body: JSON.stringify({ packages: [{ folder: 'ruslanmv__autoteach-carracing-play', repo_id: 'ruslanmv/autoteach-carracing-play', game_id: 'carracing', policy_id: 'store:ruslanmv__autoteach-carracing-play', playable: true, reason: '' }] }) };
    if (p === '/premium/play/status' || p === '/premium/play/start') return { ok: true, body: JSON.stringify({ state: 'running', policy_id: 'store:ruslanmv__autoteach-carracing-play', seed: 301, seconds: 4.2 }) };
    return null;
  };
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 }, intercept });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 });
  await page.click('.ms-chip:has-text("Runnable")'); await page.waitForTimeout(300);
  console.log('runnable cards:', await page.$$eval('.ms-card h4', h => h.map(x => x.textContent)));
  console.log('play buttons:', await page.$$eval('.ms-btn--play', h => h.map(x => [x.textContent, x.disabled, x.title])));
  await page.screenshot({ path: S + 'play-1-runnable.png' });
  fake = true;
  await page.click('.ms-chip:has-text("All")'); await page.waitForTimeout(100);
  await page.click('.ms-btn--primary:has-text("Search")'); await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 });
  await page.click('.ms-chip:has-text("Runnable")'); await page.waitForTimeout(300);
  console.log('while playing:', await page.$$eval('.ms-btn--stop, .ms-btn--play', h => h.map(x => [x.textContent, x.disabled])));
  await page.screenshot({ path: S + 'play-2-playing.png' });
  console.log('page errors:', errors.length ? errors : 'none');
  await b.close();
})();
