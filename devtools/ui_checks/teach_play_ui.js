// ModelHub -> 🎮 Teach it to play: the four steps render, an own model that passed its driving test shows ▶ Play.
// Usage: OUT=<dir> node devtools/ui_checks/teach_play_ui.js <sidecar-url> <token> <repo-root>
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 1000 } });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  await page.click('[data-sub="play"]');
  await page.waitForSelector('.tp-step', { timeout: 30000 }); await page.waitForTimeout(1500);
  console.log('steps:', await page.$$eval('.tp-step h4', h => h.map(x => x.textContent)));
  console.log('play buttons:', await page.$$eval('.tp-mine button', h => h.map(x => x.textContent + (x.disabled ? ' (disabled)' : ''))));
  console.log('other sub-tabs hidden:', await page.evaluate(() => getComputedStyle(document.getElementById('mh-store-view')).display === 'none'));
  await page.screenshot({ path: S + 'teach-play.png', fullPage: true });
  await page.click('[data-sub="store"]'); await page.waitForTimeout(400);
  console.log('store still opens:', await page.evaluate(() => getComputedStyle(document.getElementById('mh-store-view')).display !== 'none' && getComputedStyle(document.getElementById('mh-play-view')).display === 'none'));
  console.log('page errors:', JSON.stringify(errors));
  await b.close();
})();
