// Clicks EVERY library thumbnail in a real browser with normal autoplay rules: the tutorial (or gameplay, if there is no
// tutorial) must start by itself, with sound on. Also checks the silent preview when the mouse rests on a card.
// Serve docs at localhost:8080, then: node devtools/ui_checks/all_thumbnails_playback.js [part] [parts]
const { chromium } = require('playwright'); const fs = require('fs'); const path = require('path');
const games = JSON.parse(fs.readFileSync(path.join(__dirname, '../../docs/games/catalog.json'))).games;
const part = +(process.argv[2] || 0), parts = +(process.argv[3] || 1), base = process.env.BASE || 'http://127.0.0.1:8080';
(async () => {
  const b = await chromium.launch({ args: ['--autoplay-policy=user-gesture-required'] }); const page = await b.newPage({ viewport: { width: 1360, height: 900 } });
  await page.goto(base + '/games.html'); await page.waitForSelector('#readyShelf[data-rendered]');
  const ids = await page.$$eval('#readyShelf [data-store]', a => a.map(x => x.dataset.store)); const bad = []; let done = 0, tutorials = 0;
  for (const id of ids.filter((_, i) => i % parts === part)) {
    const g = games.find(x => x.id === id), short = g.title.split(/:| \(/)[0];
    await page.goto(base + '/games.html'); await page.waitForSelector('#readyShelf[data-rendered]');
    await page.fill('#search', short); const tile = page.locator(`#readyShelf [data-store="${id}"] .tile`);
    try {
      await tile.click({ timeout: 5000 });
      await page.waitForFunction(() => { const v = document.querySelector('.store-video'); return v && !v.paused && !v.muted && v.volume > 0 && v.currentTime > 0.2; }, null, { timeout: 20000 });
      const clip = new URL(page.url()).searchParams.get('clip'); if (clip !== (g.tutorial ? 'tutorial' : 'gameplay')) bad.push(id + ': plays ' + clip);
      if (g.tutorial) tutorials++; done++;
    } catch (e) { const v = await page.evaluate(() => { const v = document.querySelector('.store-video'); return v && { src: v.src.slice(-60), paused: v.paused, muted: v.muted, t: v.currentTime, err: v.error && v.error.code }; }); bad.push(id + ': ' + JSON.stringify(v) + ' ' + String(e).slice(0, 60)); }
  }
  if (part === 0) {
    await page.goto(base + '/games.html'); await page.waitForSelector('#readyShelf[data-rendered]'); await page.locator('#readyShelf .cover').first().hover();
    await page.waitForFunction(() => { const v = document.querySelector('.peek'); return v && v.muted && v.currentTime > 0; }, null, { timeout: 15000 }).catch(() => bad.push('no hover preview'));
    if (process.env.OUT) await page.screenshot({ path: process.env.OUT + '/hover.png' });
    await page.mouse.move(2, 2); await page.waitForTimeout(300); if (await page.$('.peek')) bad.push('preview does not stop');
  }
  console.log(JSON.stringify({ part, started_with_sound: done, tutorials, problems: bad })); await b.close(); process.exitCode = bad.length ? 1 : 0;
})();
