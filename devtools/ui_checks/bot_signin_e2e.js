const { chromium } = require('playwright'); const path = require('path');
const [,, sidecar, token, repo] = process.argv;
(async () => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1360, height: 1000 } }); const errors = []; const opened = [];
  page.on('pageerror', e => errors.push(String(e)));
  await page.exposeFunction('__bridge', async (method, p, payload) => { const r = await fetch(sidecar + p, { method, headers: { 'x-auth-token': token, 'content-type': 'application/json' }, body: method === 'GET' || method === 'DELETE' ? undefined : JSON.stringify(payload || {}) }); return { ok: r.ok, body: await r.text() }; });
  await page.exposeFunction('__open', async (url) => { opened.push(url); await fetch(url); });  // "the user opens the page and approves"
  await page.addInitScript(() => {
    window.__TAURI__ = { invoke: async (cmd, args) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); const r = await window.__bridge(args.method, args.path, args.payload); if (!r.ok) throw new Error(r.body); return JSON.parse(r.body); },
      event: { listen: async () => () => {} }, shell: { open: async (u) => window.__open(u) } };
  });
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html')); await page.waitForTimeout(800);
  await page.click('#btn-premium'); await page.waitForSelector('.pm-choice');
  await page.click('text=Research simulator (isolated, offline)'); await page.selectOption('#premium-root select', 'autoteach_courier');
  await page.click('#premium-root >> text=Next'); await page.click('text=Recognize scenes / HUD state (visual learning)');
  console.log('offline teacher still the default (none selected):', await page.isChecked('input[name="pm-teacher"] >> nth=0'));
  await page.click('text=OllaBridge Cloud (explicit consent; frames leave this PC)'); await page.waitForSelector('.pm-account');
  await page.waitForFunction(() => /optional/i.test(document.querySelector('.pm-account')?.textContent || ''));
  console.log('account box:', (await page.textContent('.pm-account')).replace(/\s+/g, ' ').slice(0, 110));
  await page.screenshot({ path: './docs/images/premium-ollabridge-signin.png' }).catch(() => {});
  await page.click('text=Sign in with OllaBridge');
  await page.waitForFunction(() => /Signed in to OllaBridge/.test(document.querySelector('.pm-account')?.textContent || ''), null, { timeout: 15000 });
  await page.waitForSelector('#premium-root select >> nth=0');
  const opts = await page.$$eval('.pm-field select option', o => o.map(x => (x.selected ? '* ' : '  ') + x.textContent));
  console.log('opened:', opened, '\nafter:', (await page.textContent('.pm-account')).replace(/\s+/g, ' '), '\nteacher models:', opts);
  await page.screenshot({ path: './docs/images/premium-ollabridge-signed-in.png' }).catch(() => {});
  const html = await page.content(); console.log('secret or key in page:', html.includes('dc-secret') || html.includes('tok-fake'));
  await page.click('.pm-account >> text=Sign out'); await page.waitForFunction(() => /optional/i.test(document.querySelector('.pm-account')?.textContent || ''));
  console.log('after sign out: back to optional box | page errors:', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
