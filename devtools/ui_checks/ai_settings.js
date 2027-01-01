// Settings -> AI Provider and AI Teacher, with made-up answers from the app: the default, pairing, the two places
// OllaBridge can run, Gemini, the test button, one Save button, and default values while the app is still starting.
// OUT=folder node devtools/ui_checks/ai_settings.js SIDECAR_URL TOKEN REPO_ROOT   (no sidecar needed: give any address)
const { chromium } = require('playwright'); const path = require('path');
const OUT = (process.env.OUT || '/tmp/ui-checks') + '/'; const ROOT = process.argv[4] || path.join(__dirname, '../..');
let bad = 0; const check = (name, ok, more) => { console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(more))); if (!ok) bad++; };
(async () => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1280, height: 860 }, deviceScaleFactor: 1.25 });
  const errors = []; page.on('pageerror', (e) => errors.push(String(e)));
  await page.addInitScript(() => {
    const w = window; w.calls = []; w.fail = {}; w.sidecar = false; w.account = { signed_in: false };
    w.cfg = { provider: 'ollabridge_cloud', gemini_key: '', openai_key: '', ollabridge_cloud_key: '', ollabridge_model: '', ollabridge_signed_in: false, ollabridge_device_id: '', ollabridge_local_url: 'http://localhost:11435/v1' };
    w.prefs = { route: 'none', local_model: '', cloud_model: '' };
    const cloud = [{ id: 'free-best', name: 'Free Best', note: 'Cloud route · 12 providers', available: true }, { id: 'grok-best', name: 'Grok Best', note: 'Cloud route · single provider', available: true }];
    const premium = (m, p, d) => {
      if (!w.sidecar) throw 'The sidecar is not ready';
      if (p === '/premium/teacher/settings') { if (m === 'POST') w.prefs = d; return { prefs: w.prefs, local: { base_url: 'http://localhost:11435/v1', source: 'default' } }; }
      if (p === '/premium/teacher/local/models') { if (w.fail.local) throw JSON.stringify({ detail: 'OllaBridge Local is not answering. Is it running?' }); return { models: [{ id: 'qwen2.5:1.5b', name: 'qwen2.5:1.5b' }, { id: 'qwen2.5-vl:3b', name: 'qwen2.5-vl:3b' }] }; }
      if (p === '/premium/ollabridge/account') return w.account;
      if (p === '/premium/ollabridge/pair') { w.account = { signed_in: true, device_id: 'dev_example' }; return w.account; }
      if (p === '/premium/ollabridge/models') return { models: [{ id: 'grok-best', name: 'Grok Best', selectable: false, reason: 'May use paid providers' }, { id: 'free-best', name: 'Free Best', selectable: true }, { id: 'homepilot-vision', name: 'HomePilot Vision', selectable: true, vision_checked: true }] };
      if (p === '/premium/gateway/preflight') return { ok: true, preflight: { image_input: 'verified', served_model: d.model } };
      throw 'not mocked ' + p;
    };
    w.__TAURI__ = { event: { listen: async () => () => {} }, shell: { open: async (u) => { w.calls.push(['page', u]); } }, invoke: async (cmd, a) => {
      w.calls.push([cmd, a]); if (w.fail[cmd]) throw w.fail[cmd];
      if (cmd === 'premium_api') return premium(a.method, a.path, a.payload);
      if (cmd === 'get_ai_config') return { ...w.cfg };
      if (cmd === 'ollabridge_pair') { Object.assign(w.cfg, { ollabridge_signed_in: true, ollabridge_device_id: 'dev_example' }); w.account = { signed_in: true, device_id: 'dev_example' }; return { paired: true, device_id: 'dev_example' }; }
      if (cmd === 'ollabridge_unpair') { Object.assign(w.cfg, { ollabridge_signed_in: false, ollabridge_device_id: '' }); w.account = { signed_in: false }; return true; }
      if (cmd === 'ollabridge_models') return a.provider === 'ollabridge' ? [{ id: 'llama3.2', name: 'llama3.2', note: '', available: true }] : cloud;
      if (cmd === 'save_configuration') { w.cfg.provider = a.provider; return true; }
      if (cmd === 'save_ollabridge_model') { w.cfg.ollabridge_model = a.model; return true; }
      if (cmd === 'ai_test') return { text: 'Hello, player!', served: 'groq' };
      throw new Error('not mocked: ' + cmd); } };
  });
  await page.goto('file://' + ROOT + '/tauri-ui/index.html'); await page.waitForTimeout(600);
  const txt = (s) => page.textContent(s); const has = (s) => page.locator(s).count().then((n) => n > 0);
  const last = (name) => page.evaluate((n) => (calls.filter((c) => c[0] === n).pop() || [])[1], name);
  const shot = async (n) => { await page.waitForTimeout(250); await page.screenshot({ path: OUT + n + '.png' }); };
  const settings = async (tab) => { await page.evaluate((t) => { openSettings(); switchSettingsTab(t); }, tab); await page.waitForTimeout(350); };
  const seen = (s) => page.evaluate((q) => { const e = document.querySelector(q), p = document.querySelector('.settings-panel'); return !!e && e.getBoundingClientRect().right <= p.getBoundingClientRect().right; }, s);

  await settings('ai-provider');
  check('OllaBridge is chosen at first start', (await page.getAttribute('#ap-card-ollabridge', 'aria-checked')) === 'true');
  check('before pairing: only the code, no key and no model', !(await has('#settings-ob-model')) && !(await page.isVisible('#settings-api-key')) && await has('#settings-pair-code'));
  await shot('ai-1-start');
  await page.fill('#settings-pair-code', 'abc'); await page.click('#btn-settings-pair');
  check('a short code is explained and not sent', /8 letters/.test(await txt('#settings-pair-status')) && !(await last('ollabridge_pair')));
  await page.fill('#settings-pair-code', 'abcd-1234'); await page.click('#btn-settings-pair'); await page.waitForTimeout(400);
  check('paired: green box with this PC', /Paired/.test(await txt('.ap-paired')) && /dev_example/.test(await txt('.ap-paired')));
  check('pairing also chooses OllaBridge', (await last('save_configuration')).provider === 'ollabridge_cloud');
  check('the models are there without pressing anything, Automatic first', (await page.locator('#settings-ob-model option').allTextContents())[0].startsWith('Automatic') && (await txt('#settings-ob-model')).includes('Grok Best — Cloud route · single provider'));
  await page.selectOption('#settings-ob-model', 'grok-best'); await page.click('#btn-settings-test'); await page.waitForTimeout(250);
  check('the test uses what the form shows', (await last('ai_test')).model === 'grok-best' && /It works/.test(await txt('#settings-test-status')));
  await shot('ai-2-paired');
  await page.click('#ap-ollabridge'); await page.waitForTimeout(300);
  check('On this PC: no code, models listed', !(await has('#settings-pair-code')) && (await txt('#settings-ob-model')).includes('llama3.2'));
  check('the online model is not carried over to this PC', (await page.inputValue('#settings-ob-model')) === '');
  await page.click('.ap-more summary'); check('the address is filled in', (await page.inputValue('#ap-url')) === 'http://localhost:11435/v1');
  await shot('ai-3-local');
  await page.click('#ap-card-gemini'); await page.click('#btn-save-settings');
  check('Gemini without a key: explained, not saved', /Paste your key/.test(await txt('#settings-footer-hint')) && (await last('save_configuration')).provider === 'ollabridge_cloud');
  await page.fill('#settings-api-key', 'made-up-key'); await shot('ai-4-gemini'); await page.click('#btn-save-settings'); await page.waitForTimeout(900);
  check('Gemini saved with its key, window closed', (await last('save_configuration')).apiKey === 'made-up-key' && !(await page.evaluate(() => document.getElementById('settings-modal-overlay').classList.contains('open'))));
  await page.evaluate(() => { fail.ai_test = 'OllaBridge: pair this PC again <img src=x onerror=alert(1)>'; cfg.provider = 'ollabridge_cloud'; }); await settings('ai-provider');
  await page.click('#btn-settings-test'); await page.waitForTimeout(200);
  check('an error is shown as plain text', /pair this PC again/.test(await txt('#settings-test-status')) && !(await has('#ap-root img')));
  await page.click('#btn-settings-unpair'); await page.waitForTimeout(250);
  check('Unpair asks for a code again', await has('#settings-pair-code') && !(await has('.ap-paired')));

  await page.evaluate(() => { fail = {}; }); await settings('ai-teacher');
  check('AI Teacher works while the app is starting', /Ready/.test(await txt('#tt-root')));
  await page.click('[data-route="ollabridge_local"]'); await page.waitForTimeout(250); await page.click('#tt-root .ap-more summary');
  check('the address is never empty', (await page.inputValue('#tt-endpoint')) === 'http://localhost:11435/v1');
  await page.click('#btn-save-settings'); await page.waitForTimeout(200);
  check('saving too early says so', /still starting/.test(await txt('#settings-footer-hint')));
  await page.evaluate(() => { sidecar = true; closeSettings(); }); await settings('ai-teacher'); await shot('teacher-1-builtin');
  check('an old problem is gone from the window', !/still starting/.test(await txt('#settings-footer-hint')));
  await page.click('[data-route="ollabridge_local"]'); await page.waitForTimeout(300);
  check('a model that can see is chosen by itself', (await page.inputValue('#tt-local-model')) === 'qwen2.5-vl:3b');
  await page.click('#tt-local-test'); await page.waitForTimeout(250); check('one button tests it', /It works/.test(await txt('#tt-root')));
  await shot('teacher-2-local');
  await page.click('[data-route="ollabridge_cloud"]'); await page.waitForTimeout(300); await shot('teacher-3-online');
  await page.fill('#tt-pair-code', 'ABCD-1234'); await page.click('.tt-pair button'); await page.waitForTimeout(350);
  check('online: a free model that can see is chosen, paid ones are not offered', (await page.inputValue('#tt-cloud-model')) === 'homepilot-vision' && !(await txt('#tt-cloud-model')).includes('Grok'));
  check('the cloud test still needs the tick', await page.evaluate(() => [...document.querySelectorAll('#tt-root .pm-btn--primary')].pop().disabled));
  await shot('teacher-4-paired');
  await page.click('#btn-save-settings'); await page.waitForTimeout(900);
  check('the one Save button saves the teacher', await page.evaluate(() => prefs.route === 'ollabridge_cloud' && prefs.cloud_model === 'homepilot-vision'));
  await page.setViewportSize({ width: 1000, height: 700 }); await settings('ai-provider'); await shot('ai-5-small');
  check('small window: nothing cut off', await seen('.ap-cards') && await seen('.ap-box'));
  check('no script errors', !errors.length, errors);
  await b.close(); process.exit(bad ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(1); });
