// shared Playwright helpers: page with a mocked Tauri bridge to a test sidecar
const { chromium } = require('playwright'); const path = require('path');
exports.open = async (sidecar, token, repo, opts = {}) => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: opts.viewport || { width: 1360, height: 960 }, deviceScaleFactor: opts.dsf || 2 });
  const errors = []; page.on('pageerror', e => errors.push(String(e)));
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    if (opts.intercept) { const r = await opts.intercept(method, p, payload); if (r) return r; }
    const r = await fetch(sidecar + p, { method, headers: { 'x-auth-token': token, 'content-type': 'application/json' }, body: method === 'GET' || method === 'DELETE' ? undefined : JSON.stringify(payload || {}) });
    return { ok: r.ok, body: await r.text() };
  });
  await page.addInitScript((ls) => { if (ls) for (const [k, v] of Object.entries(ls)) localStorage.setItem(k, v);
    window.__TAURI__ = { invoke: async (cmd, args) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); const r = await window.__bridge(args.method, args.path, args.payload); if (!r.ok) throw new Error(r.body); return JSON.parse(r.body); }, event: { listen: async () => () => {} }, shell: { open: async () => {} } }; }, opts.localStorage || null);
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html')); await page.waitForTimeout(800);
  return { b, page, errors };
};
