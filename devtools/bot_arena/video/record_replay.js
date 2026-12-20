// Record a Kaggle replay page (env.render(mode="html")) to a webm with Playwright.
// Sets the player speed, restarts from step 1, stops when the last step is shown.
// node record_replay.js REPLAY.html OUT_DIR SPEED MAX_SECONDS [WIDTH HEIGHT]
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs');
(async () => {
  const [, , html, outDir, speed = '2', maxSecs = '90', w = '1280', h = '720'] = process.argv;
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: +w, height: +h }, recordVideo: { dir: outDir, size: { width: +w, height: +h } } });
  const page = await ctx.newPage(); const errors = []; page.on('pageerror', (e) => errors.push(String(e)));
  const t0 = Date.now();
  await page.goto('file://' + path.resolve(html)); await page.waitForTimeout(800);
  const sel = await page.$('select'); if (sel) await page.selectOption('select', speed);
  const btns = await page.$$('button'); if (btns.length) await btns[0].click(); // restart from the first step
  const startedAt = (Date.now() - t0) / 1000;
  let last = '';
  for (let i = 0; i < +maxSecs * 4; i++) {
    // the replay player's own step counter is the last "N / M" on the page
    last = await page.evaluate(() => { const m = document.body.innerText.match(/\d+\s*\/\s*\d+/g); return m ? m[m.length - 1] : ''; });
    const m = last.match(/(\d+)\s*\/\s*(\d+)/); if (m && +m[1] >= +m[2]) break;
    await page.waitForTimeout(250);
  }
  await page.waitForTimeout(2000); // hold the final position
  const total = (Date.now() - t0) / 1000;
  const v = page.video(); await ctx.close(); await b.close();
  fs.renameSync(await v.path(), path.join(outDir, 'replay.webm'));
  console.log(JSON.stringify({ video: path.join(outDir, 'replay.webm'), started_at_s: +startedAt.toFixed(2), total_s: +total.toFixed(1), last_step: last, errors }));
})();
