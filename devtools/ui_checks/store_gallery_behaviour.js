// Store page gallery behaviour (real browser): captions/chapters only with the tutorial, screenshots pause the
// video, the video comes back at the same moment, extra test clips play in the player, arrow keys move the rail.
// Usage: (cd docs && python3 -m http.server 8790) ; node store_gallery_behaviour.js http://127.0.0.1:8790 [game]
const { chromium } = require('playwright');
(async () => {
  const [base, game = 'flightgear'] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1440, height: 1000 } }); const errs = [];
  p.on('pageerror', (e) => errs.push(e.message));
  await p.goto(`${base}/games.html#game=${game}`, { waitUntil: 'load' });
  const s = `.store[data-game="${game}"]`; await p.waitForSelector(s);
  const st = () => p.evaluate((s) => {
    const r = document.querySelector(s), v = r.querySelector('video'), sh = r.querySelector('.store-shot');
    const on = [...r.querySelectorAll('.rail button')].find((x) => x.getAttribute('aria-pressed') === 'true');
    return { selected: on && on.getAttribute('aria-label'), videoHidden: v.hidden, paused: v.paused, t: Math.round(v.currentTime),
             shot: !sh.hidden, captions: [...v.textTracks].map((x) => x.mode).join(','), chapters: r.querySelector('.chapters').style.display !== 'none' };
  }, s);
  const log = async (what) => console.log(what.padEnd(28), JSON.stringify(await st()));
  await log('start');
  await p.click(`${s} .rail button >> nth=1`); await p.waitForTimeout(3000); await log('tutorial');
  await p.evaluate((s) => { document.querySelector(s + ' video').currentTime = 40; }, s); await p.waitForTimeout(500);
  await p.click(`${s} .rail button >> nth=2`); await p.waitForTimeout(500); await log('screenshot');
  await p.click(`${s} .rail button >> nth=0`); await p.waitForTimeout(2500); await log('gameplay');
  await p.click(`${s} .rail button >> nth=1`); await p.waitForTimeout(2500); await log('tutorial again (~40 s?)');
  await p.focus(`${s} .rail button >> nth=0`); await p.keyboard.press('ArrowRight'); await p.keyboard.press('ArrowRight');
  console.log('arrow keys focus on'.padEnd(28), await p.evaluate(() => document.activeElement.getAttribute('aria-label')));
  await p.click(`${s} .fold >> nth=0`); await p.waitForTimeout(300);
  const clips = await p.$$eval(`${s} .clips button`, (bs) => bs.map((x) => x.getAttribute('aria-label')));
  console.log('extra clips'.padEnd(28), JSON.stringify(clips));
  if (clips.length) { await p.click(`${s} .clips button >> nth=0`); await p.waitForTimeout(2000); await log('extra clip'); }
  console.log('page errors:', errs.length ? errs : 'none');
  await b.close();
})();
