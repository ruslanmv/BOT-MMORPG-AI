const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 900 }, dsf: 1 });
  const ready = () => page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });  // the app hides it once the sidecar is ready
  await page.click('#btn-premium'); await page.waitForSelector('.pm-choice'); await ready();
  await page.screenshot({ path: S + 'step1-source.png' });
  await page.click('text=Research simulator'); await page.selectOption('#premium-root select', { index: 1 }); await page.waitForTimeout(300);
  await page.click('#premium-root .pm-nav .btn--primary'); await page.waitForTimeout(300);
  await page.click('text=Recognize scenes'); await page.waitForTimeout(200);
  await page.click('text=Review plan'); await page.waitForSelector('#pm-start'); await ready();
  await page.screenshot({ path: S + 'step3-review.png' });
  await page.click('#pm-start');
  await page.waitForFunction(() => /review ready|rejected|failed|blocked/i.test(document.getElementById('premium-root').textContent) && document.querySelector('#premium-root .pm-metrics, #premium-root table, #premium-root .pm-result'), null, { timeout: 900000 }).catch(() => {});
  await page.waitForTimeout(600); await ready();
  await page.screenshot({ path: S + 'result.png' });
  console.log('result text:', (await page.textContent('#premium-root')).replace(/\s+/g, ' ').slice(0, 200));
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300); await page.click('[data-sub="store"]');
  await page.waitForSelector('.ms-state, .ms-card:not(.ms-skel)', { timeout: 60000 }); await ready();
  await page.screenshot({ path: S + 'store-all.png' });
  await page.click('.ms-chip:has-text("Test worlds")'); await page.waitForTimeout(300); await ready();
  await page.screenshot({ path: S + 'store-test-worlds.png' });
  console.log('test-world cards:', await page.$$eval('.ms-card h4', h => h.length));
  console.log('errors', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
