// The explorer's live map while a real game runs (start play_sidecar.py first, inside xvfb-run, with the package in ROOT/premium/store).
// Usage: node live_map_ui.js SIDECAR_URL TOKEN REPO_DIR POLICY_ID  (OUT=dir). About one minute.
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const [url, token, repo, policy] = process.argv.slice(2);
  const post = (p, b) => fetch(url + '/premium/play/' + p, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Auth-Token': token }, body: JSON.stringify(b || {}) }).then((r) => r.json());
  await fetch(url + '/premium/play/packages', { headers: { 'X-Auth-Token': token } });
  console.log('start:', (await post('start', { policy_id: policy, seed: 21 })).state);
  const { b, page, errors } = await open(url, token, repo, { viewport: { width: 1360, height: 900 } });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="store"]');
  await page.waitForSelector('#ms-map', { timeout: 40000 });
  const seen = [];
  for (let i = 0; i < 9; i++) { await page.waitForTimeout(4000); seen.push(await page.$$eval('#ms-map circle', (c) => c.length)); }
  console.log('places on the map, every 4 s:', seen.join(' '), '|', await page.$eval('#ms-map', (x) => x.innerText.replace(/\n+/g, ' | ')));
  await page.screenshot({ path: S + 'live-map.png' });
  console.log('stop:', (await post('stop')).state, '| page errors:', errors.length ? errors : 'none');
  await page.waitForTimeout(1500); console.log('map gone after stop:', !(await page.$('#ms-map')));
  await b.close();
})();
