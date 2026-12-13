// Records the app tutorial video (dev only): ModelHub -> Download models -> Test worlds ->
// Flare -> Download -> Try it. Needs a running AutoTeach sidecar (see premium_sidecar usage in
// docs/videos/README.md). node devtools/sim_games/tutorial_video.js SIDECAR_URL TOKEN REPO IMAGE OUT_DIR
const { chromium } = require('playwright'); const path = require('path');
(async () => {
  const [sidecar, token, repo, img, outDir] = process.argv.slice(2);
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1280, height: 800 }, recordVideo: { dir: outDir, size: { width: 1280, height: 800 } } });
  const page = await ctx.newPage(); const errors = []; page.on('pageerror', e => errors.push(String(e)));
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    const r = await fetch(sidecar + p, { method, headers: { 'x-auth-token': token, 'content-type': 'application/json' }, body: method === 'GET' || method === 'DELETE' ? undefined : JSON.stringify(payload || {}) });
    return { ok: r.ok, body: await r.text() };
  });
  await page.addInitScript(() => { window.__TAURI__ = { invoke: async (cmd, args) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); const r = await window.__bridge(args.method, args.path, args.payload); if (!r.ok) throw new Error(r.body); return JSON.parse(r.body); }, event: { listen: async () => () => {} }, shell: { open: async () => {} } }; });
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html'));
  const ready = () => page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });
  const pause = ms => page.waitForTimeout(ms);
  await ready(); await pause(1500);
  await page.click('[data-tab="models"]'); await ready(); await pause(1500);
  await page.click('[data-sub="store"]'); await page.waitForSelector('.ms-state, .ms-card:not(.ms-skel)', { timeout: 60000 }); await ready(); await pause(1800);
  await page.click('.ms-chip:has-text("Test worlds")'); await pause(1800);
  await page.fill('#ms-q', 'flare'); await pause(600); await page.click('.ms-searchrow button'); await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 }); await page.click('.ms-chip:has-text("Test worlds")'); await pause(1500);
  await page.click('.ms-card:has-text("Flare")'); await page.waitForSelector('.ms-drawer .ms-tags', { timeout: 60000 }); await pause(2500);
  await page.click('.ms-drawer button:has-text("Download")');
  await page.waitForFunction(() => /added to My models|already in My models/i.test(document.getElementById('ms-live').textContent), null, { timeout: 120000 }); await pause(1800);
  await page.click('.ms-drawer button:has-text("Try it")'); await pause(1200);
  await page.setInputFiles('#ms-file', img);
  await page.waitForFunction(() => document.querySelector('.ms-big') || document.querySelector('.ms-result .ms-msg.bad'), null, { timeout: 60000 }); await pause(3500);
  console.log('try it:', (await page.textContent('.ms-result')).replace(/\s+/g, ' ').slice(0, 120));
  await page.click('text=Open in My models'); await pause(2000);
  const v = page.video(); await ctx.close(); console.log('video:', await v.path()); console.log('errors', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
