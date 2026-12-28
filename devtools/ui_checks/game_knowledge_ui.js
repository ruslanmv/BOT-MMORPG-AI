// Settings → 📚 Game knowledge with a pretend WebClone. Usage: node devtools/ui_checks/game_knowledge_ui.js <repo> <picture folder> [answers.json]
// answers.json (optional): real answers of the plugin {wikis, hits, topics}, to look at real text.
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs');
const [,, repo, out, file] = process.argv;
const real = file ? JSON.parse(fs.readFileSync(file, 'utf8')) : {
  wikis: [{ name: 'test-game', site: 'Test Game Wiki', pages: 1234, license: 'CC-BY-SA', updated: '2026-12-28T12:00:00' }],
  hits: [{ title: 'Blue Flower <img src=x onerror=window.bad=1>', heading: 'Where', text: 'It grows near windmills on high cliffs.', url: 'https://wiki.example/Blue_Flower' }],
  topics: [{ topic: '🌿 Gathering', hits: [{ title: 'Blue Flower', heading: '', text: 'Pick it up with F.', url: 'https://wiki.example/Blue_Flower' }] }] };
(async () => {
  const b = await chromium.launch(); const page = await b.newPage({ viewport: { width: 1360, height: 940 }, deviceScaleFactor: 2 }); const errors = [], bad = [];
  page.on('pageerror', e => errors.push(String(e)));
  const want = (ok, what) => { console.log(ok ? 'ok  ' : 'BAD ', what); if (!ok) bad.push(what); };
  let installed = false, wikis = [], build = { state: 'idle' };
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    const what = p.replace('/premium/knowledge/', '');
    if (what === p) throw new Error('not mocked: ' + p);
    if (what === 'status') {
      if (build.state === 'running' && (build.done += 400) >= 1200) { build = { state: 'done', result: { added_or_changed: 1234 } }; wikis = real.wikis; }
      return installed ? { installed, wikis, build } : { installed };
    }
    if (what === 'build') return (build = { state: 'running', done: 0, total: 1234 });
    if (what === 'search') return { hits: payload.text.includes('nothing') ? [] : real.hits };
    if (what === 'ideas') return { topics: real.topics };
    throw new Error('not mocked: ' + p);
  });
  await page.addInitScript(() => { window.__TAURI__ = { invoke: async (cmd, a) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); return window.__bridge(a.method, a.path, a.payload); }, event: { listen: async () => () => {} } }; });
  await page.goto('file://' + path.join(repo, 'tauri-ui/index.html')); await page.waitForTimeout(600);
  const tab = '[data-settings-tab="knowledge"]';
  await page.click('#btn-open-settings'); await page.waitForTimeout(400);
  want(!(await page.isVisible(tab)), 'without WebClone there is no tab');
  await page.click('#btn-close-settings-x'); installed = true;
  await page.click('#btn-open-settings'); await page.waitForSelector(tab, { state: 'visible' }); await page.click(tab); await page.waitForTimeout(300);
  want(!(await page.isVisible('#kn-ask-card')), 'no questions before a wiki is saved');
  await page.fill('#kn-game', file ? 'Genshin Impact' : 'Test Game'); await page.click('#kn-build'); await page.waitForSelector('#kn-stop', { state: 'visible' });
  await page.waitForFunction(() => document.getElementById('kn-chip').dataset.state === 'ok', null, { timeout: 15000 });
  want((await page.textContent('#kn-build')).includes('what is new'), 'a saved wiki is only updated');
  await page.fill('#kn-question', file ? real.question : 'where is the blue flower'); await page.press('#kn-question', 'Enter'); await page.waitForSelector('.kn-hit');
  want(!(await page.evaluate(() => window.bad)) && !(await page.$('.kn-hit img')), 'wiki text is never HTML');
  want((await page.textContent('#kn-licence')).includes('CC-BY-SA'), 'the licence is shown');
  await page.evaluate(() => { const b = document.querySelector('.kn-hit b, .kn-hit strong') || document.querySelector('.kn-hit').firstChild; b.textContent = b.textContent.replace(/ <img[^>]*>/, ''); });  // the trap has done its job: a clean picture
  const panel = await page.$('.settings-panel'); await page.screenshot({ path: path.join(out, 'game-knowledge.png') });
  await panel.evaluate(p => { p.scrollTop = 1e5; }); await page.waitForTimeout(200); await page.screenshot({ path: path.join(out, 'game-knowledge-2.png') });
  await page.fill('#kn-question', 'nothing'); await page.press('#kn-question', 'Enter'); await page.waitForFunction(() => /Nothing found/.test(document.getElementById('kn-found').textContent));
  await page.click('#kn-ideas'); await page.waitForSelector('#kn-found details'); want((await page.$$('#kn-found details')).length === real.topics.length, 'the plan helper shows its topics');
  console.log('page errors:', errors.length, errors.slice(0, 2)); await b.close(); process.exit(errors.length || bad.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(1); });
