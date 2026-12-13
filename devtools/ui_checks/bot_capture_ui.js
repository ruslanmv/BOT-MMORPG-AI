const { chromium } = require('playwright'); const path = require('path');
const [,, sidecar, token, repo] = process.argv;
(async () => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1360, height: 980 }, deviceScaleFactor: 2 }); const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    // No capture card in this sandbox: simulate what Windows + an Elgato would list and test.
    if (p === '/premium/capture/devices') {
      const sel = await (await fetch(sidecar + '/premium/capture/selected', { headers: { 'x-auth-token': token } })).json();
      return { ok: true, body: JSON.stringify({ devices: [
        { index: 1, name: 'Game Capture HD60 X', rank: 2, likely_capture_card: true, obs_virtual_camera: false },
        { index: 0, name: 'Integrated Webcam', rank: 0, likely_capture_card: false, obs_virtual_camera: false },
        { index: 2, name: 'OBS Virtual Camera', rank: 0, likely_capture_card: false, obs_virtual_camera: true }], selected: sel }) };
    }
    if (p === '/premium/capture/test') return { ok: true, body: JSON.stringify({ ok: true, device_index: 1, width: 1920, height: 1080, fps: 59.8, frames: 45, healthy: true, tips: [] }) };
    const r = await fetch(sidecar + p, { method, headers: { 'x-auth-token': token, 'content-type': 'application/json' }, body: method === 'GET' || method === 'DELETE' ? undefined : JSON.stringify(payload || {}) });
    return { ok: r.ok, body: await r.text() };
  });
  await page.addInitScript(() => { window.__TAURI__ = { invoke: async (cmd, args) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); const r = await window.__bridge(args.method, args.path, args.payload); if (!r.ok) throw new Error(r.body); return JSON.parse(r.body); }, event: { listen: async () => () => {} } }; });
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html')); await page.waitForTimeout(800);
  await page.click('#btn-open-settings'); await page.click('[data-settings-tab="capture"]');
  await page.waitForFunction(() => document.querySelectorAll('#cap-device option').length > 1);
  const t = async id => (await page.textContent(id)).replace(/\s+/g, ' ').trim();
  console.log('options:', await page.$$eval('#cap-device option', o => o.map(x => (x.selected ? '* ' : '  ') + x.textContent)));
  console.log('status before test:', await t('#cap-chip'), '|', await t('#cap-status-text'));
  await page.click('#cap-test'); await page.waitForFunction(() => document.getElementById('cap-chip').dataset.state === 'ok');
  console.log('after test:', await t('#cap-chip'), '|', await t('#cap-status-text'));
  await page.click('#cap-save'); await page.waitForFunction(() => /Saved/.test(document.getElementById('cap-saved').textContent));
  console.log('saved:', await t('#cap-saved'));
  await page.click('.cap-help summary'); await page.waitForTimeout(300);
  const diagramOk = await page.$eval('.cap-diagram', i => i.complete && i.naturalWidth > 0).catch(() => false);
  console.log('wiring diagram shown in help:', diagramOk);
  await page.screenshot({ path: './docs/images/settings-capture-card.png' });
  // AutoTeach step 1 shows the saved card for the PS5 Elgato source
  await page.click('.close-modal').catch(() => page.evaluate(() => document.getElementById('settings-modal-overlay').classList.remove('open')));
  await page.click('#btn-premium'); await page.waitForSelector('.pm-choice');
  await page.click('text=PlayStation 5'); await page.selectOption('#premium-root select', 'gta_v');
  await page.click('text=PS5 via Elgato HDMI capture'); await page.waitForFunction(() => /Capture card:/.test(document.getElementById('premium-root').textContent), null, { timeout: 8000 });
  const note = await page.$eval('#premium-root', el => (el.textContent.match(/Capture card:[^C]*/) || [''])[0]);
  console.log('AutoTeach note:', note.trim());
  console.log('page errors:', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
