// Settings → Recordings with a pretend USB drive. Usage: node devtools/ui_checks/recordings_drive_ui.js <repo> <picture folder>
const { chromium } = require('playwright'); const path = require('path');
const [,, repo, out] = process.argv;
(async () => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1360, height: 900 }, deviceScaleFactor: 2 }); const errors = [];
  page.on('pageerror', e => errors.push(String(e)));
  let picked = null, plugged = true;
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    if (p !== '/premium/recordings/drive') throw new Error('not mocked: ' + p);
    if (method === 'POST') picked = payload.drive;
    const on = picked && plugged;
    return { selected: picked && 'USB (F:)', on_drive: !!on, free: 200e9, save_to: on ? 'F:\\BOT-MMORPG-AI-recordings' : 'C:\\Users\\you\\BOT-MMORPG-AI',
      why: picked && !plugged ? 'The drive USB (F:) is not plugged in. Recordings go to this PC until it is back.' : '',
      drives: plugged ? [{ id: 'F:', path: 'F:\\', label: 'USB', free: 200e9, total: 256e9 }] : [] };
  });
  await page.addInitScript(() => { window.__TAURI__ = { invoke: async (cmd, a) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); return window.__bridge(a.method, a.path, a.payload); }, event: { listen: async () => () => {} } }; });
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html')); await page.waitForTimeout(600);
  const t = async id => (await page.textContent(id)).replace(/\s+/g, ' ').trim();
  const say = async w => console.log(w + ':', await t('#rec-chip'), '|', await t('#rec-text'), '|', await t('#rec-saved'));
  await page.click('#btn-open-settings'); await page.click('[data-settings-tab="recordings"]');
  await page.waitForFunction(() => document.querySelectorAll('#rec-drive option').length === 2);
  console.log('options:', await page.$$eval('#rec-drive option', o => o.map(x => x.textContent))); await say('start');
  await page.selectOption('#rec-drive', 'F:'); await page.click('#rec-save'); await page.waitForFunction(() => document.getElementById('rec-saved').textContent); await say('picked');
  await page.click('[data-settings-pane="recordings"] summary'); await page.waitForTimeout(200);
  await page.screenshot({ path: path.join(out, 'settings-recordings.png') });
  plugged = false; await page.click('#rec-refresh'); await page.waitForFunction(() => document.getElementById('rec-chip').dataset.state === 'warn'); await say('unplugged');
  plugged = true; await page.click('#rec-refresh'); await page.waitForFunction(() => document.getElementById('rec-chip').dataset.state === 'ok');
  await page.selectOption('#rec-drive', ''); await page.click('#rec-save'); await page.waitForFunction(() => document.getElementById('rec-chip').dataset.state === 'idle'); await say('back to this PC');
  console.log('page errors:', errors.length, errors.slice(0, 2)); await b.close(); process.exit(errors.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
