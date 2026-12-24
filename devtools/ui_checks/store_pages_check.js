// Game Library store pages in Chromium: tutorial/gameplay rail, text, page errors, one screenshot each.
// cd docs && python3 -m http.server 8797 &   then:  GAMES=0ad-bot,starcraft2-bot OUT=/tmp node devtools/ui_checks/store_pages_check.js
const { chromium } = require('playwright');
(async () => {
  const b = await chromium.launch(); const out = {};
  for (const id of (process.env.GAMES || '0ad-bot,flightgear-play,starcraft2-bot').split(',')) {
    const p = await b.newPage({viewport: {width: 1366, height: 900}}); const errs = [];
    p.on('pageerror', e => errs.push(String(e)));
    await p.goto((process.env.BASE || 'http://127.0.0.1:8797') + '/games.html#game=' + id, {waitUntil: 'load'}); await p.waitForTimeout(5000);
    out[id] = await p.evaluate(() => ({text: (document.querySelector('.store') || document.body).innerText.slice(0, 260).replace(/\n/g, ' | '),
      rail: [...document.querySelectorAll('.store .rail button')].map(x => x.innerText.replace(/\n/g, ' ')).slice(0, 8)}));
    out[id].errors = errs;
    await p.screenshot({path: `${process.env.OUT || '.'}/store-${id}.png`});
  }
  console.log(JSON.stringify(out, null, 1)); await b.close();
})();
