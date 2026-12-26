// Game Library: a second video about a game (Luanti wood player) opens with its own captions; the new CarRacing tutorial shows.
// Usage: (cd docs && python3 -m http.server 8765) & OUT=dir node devtools/ui_checks/library_extra_video_check.js
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1366, height: 900 } });
  const errs = []; p.on('pageerror', (e) => errs.push(String(e)));
  const url = 'http://127.0.0.1:8765/games.html', out = {};
  await p.goto(url + '#game=luanti-look', { waitUntil: 'domcontentloaded' });
  await p.waitForSelector('#store-luanti-look', { timeout: 20000 });
  out.card = await p.$$eval('.game[data-store="luanti-look"] .acts a', (a) => a.map((x) => x.textContent));
  await p.click('#store-luanti-look details.fold summary');
  await p.click('#store-luanti-look .clips button[aria-label*="Chop"]');
  await p.waitForTimeout(6000);
  out.luanti = await p.$eval('#store-luanti-look video', (v) => ({ src: v.src.split('/').slice(-2).join('/'), track: v.querySelector('track').src.split('/').slice(-2).join('/'), cues: v.textTracks[0].cues && v.textTracks[0].cues.length, mode: v.textTracks[0].mode }));
  await p.locator('#store-luanti-look').screenshot({ path: `${process.env.OUT || '.'}/luanti.png` });
  await p.goto(url + '#game=carracing-smooth'); await p.reload({ waitUntil: 'domcontentloaded' });
  await p.waitForSelector('#store-carracing-smooth', { timeout: 20000 });
  out.rail = await p.$$eval('#store-carracing-smooth .rail button', (a) => a.map((x) => x.getAttribute('aria-label')));
  await p.click('#store-carracing-smooth .rail button[aria-label^="Tutorial"]'); await p.waitForTimeout(4000);
  await p.locator('#store-carracing-smooth').screenshot({ path: `${process.env.OUT || '.'}/carracing.png` });
  console.log(JSON.stringify({ ...out, errors: errs }, null, 1));
  await b.close();
})();
