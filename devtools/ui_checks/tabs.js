const { open } = require('./bridge.js');
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { dsf: 1, viewport: { width: 1280, height: 800 } });
  const tabs = ['dashboard', 'wizard', 'teach', 'train', 'models', 'run', 'strategist', 'premium'];
  for (const t of tabs) {
    await page.click(`[data-tab="${t}"]`); await page.waitForTimeout(700);
    const vis = await page.evaluate((t) => { const el = document.getElementById('tab-' + t); return el && getComputedStyle(el).display !== 'none' && el.offsetHeight > 50; }, t);
    const head = await page.evaluate((t) => { const el = document.getElementById('tab-' + t); const h = el && el.querySelector('h1,h2,h3'); return h ? h.textContent.trim().slice(0, 60) : ''; }, t);
    await page.screenshot({ path: `${__dirname}/shots/tab-${t}.png` });
    console.log(t.padEnd(11), vis ? 'shows' : 'NOT SHOWN', '|', head);
  }
  console.log('page errors:', errors.length ? errors : 'none'); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
