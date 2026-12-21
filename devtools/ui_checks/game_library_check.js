const { chromium, devices } = require('playwright');
(async () => {
  const b = await chromium.launch();
  for (const [name, ctxOpts] of [['desktop', { viewport: { width: 1366, height: 900 }, deviceScaleFactor: 2 }], ['phone', devices['iPhone 13']]]) {
    const ctx = await b.newContext(ctxOpts);
    const p = await ctx.newPage();
    const errs = [];
    p.on('pageerror', (e) => errs.push(String(e)));
    p.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
    await p.goto('http://127.0.0.1:8765/games.html', { waitUntil: 'networkidle' });
    await p.waitForSelector('#readyShelf[data-rendered="catalog"]', { timeout: 20000 });
    const cards = await p.$$eval('#readyShelf .game', (a) => a.length);
    const counts = await p.$$eval('#readyShelf .game .count', (a) => a.map((x) => x.textContent));
    await p.$eval('#library', (e) => e.scrollIntoView());
    await p.waitForTimeout(800);
    await p.screenshot({ path: `${process.env.OUT || "."}/lib-${name}.png` });
    await p.click('#readyShelf .game[data-store="vizdoom-monster"] h4 a');
    await p.waitForSelector('#store-vizdoom-monster', { timeout: 10000 });
    await p.waitForTimeout(1500);
    const strip = await p.$$eval('#store-vizdoom-monster .strip button', (a) => a.map((x) => x.textContent.trim()));
    await p.screenshot({ path: `${process.env.OUT || "."}/store-${name}.png` });
    // filter: strategy only
    await p.click('.chip[data-f="strategy"]');
    const visible = await p.$$eval('#readyShelf .game', (a) => a.filter((x) => !x.hidden).map((x) => x.dataset.store));
    console.log(JSON.stringify({ name, cards, counts: counts.slice(0, 3), strip, strategy: visible, errors: errs.slice(0, 5) }));
    await ctx.close();
  }
  await b.close();
})();
