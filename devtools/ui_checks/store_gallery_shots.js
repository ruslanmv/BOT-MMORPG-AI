// Game Library store pages: screenshots at desktop / tablet / phone + gallery facts, for review.
// Usage: (cd docs && python3 -m http.server 8790) ; node store_gallery_shots.js http://127.0.0.1:8790 OUT_DIR PREFIX game1,game2,...
const { chromium } = require('playwright');
(async () => {
  const [base, out, prefix, games] = process.argv.slice(2);
  const b = await chromium.launch(); const errs = [];
  const sizes = [['desktop', { width: 1440, height: 1000 }], ['tablet', { width: 900, height: 1100 }], ['phone', { width: 390, height: 900 }]];
  for (const id of games.split(',')) for (const [name, vp] of sizes) {
    const p = await b.newPage({ viewport: vp }); p.on('pageerror', (e) => errs.push(id + ': ' + e.message));
    await p.goto(`${base}/games.html#game=${id}`, { waitUntil: 'load' });
    await p.waitForSelector(`.store[data-game="${id}"]`, { timeout: 20000 });
    await p.waitForTimeout(1500);
    const store = p.locator(`.store[data-game="${id}"]`);
    await store.scrollIntoViewIfNeeded();
    const info = await p.evaluate((gid) => {
      const s = document.querySelector(`.store[data-game="${gid}"]`);
      const items = [...s.querySelectorAll('.rail button, .strip button')].map((x) => x.getAttribute('aria-label') || x.innerText.replace(/\n+/g, ' / '));
      return { items, pageOverflowX: document.documentElement.scrollWidth > window.innerWidth };
    }, id);
    console.log(prefix, id, name, JSON.stringify(info));
    await p.evaluate(() => { const h = document.querySelector('nav'); if (h) h.style.visibility = 'hidden'; });  // fixed menu would cover the shot
    await store.screenshot({ path: `${out}/${prefix}-${id}-${name}.png` });
    await p.close();
  }
  console.log('page errors:', errs.length ? errs : 'none');
  await b.close();
})();
