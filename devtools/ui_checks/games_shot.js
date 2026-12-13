const { chromium } = require('playwright');
(async () => {
  const [base, out] = process.argv.slice(2);
  const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1360, height: 900 } });
  const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('requestfailed', r => { if (!r.url().startsWith('https://')) errs.push('failed ' + r.url()); });
  await p.goto(base + '/games.html', { waitUntil: 'load' }); await p.waitForTimeout(1500);
  await p.evaluate(() => document.querySelectorAll('.reveal').forEach(e => e.classList.add('visible')));
  await p.screenshot({ path: out + '/games-full.png', fullPage: true });
  await p.click('.chip[data-f="flying"]'); await p.waitForTimeout(300);
  console.log('flying cards:', await p.$$eval('.game:not([hidden]) h4', h => h.map(x => x.textContent)));
  const broken = await p.$$eval('img', ims => ims.filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src')));
  console.log('broken images:', broken);
  await p.goto(base + '/index.html', { waitUntil: 'load' }); await p.waitForTimeout(800);
  await p.evaluate(() => document.querySelectorAll('.reveal').forEach(e => e.classList.add('visible')));
  const sec = await p.$('#library'); await sec.scrollIntoViewIfNeeded(); await p.waitForTimeout(500);
  await sec.screenshot({ path: out + '/home-library-section.png' });
  await p.click('#library a.btn'); await p.waitForTimeout(800); console.log('home button ->', p.url().split('/').pop());
  console.log('errors', errs); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
