// Every game card on the library (all pages), roadmap, planned games and "Up next" must show a real picture: loaded, and
// not almost one flat colour. Serve docs at 127.0.0.1:8080, then: node devtools/ui_checks/every_card_has_a_picture.js
const { chromium } = require('playwright'); const base = process.env.BASE || 'http://127.0.0.1:8080';
(async () => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1440, height: 900 } }); const bad = [], seen = [];
  const look = async (where, sel) => {
    const rows = await page.$$eval(sel, async (cards) => Promise.all(cards.filter((c) => !c.closest('[hidden]') || c.closest('#readyShelf')).map(async (c) => {
      const name = (c.querySelector('h3,h4') || c).textContent.trim(), img = c.querySelector('img');
      if (!img) return { name, why: 'no picture' };
      img.loading = 'eager'; try { await img.decode(); } catch (e) { /* judged below */ }
      if (!img.naturalWidth || img.hidden || img.closest('.img[hidden]')) return { name, why: 'broken ' + img.src };
      const k = document.createElement('canvas'); k.width = 32; k.height = 18; const x = k.getContext('2d'); x.drawImage(img, 0, 0, 32, 18);
      const d = x.getImageData(0, 0, 32, 18).data, l = []; for (let i = 0; i < d.length; i += 4) l.push((d[i] + d[i + 1] + d[i + 2]) / 3);
      const mean = l.reduce((a, v) => a + v) / l.length, sd = Math.sqrt(l.reduce((a, v) => a + (v - mean) ** 2, 0) / l.length);
      return { name, src: (img.currentSrc || img.src).replace(/.*\/images\//, ''), mean: Math.round(mean), sd: Math.round(sd), w: img.naturalWidth, why: sd < 3 ? 'almost blank' : '' };
    })));
    rows.forEach((r) => { seen.push({ where, ...r }); if (r.why) bad.push({ where, ...r }); });
    console.log(where, rows.length, 'cards,', rows.filter((r) => r.why).length, 'without a good picture');
  };
  await page.goto(base + '/games.html'); await page.waitForSelector('#readyShelf[data-rendered]'); await page.waitForTimeout(500);
  await look('library', '#readyShelf article'); await look('library: coming soon', '#soonShelf article');
  await page.goto(base + '/games.html?watch=flightgear'); await page.waitForSelector('.next .cover'); await look('up next', '.next article');
  await page.goto(base + '/roadmap.html'); await page.waitForTimeout(1500);
  for (const id of ['available', 'in_development', 'coming_next', 'completed', 'planned']) await look('roadmap: ' + id, `#${id} .cap, #${id} .poster`);
  await page.goto(base + '/planned.html'); await look('planned games', '.poster');
  console.log(JSON.stringify(bad, null, 1)); if (process.env.OUT) require('fs').writeFileSync(process.env.OUT, JSON.stringify(seen));
  await b.close(); process.exitCode = bad.length ? 1 : 0;
})();
