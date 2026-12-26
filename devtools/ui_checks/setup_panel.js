// Premium -> Setup panel screenshots (before/after a redesign). Uses setup_sidecar.py.
// node setup_panel.js SIDECAR_URL TOKEN REPO_ROOT PREFIX
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
const prefix = process.argv[5] || 'setup';
async function toSetup(page, platform, game) {
  await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel');
  await page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });
  const start = await page.$('text=Get started →'); if (start) { await start.click(); await page.waitForTimeout(300); } const see = await page.$('[data-goal="see"]'); if (see) { await see.click(); await page.waitForTimeout(300); }
  await page.click(`[data-platform="${platform}"]`); await page.waitForTimeout(300);
  if (game) { const g = await page.$('#pm-game'); if (g) await page.selectOption('#pm-game', game); await page.waitForTimeout(300); }
  const conn = await page.$('.pm-conns [role=radio]'); if (conn) { await conn.click(); await page.waitForTimeout(200); }
  await page.click('text=Continue →'); await page.waitForSelector('#pm-start'); await page.waitForTimeout(900);
}
(async () => {
  const out = {};
  for (const [w, hgt] of [[1366, 768], [1920, 1080]]) {
    const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: w, height: hgt }, dsf: 1 });
    await toSetup(page, 'steam_pc', 'custom');
    await page.screenshot({ path: `${S}${prefix}-pc-${w}.png` });
    const r = await page.$eval('#pm-start', (el) => { const b = el.getBoundingClientRect(); return { bottom: Math.round(b.bottom), disabled: el.disabled }; });
    out[`pc_${w}`] = { start_button_bottom: r.bottom, viewport: hgt, visible_without_scroll: r.bottom <= hgt, start_disabled: r.disabled, errors: errors.length };
    await b.close();
  }
  { // practice simulator
    const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1366, height: 768 }, dsf: 1 });
    await toSetup(page, 'research_sim', null);
    await page.screenshot({ path: `${S}${prefix}-sim-1366.png` });
    out.sim = { start_disabled: await page.$eval('#pm-start', (el) => el.disabled), errors: errors.length };
    await b.close();
  }
  console.log(JSON.stringify(out));
})();
