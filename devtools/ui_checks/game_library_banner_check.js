const { chromium, devices } = require('playwright');
(async () => {
  const b = await chromium.launch();
  for (const [name, o] of [['desktop', { viewport: { width: 1366, height: 900 }, deviceScaleFactor: 2 }], ['phone', devices['iPhone 13']]]) {
    const ctx = await b.newContext(o); const p = await ctx.newPage(); const errs = [];
    p.on('pageerror', (e) => errs.push(String(e))); p.on('console', (m) => { if (m.type() === 'error') errs.push(m.text()); });
    await p.goto('http://127.0.0.1:8765/games.html', { waitUntil: 'networkidle' });
    await p.waitForSelector('#featuredBanner', { timeout: 20000 });
    await p.$eval('#featuredBanner', (e) => e.scrollIntoView({ block: 'start' }));
    await p.mouse.move(5, 5);
    const t1 = await p.$eval('#featuredBanner h3', (e) => e.textContent);
    await p.waitForTimeout(800);
    await p.screenshot({ path: `${process.env.OUT}/banner-${name}.png` });
    await p.waitForTimeout(6500);
    const t2 = await p.$eval('#featuredBanner h3', (e) => e.textContent);
    await p.click('#featuredBanner .bn-nav.next');
    const t3 = await p.$eval('#featuredBanner h3', (e) => e.textContent);
    const dots = await p.$$eval('#featuredBanner .bn-dots button', (a) => a.length);
    await p.goto('http://127.0.0.1:8765/games.html#game=widelands-world', { waitUntil: 'networkidle' });
    await p.waitForSelector('#store-widelands-world');
    const strip = await p.$$eval('#store-widelands-world .strip button', (a) => a.map((x) => x.textContent.trim().slice(0, 14)));
    const shotBtn = (await p.$$('#store-widelands-world .strip button'))[2];
    await shotBtn.click(); await p.waitForTimeout(700);
    const shotShown = await p.$eval('#store-widelands-world .store-shot', (e) => !e.hidden && e.naturalWidth > 0);
    await p.$eval('#store-widelands-world', (e) => e.scrollIntoView({ block: 'start' }));
    await p.waitForTimeout(400);
    await p.screenshot({ path: `${process.env.OUT}/store-shots-${name}.png` });
    console.log(JSON.stringify({ name, first: t1, after6s: t2, afterNext: t3, dots, strip, shotShown, errors: errs.slice(0, 4) }));
    await ctx.close();
  }
  await b.close();
})();
