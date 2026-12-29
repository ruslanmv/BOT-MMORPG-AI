// Premium AutoTeach -> To read the missions: every state of the screen (pretend answers, no hardware).
// Usage: OUT=<dir> node devtools/ui_checks/mission_reader_ui.js <sidecar-url> <token> <repo-root>
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
const ok = (b) => ({ ok: true, body: JSON.stringify(b) });
let s = { state: 'idle', source: { kind: 'card', name: 'Elgato 4K X' }, model: '' }; const sent = [];
const intercept = async (m, p, b) => {
  if (!p.startsWith('/premium/mission/')) return null;
  if (m === 'POST') sent.push(p + ' ' + JSON.stringify(b));
  if (p.endsWith('/start') && s.model === 'net-model' && !b.online) return { ok: false, body: JSON.stringify({ detail: 'net-model runs on the internet, not on this PC.' }) };
  if (p.endsWith('/start')) s = Object.assign({}, s, { state: 'reading', pictures: 14, seconds: 3.2, mission: 'A test mission', objective: 'Go to the pier', said: ['Hurry up!', '<b>not HTML</b>'], done: ['Get in the car'], scene: 'driving', button: null });
  if (p.endsWith('/stop')) s = Object.assign({}, s, { state: 'stopped' });
  return ok(s);
};
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1280, height: 900 }, dsf: 1, intercept });
  await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel', { timeout: 30000 });
  const go = await page.$('text=Get started →'); if (go) await go.click();
  await page.waitForSelector('.pm-goal-card', { timeout: 30000 });
  await page.screenshot({ path: S + 'mr-0-goal.png' });
  await page.click('[data-goal="missions"]'); await page.waitForTimeout(700);
  const start = () => page.locator('.ms-btn', { hasText: 'Start reading' });
  console.log('start is off without a model:', await start().isDisabled());
  s.model = 'my-vision-model'; await page.click('.pm-back'); await page.click('[data-goal="missions"]'); await page.waitForTimeout(700);
  await page.screenshot({ path: S + 'mr-1-ready.png' });
  await start().click(); await page.waitForTimeout(700); await page.screenshot({ path: S + 'mr-2-reading.png' });
  console.log('game text stays text:', (await page.locator('.mr-board b').count()) === 0);
  await page.locator('.ms-btn--stop').click(); await page.waitForTimeout(500);
  s = { state: 'idle', source: { kind: 'window' }, model: 'my-vision-model' }; await page.click('.pm-back'); await page.click('[data-goal="missions"]'); await page.waitForTimeout(600);
  await page.fill('#mr-window', 'My game'); await start().click(); await page.waitForTimeout(300);
  await page.locator('.ms-btn--stop').click(); await page.waitForTimeout(300); s.model = 'net-model'; await page.click('.pm-back'); await page.click('[data-goal="missions"]'); await page.waitForTimeout(500);
  await start().click(); await page.waitForSelector('#mr-yes'); await page.screenshot({ path: S + 'mr-3-online.png' });
  await page.click('#mr-yes'); await page.waitForTimeout(400);
  console.log(sent.join(' | '), '| page errors:', JSON.stringify(errors)); await b.close();
})();
