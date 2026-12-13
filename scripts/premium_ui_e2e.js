/**
 * Premium AutoTeach UI end-to-end check (Playwright, headless Chromium).
 *
 * Loads the real tauri-ui/index.html, replaces only window.__TAURI__.invoke
 * with a bridge that forwards `premium_api` calls to a running sidecar, then
 * drives the wizard: research simulator -> scene recognition -> review ->
 * approve -> waits for a terminal state. Screenshots go to <outdir>.
 *
 * Usage:
 *   PYTHONPATH=src:. python -m modelhub.tauri --port 0 --token T --data-root /tmp/at &
 *   node scripts/premium_ui_e2e.js http://127.0.0.1:<port> T <outdir> "$PWD"
 *
 * The Rust allowlist itself is covered by `cargo test` (test_premium_routes_*).
 */
const { chromium } = require('playwright');
const path = require('path');
const [,, sidecar, token, outdir, repo] = process.argv;
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1360, height: 1000 }, deviceScaleFactor: 1 });
  const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  // Bridge: page calls window.__bridge(method, path, payload) -> node forwards to the real sidecar.
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    const r = await fetch(sidecar + p, { method, headers: { 'x-auth-token': token, 'content-type': 'application/json' }, body: method === 'GET' || method === 'DELETE' ? undefined : JSON.stringify(payload || {}) });
    const body = await r.text();
    return { ok: r.ok, body };
  });
  await page.addInitScript(() => {
    const calls = [];
    window.__premiumCalls = calls;
    window.__TAURI__ = {
      invoke: async (cmd, args) => {
        if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd);
        calls.push(args.method + ' ' + args.path);
        const r = await window.__bridge(args.method, args.path, args.payload);
        if (!r.ok) throw new Error(r.body);
        return JSON.parse(r.body);
      },
      event: { listen: async () => () => {} },
    };
  });
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html'));
  await page.waitForTimeout(800);
  await page.click('#btn-premium');
  await page.waitForSelector('.pm-choice');
  await page.click('text=Research simulator (isolated, offline)');
  await page.selectOption('#premium-root select', 'autoteach_courier');
  await page.screenshot({ path: outdir + '/ui-step1.png', fullPage: false });
  await page.click('#premium-root >> text=Next');
  await page.click('text=Recognize scenes / HUD state (visual learning)');
  await page.screenshot({ path: outdir + '/ui-step2.png' });
  await page.click('text=Review plan');
  await page.waitForSelector('#pm-start');
  await page.screenshot({ path: outdir + '/ui-step3.png', fullPage: true });
  await page.click('#pm-start');
  await page.waitForSelector('.pm-timeline');
  await page.waitForFunction(() => /State: (review_ready|rejected|failed|blocked|cancelled)/.test(document.querySelector('.pm-live')?.textContent || ''), null, { timeout: 600000 });
  await page.screenshot({ path: outdir + '/ui-result.png', fullPage: true });
  const live = await page.textContent('.pm-live');
  const calls = await page.evaluate(() => window.__premiumCalls);
  // Blocked combination check: PS5 + GTA VI shows no Steam; GTA VI on Steam disabled
  await page.click('text=New AutoTeach');
  await page.click('text=PlayStation 5');
  await page.selectOption('#premium-root select', 'gta_v');
  await page.click('text=PS5 via Elgato HDMI capture');
  await page.screenshot({ path: outdir + '/ui-ps5-gta5.png', fullPage: true });
  await page.click('text=Steam / PC');
  const gta6 = await page.$eval('#premium-root select option[value="gta_vi"]', o => ({ disabled: o.disabled, text: o.textContent }));
  console.log(JSON.stringify({ live, gta6_on_steam: gta6, premium_calls: [...new Set(calls)], page_errors: errors }, null, 1));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
