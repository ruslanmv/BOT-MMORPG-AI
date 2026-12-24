// Premium setup: the "Tips for your type of game" box (suggestions from our tested models).
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 1100 }, dsf: 1 });
  await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel');
  await page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });
  const start = await page.$('text=Get started →'); if (start) { await start.click(); await page.waitForTimeout(400); } const see = await page.$('[data-goal="see"]'); if (see) { await see.click(); await page.waitForTimeout(400); }
  await page.click('[data-platform="steam_pc"]'); await page.waitForTimeout(500);
  const opts = await page.$$eval('#pm-game option', o => o.map(x => x.value).filter(Boolean));
  await page.selectOption('#pm-game', opts.includes('custom') ? 'custom' : opts[0]); await page.waitForTimeout(400);
  const conn = await page.$('.pm-conns [role=radio]'); if (conn) { await conn.click(); await page.waitForTimeout(300); }
  await page.click('text=Continue →'); await page.waitForSelector('#pm-recipe');
  await page.click('#pm-recipe summary'); await page.waitForTimeout(200);
  await page.selectOption('#pm-recipe-genre', 'survival'); await page.waitForTimeout(300);
  const open1 = await page.$eval('#pm-recipe', d => d.open);
  const text = await page.$eval('#pm-recipe', d => d.innerText);
  await (await page.$('#pm-recipe')).scrollIntoViewIfNeeded();
  await page.screenshot({ path: S + 'recipe-tips.png' });
  console.log(JSON.stringify({ open: open1, has_luanti: text.includes('Luanti'), errors }));
  await b.close();
})();
