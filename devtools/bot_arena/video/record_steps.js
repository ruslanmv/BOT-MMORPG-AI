// Record a Lux AI 2021 replay page: its viewer has a speed button (1x, 2x, 4x ... 32x) and a play button but no
// "N / M" step counter, so record_replay.js cannot drive it. Sets the speed, presses play, films until "Turn LAST".
// node record_steps.js REPLAY.html OUT_DIR LAST_TURN SPEED_CLICKS MAX_SECONDS
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs');
(async () => {
  const [, , html, outDir, last = '359', clicks = '3', maxSecs = '120'] = process.argv;
  fs.mkdirSync(outDir, { recursive: true });
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: outDir, size: { width: 1280, height: 720 } } });
  const page = await ctx.newPage(); const errors = []; page.on('pageerror', (e) => errors.push(String(e)));
  const t0 = Date.now();
  await page.goto('file://' + path.resolve(html)); await page.waitForTimeout(2500);
  for (let i = 0; i < +clicks; i++) { await page.locator('button[aria-label="rightarrow"]').first().click(); await page.waitForTimeout(150); }
  await page.locator('button.pause-button').first().click();
  const startedAt = (Date.now() - t0) / 1000;
  let turn = 0;
  for (let i = 0; i < +maxSecs * 4; i++) {
    turn = await page.evaluate(() => { const m = document.body.innerText.match(/Turn\s+(\d+)/); return m ? +m[1] : 0; });
    if (turn >= +last) break;
    await page.waitForTimeout(250);
  }
  await page.waitForTimeout(2000);
  const total = (Date.now() - t0) / 1000;
  const v = page.video(); await ctx.close(); await b.close();
  fs.renameSync(await v.path(), path.join(outDir, 'replay.webm'));
  console.log(JSON.stringify({ video: path.join(outDir, 'replay.webm'), started_at_s: +startedAt.toFixed(2), total_s: +total.toFixed(1), last_turn: turn, errors }));
})();
