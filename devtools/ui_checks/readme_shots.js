const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 }, dsf: 1 });
  const ready = () => page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });  // the app hides it once the sidecar is ready
  // Premium AutoTeach (redesigned flow, PR #96): Welcome -> Game -> Setup & approve -> Training -> Result
  await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel'); await ready();
  const start = await page.$('text=Get started →'); if (start) { await start.click(); await page.waitForTimeout(400); }
  await page.click('[data-platform="research_sim"]'); await page.waitForTimeout(500);
  const opts = await page.$$eval('#pm-game option', o => o.map(x => x.value).filter(Boolean));
  if (opts.length) { await page.selectOption('#pm-game', opts[0]); await page.waitForTimeout(400); }
  await ready(); await page.screenshot({ path: S + 'step1-source.png' });
  await page.click('text=Continue →'); await page.waitForSelector('#pm-start'); await page.waitForTimeout(600); await ready();
  await page.screenshot({ path: S + 'step3-review.png' });
  await page.click('#pm-start');
  await page.waitForFunction(() => /review ready|rejected|failed|blocked|kept|better/i.test(document.getElementById('premium-root').textContent) && document.querySelector('#premium-root .pm-score, #premium-root table'), null, { timeout: 900000 }).catch(() => {});
  await page.waitForTimeout(800); await ready();
  await page.screenshot({ path: S + 'result.png' });
  console.log('result text:', (await page.textContent('#premium-root')).replace(/\s+/g, ' ').slice(0, 240));
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300); await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-state, .ms-card:not(.ms-skel)', { timeout: 60000 }); await ready();
  await page.screenshot({ path: S + 'store-all.png' });
  await page.click('.ms-chip:has-text("Test worlds")'); await page.waitForTimeout(300); await ready();
  await page.screenshot({ path: S + 'store-test-worlds.png' });
  console.log('test-world cards:', await page.$$eval('.ms-card h4', h => h.length));
  console.log('errors', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
