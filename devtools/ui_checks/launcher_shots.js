// README pictures of the launcher: Dashboard, Settings -> AI provider (where the API key goes), Run Bot (real UI).
// node devtools/ui_checks/launcher_shots.js SIDECAR_URL TOKEN REPO_ROOT   (OUT=folder)
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 860 }, dsf: 1.25 });
  const ready = () => page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });
  for (const [tab, name] of [['dashboard', 'launcher-dashboard'], ['run', 'launcher-run'], ['settings', 'launcher-settings']]) {
    if (tab === 'settings') {
      await page.evaluate(() => { window.openSettings && window.openSettings(); });
      await page.waitForTimeout(400); await page.click('[data-settings-tab="ai-provider"]').catch(() => {});
      await page.waitForTimeout(500); await ready(); await page.screenshot({ path: S + name + '.png' });
      await page.keyboard.press('Escape'); await page.waitForTimeout(300); continue;
    }
    const sel = `[data-tab="${tab}"]`;
    if (await page.$(sel)) { await page.click(sel); } else { console.log('no tab', tab); continue; }
    await page.waitForTimeout(600); await ready();
    await page.screenshot({ path: S + name + '.png' });
  }
  console.log('errors', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
