// Premium AutoTeach -> "To play the game": every state of the screen, from teaching to ▶ Play, with pretend answers
// from the backend (no game, no keys, no training). Prints what a player reads and saves one picture per state.
// Usage: OUT=<dir> node devtools/ui_checks/teach_play_ui.js <sidecar-url> <token> <repo-root>
//        (sidecar: python devtools/ui_checks/play_sidecar.py <data root> <token> <port>)
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
const T = Date.now() / 1000;
const rec = { id: 'me-elder-tale-20261224-191236', game: 'Elder Tale', created: T - 90000, minutes: 12.4, layout: 'mmorpg', selection: null };
const old = { id: 'me-my-racing-game-20261220-101500', game: 'My racing game', created: T - 400000, minutes: 5, layout: 'wasd', selection: {} };
const check = {
  W: { kind: 'hold', you: 1900, ai: 1860, right: 1790, f1: 0.95 }, LMB: { kind: 'tap', you: 64, ai: 60, right: 55, f1: 0.89 },
  'RMB:hold': { kind: 'hold', you: 420, ai: 390, right: 335, f1: 0.83 }, 1: { kind: 'tap', you: 210, ai: 205, right: 180, f1: 0.87 },
  2: { kind: 'tap', you: 96, ai: 90, right: 61, f1: 0.66 }, E: { kind: 'tap', you: 14, ai: 9, right: 5, f1: 0.43 },
  Tab: { kind: 'tap', you: 22, ai: 30, right: 6, f1: 0.23 },
};
const aim = { clicks: 78, right_place: 0.91, always_same_place: 0.12 }, too_rare = { G: 3, F5: 1 };
const ai = { ref: 'mmo:mmorpg-20261224-201500', game: 'Elder Tale', created: T - 80000, score: 0.86, baseline: 0.54, keys: ['W', '1'], window: 'Elder Tale', layout: 'mmorpg', dataset_id: rec.id, check, too_rare, aim };
const plan = { plan: { kind: 'mmorpg_imitation.v2', datasets: [rec.id, 'b'], pictures: 7440, epochs: 12, effort: 'balanced' }, plan_hash: 'x' };
const me = (more) => ({ teacher: 'me', phase: 'idle', busy: false, mmo: { phase: 'idle' }, run: { state: 'idle' }, mine: [], ...more });
const recorded = { phase: 'recorded', dataset_id: rec.id, game: 'Elder Tale', layout: 'mmorpg', frames: 7440, window: { title: 'Elder Tale' } };
const trained = { phase: 'trained', accepted: true, dataset_id: rec.id, bundle: 'C:\\x\\mmorpg-20261224-201500', test: { micro_f1: 0.86 }, baseline: { micro_f1: 0.54 }, keys: check, too_rare, aim };
const training = { phase: 'training', dataset_id: rec.id, progress: { stage: 'training', epoch: 5, epochs: 12, share: 0.38, left_s: 540, device: 'cuda' } };
let status = me(), lib = { recordings: [], ais: [] }; const sent = [];
let barNow = { state: 'idle' };
const ok = (body) => ({ ok: true, body: JSON.stringify(body) });
const intercept = async (method, p, payload) => {
  if (!p.startsWith('/premium/play/')) return null;
  if (method === 'POST') sent.push([p, payload]);
  if (p === '/premium/play/teach/status') return ok(status);
  if (p === '/premium/play/teach/library') return ok(lib);
  if (p === '/premium/play/teach/bar') { // the picture: any screenshot of a game (BAR_PICTURE=file.png)
    if (payload.box) barNow = { state: 'saved', saved: { key: payload.key, at: payload.at } };
    else if (!payload.ask) barNow = { state: 'ready', picture: 'data:image/png;base64,' + (process.env.BAR_PICTURE ? require('fs').readFileSync(process.env.BAR_PICTURE).toString('base64') : 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==') };
    return ok({ keys: ['1', '5', 'Q'], saved: null, ...barNow }); }
  if (p === '/premium/play/status') return ok({ state: 'idle' });
  if (p === '/premium/play/teach/mmo_plan') return ok(plan);
  if (p === '/premium/play/teach/mmo_train') status = me({ ...recorded, mmo: training });
  if (p === '/premium/play/teach/delete') { lib = { ...lib, recordings: lib.recordings.filter((r) => r.id !== payload.id) }; return ok(lib); }
  return ok(status);
};
const STATES = [
  ['1-start', me(), { recordings: [], ais: [] }],
  ['2-countdown', me({ phase: 'countdown', busy: true }), null],
  ['3-recording', me({ phase: 'recording', busy: true, game: 'Elder Tale', layout: 'mmorpg', done: 1450, total: 6000, window: { title: 'Elder Tale - Amberfall' }, keys: { W: 700, 1: 60, LMB: 31, RMB: 25, E: 4 } }), null],
  ['4-recording-paused', me({ phase: 'recording', busy: true, game: 'Elder Tale', layout: 'mmorpg', done: 1500, total: 6000, paused: 'your game window is not in front', window: { title: 'Elder Tale' }, keys: { W: 700 } }), null],
  ['5-black-picture', me({ phase: 'error', error: 'The picture of your game is black. Set the game to "borderless" or "windowed" in its video settings, then record again.' }), null],
  ['6-recorded', me(recorded), { recordings: [rec, old], ais: [] }],
  ['7-plan', me(recorded), null, async (page) => { await page.click('text=Show the training plan'); await page.waitForSelector('text=Approve and train'); }],
  ['8-training', me(recorded), null, async (page) => { await page.click('text=Approve and train'); await page.waitForSelector('text=Training: 38%'); }],
  ['9-check-and-play', me({ ...recorded, mmo: trained }), { recordings: [rec, old], ais: [ai] }],
  ['10-not-yet', me({ ...recorded, mmo: { ...trained, accepted: false, bundle: null, test: { micro_f1: 0.49 }, aim: null } }), null],
  ['11-playing', me({ ...recorded, mmo: trained, run: { state: 'running', move: 'W + RMB:hold + 1', stop_key: 'F9', practice: false } }), null],
  ['11b-stuck', me({ ...recorded, mmo: trained, run: { state: 'running', move: 'S', note: 'stuck: trying another way', stuck_times: 1, stop_key: 'F9', practice: false } }), null],
  ['11c-unstuck-switch', me({ ...recorded, mmo: trained, run: { state: 'stopped', why: 'time limit reached', stuck_times: 2, summary: { ai_s: 1130, you_s: 64, away_s: 6, takeovers: 4, stuck: 2, potions: 3 } } }), null, async (page) => {
    const start = () => page.click('text=Practice (presses nothing)').then(() => page.waitForTimeout(300)).then(() => sent.filter((x) => x[0].endsWith('/teach/run')).pop()[1].unstuck);
    const before = await start(); await page.check('label:has-text("Get unstuck") input'); console.log('   Get unstuck sent: before the tick', before, '| after', await start()); }],
  ['11d-potion', me({ ...recorded, mmo: trained }), null, async (page) => {
    await page.check('label:has-text("Drink a potion") input'); await page.click('text=Show it my health bar'); await page.waitForSelector('.tp-barpic img');
    await page.waitForTimeout(300); const r = await (await page.$('.tp-barpic img')).boundingBox(); const at = (x, y) => [r.x + r.width * x, r.y + r.height * y];
    await page.mouse.move(...at(0.011, 0.004)); await page.mouse.down(); await page.mouse.move(...at(0.1, 0.02)); await page.mouse.move(...at(0.175, 0.035)); await page.mouse.up(); await page.waitForTimeout(200);
    await (await page.$('.tp-step.now')).screenshot({ path: `${S}teach-potion-draw.png` });
    await page.click('text=Save'); await page.waitForSelector('text=Presses 5 below 50% health'); console.log('   potion box sent:', JSON.stringify(sent.filter((x) => x[0].endsWith('/teach/bar')).find((x) => x[1].box)[1])); }],
  ['12-practice', me({ ...recorded, mmo: trained, run: { state: 'running', move: 'LMB', stop_key: 'F9', practice: true } }), null],
  ['13-you-took-over', me({ ...recorded, mmo: trained, run: { state: 'paused', why: 'you are playing', stop_key: 'F9' } }), null],
];
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1280, height: 1700 }, dsf: 1, intercept, localStorage: { selected_game_preset: 'elder_tale' } });
  const show = async () => {
    await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel', { timeout: 30000 });
    const start = await page.$('text=Get started →'); if (start) { await start.click(); await page.waitForTimeout(300); }
    const back = await page.$('.pm-back'); if (back) { await back.click(); await page.waitForTimeout(200); }
    await page.waitForSelector('.pm-goal-card', { timeout: 30000 });
    await page.click('[data-goal="play"]'); await page.waitForSelector('.tp-step', { timeout: 30000 }); await page.waitForTimeout(500);
  };
  for (const [name, s, l, act] of STATES) {
    status = s; if (l) lib = l;
    await show();
    if (act) { await act(page); await page.waitForTimeout(400); }
    const line = await page.textContent('.ms-msg'); if (line) console.log(`   (message: ${line})`);
    const box = await page.$('.pm-panel:has(.tp-step), #premium-root');
    await box.screenshot({ path: `${S}teach-${name}.png` });
    console.log(`== ${name}\n` + (await page.$$eval('.tp-step.now', (x) => x.map((e) => '   ' + e.innerText.replace(/\s*\n\s*/g, ' | ')).join('\n'))).slice(0, 700));
  }
  console.log('the approved plan was sent with its hash:', JSON.stringify((sent.find((x) => x[0].endsWith('/mmo_train')) || [])[1] || null).slice(-24));
  // the list: train with an older recording, delete one (asks first)
  await page.click('.tp-lib >> text=Delete >> nth=-1'); await page.waitForSelector('text=Yes, delete'); await page.click('text=Yes, delete'); await page.waitForTimeout(300);
  console.log('deleted:', JSON.stringify(sent.filter((x) => x[0].endsWith('/delete'))), 'left:', lib.recordings.length);
  await page.setViewportSize({ width: 760, height: 900 }); await page.waitForTimeout(300);
  console.log('wider than the window:', await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1));
  await page.screenshot({ path: `${S}teach-14-narrow.png`, fullPage: true });
  console.log('page errors:', JSON.stringify(errors));
  await b.close();
})();
