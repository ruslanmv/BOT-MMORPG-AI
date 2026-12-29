// Records the real app for the beginner videos (docs/video-handoff/how-to-series.md), as the AI Video Studio asked for it:
// 1280x720 page at scale 1.5 = 1920x1080, 30 pictures a second, 1.5 s still before and 2 s after every click, no cuts, and
// events.json with [{t, name, action, box (video pixels), text}].
// Needs an X display of 1920x1080 and a running play_sidecar.py on the SAME display (▶ Play opens the game's window there).
// SCENE=train films video 4 instead: "Train with it", the plan, a real training and its score.
// DISPLAY=:95 OUT=folder node devtools/ui_checks/howto_record.js SIDECAR_URL TOKEN REPO_ROOT "FlightGear" [play seconds]
const { chromium } = require('playwright'); const path = require('path'); const fs = require('fs'); const { spawn } = require('child_process');
(async () => {
  const [sidecar, token, repo, game, playS] = process.argv.slice(2); const OUT = process.env.OUT || '/tmp/ui-checks'; const K = 1.5;
  fs.mkdirSync(OUT, { recursive: true });
  const url = 'file://' + path.join(repo, 'tauri-ui/index.html'); const profile = fs.mkdtempSync(path.join(OUT, 'profile-'));
  // --app: a window without tabs and address bar
  const b = await chromium.launchPersistentContext(profile, { headless: false, viewport: null, ignoreDefaultArgs: ['--enable-automation'], args: ['--app=' + url, '--kiosk', '--force-device-scale-factor=1.5', '--window-position=0,0', '--window-size=1280,720', '--no-sandbox', '--hide-scrollbars', '--test-type'] });
  const page = b.pages()[0] || await b.waitForEvent('page'); const errors = []; page.on('pageerror', e => errors.push(String(e)));
  await page.exposeFunction('__bridge', async (method, p, payload) => {
    const r = await fetch(sidecar + p, { method, headers: { 'x-auth-token': token, 'content-type': 'application/json' }, body: method === 'GET' || method === 'DELETE' ? undefined : JSON.stringify(payload || {}) });
    return { ok: r.ok, body: await r.text() };
  });
  // the game chosen on the Dashboard: a free one, no commercial game may be in a public video
  await page.addInitScript(id => { localStorage.setItem('selected_game_preset', id); }, game.toLowerCase().replace(/[^a-z0-9]+/g, '_'));
  await page.addInitScript(() => { window.__TAURI__ = { invoke: async (cmd, a) => { if (cmd !== 'premium_api') throw new Error('not mocked: ' + cmd); const r = await window.__bridge(a.method, a.path, a.payload); if (!r.ok) throw new Error(r.body); return JSON.parse(r.body); }, event: { listen: async () => () => {} }, shell: { open: async () => {} } }; });
  await page.goto(url); await page.waitForTimeout(1500);
  // the start-up chip goes away by itself in the real app; a mouse pointer the film can see (the test mouse has none)
  await page.addStyleTag({ content: '#sidecar-status-chip{display:none!important}' });
  await page.evaluate(() => { const c = document.createElement('div'); c.id = 'film-pointer'; c.style.cssText = 'position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;transition:transform .7s ease-in-out;transform:translate(640px,420px)';
    c.innerHTML = '<svg width="22" height="28" viewBox="0 0 22 28"><path d="M2 2v20l5-5 4 9 4-2-4-8h7z" fill="#fff" stroke="#111" stroke-width="1.6"/></svg>'; document.body.appendChild(c); });
  const size = await page.evaluate(() => [innerWidth, innerHeight, devicePixelRatio]); console.log('page', size);
  const ff = spawn('ffmpeg', ['-loglevel', 'error', '-y', '-f', 'x11grab', '-draw_mouse', '0', '-framerate', '30', '-video_size', '1920x1080', '-i', process.env.DISPLAY, '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '14', '-pix_fmt', 'yuv420p', path.join(OUT, 'app.mp4')], { stdio: ['pipe', 'inherit', 'inherit'] });
  await page.waitForTimeout(1200); const t0 = Date.now(); const events = []; const now = () => Math.round((Date.now() - t0) / 10) / 100;
  const note = (name, action, box, text) => { events.push({ t: now(), name, action, box: box && [box.x, box.y, box.width, box.height].map(v => Math.round(v * K)), text }); console.log(now(), name, action, text || ''); };
  const text = async el => (await el.textContent()).replace(/\s+/g, ' ').trim();
  const show = async (name, el, ms = 2500) => { note(name, 'show', await el.boundingBox(), (await text(el)).slice(0, 120)); await page.waitForTimeout(ms); };
  const click = async (name, el) => {
    await el.scrollIntoViewIfNeeded(); await page.waitForTimeout(300); const box = await el.boundingBox(); const t = await text(el);
    await page.evaluate(([x, y]) => { document.getElementById('film-pointer').style.transform = `translate(${x}px,${y}px)`; }, [box.x + box.width / 2, box.y + box.height / 2]);
    await page.waitForTimeout(1500); note(name, 'click', box, t); await el.click(); await page.waitForTimeout(2000);
  };
  // SCENE=train: video 4. A recording that is already in the data folder is trained for real, then its score is shown.
  if (process.env.SCENE === 'train') {
    const now4 = () => page.locator('.tp-step.now').last();
    await click('open_premium', page.locator('[data-tab="premium"]').first());
    await page.waitForSelector('#premium-root .pm-panel', { timeout: 30000 });
    if (await page.locator('text=Get started →').count()) await click('get_started', page.locator('text=Get started →').first());
    await click('goal_play', page.locator('[data-goal="play"]').first());
    await page.waitForSelector('.tp-lib', { timeout: 30000 });
    await click('train_with_it', page.locator('.tp-row', { hasText: game }).locator('button', { hasText: 'Train with it' }).first());
    await page.locator('.tp-field select').last().selectOption('quick').catch(() => {});
    await click('show_plan', page.locator('button', { hasText: 'Show the training plan' }).first());
    await page.waitForSelector('text=Approve and train', { timeout: 30000 });
    await show('the_plan', now4(), 4000);
    await click('approve_click', page.locator('button', { hasText: 'Approve and train' }).first());
    await page.evaluate(() => { document.getElementById('film-pointer').style.transform = 'translate(1180px,640px)'; }); // not on the score
    note('training', 'wait_start'); let seen = false;
    for (let i = 0; i < 1500; i++) {
      if (!seen && await page.locator('text=/Training: [1-9]/').count()) { seen = true; await show('training_progress', now4(), 4000); }
      if (await page.locator('.tp-pass, .tp-fail').count()) break;
      if (await page.locator('.tp-step .ms-msg.bad').count()) { console.log('ERROR', await page.locator('.tp-step .ms-msg.bad').first().textContent()); break; }
      await page.waitForTimeout(500);
    }
    note('training', 'wait_end'); await page.waitForTimeout(1500);
    const verdict = page.locator('.tp-pass, .tp-fail').first(); await verdict.scrollIntoViewIfNeeded(); await page.waitForTimeout(800);
    await show('verdict', verdict, 5000);
    const why = page.locator('.tp-step', { has: page.locator('.tp-pass, .tp-fail') }).locator('p.ms-dim').first(); await show('comparison', why, 5000);
    if (await page.locator('.tp-keys').count()) { const k = page.locator('.tp-keys').first(); await k.scrollIntoViewIfNeeded(); await show('key_by_key', k, 5000); }
  } else {
  const card = () => page.locator('.ms-card:not(.ms-skel)', { has: page.locator('h4', { hasText: game }) }).first();
  await page.waitForTimeout(2000);
  await click('open_modelhub', page.locator('[data-tab="models"]').first());
  await click('open_download_models', page.locator('[data-sub="store"]').first());
  await page.waitForSelector('.ms-card:not(.ms-skel)', { timeout: 60000 }); await page.waitForTimeout(1500);
  await click('filter_runnable', page.locator('.ms-chip', { hasText: 'Runnable' }).first());
  await card().scrollIntoViewIfNeeded(); await show('the_card', card());
  await click('download_click', card().locator('button', { hasText: 'Download' }).first());
  note('download', 'wait_start');
  await page.waitForFunction(() => /AI downloaded|Restart|could|error/i.test(document.getElementById('ms-live')?.textContent || ''), null, { timeout: 180000 });
  note('download', 'wait_end'); await show('downloaded', page.locator('#ms-live'), 1500);
  if (await card().locator('.ms-btn--play').count()) {
    await click('play_click', card().locator('.ms-btn--play').first());
    const need = page.locator('[role="dialog"]').last(); // MISSING=1: the game is not installed, film the "get the game" box and stop
    if (process.env.MISSING) { await show('get_the_game', need, 6000); }
    else {
    note('game_starts', 'wait_start');
    await page.waitForFunction(() => !!document.querySelector('.ms-btn--stop'), null, { timeout: 60000 }).catch(() => {});
    const state = async () => page.evaluate(async () => (await window.__bridge('GET', '/premium/play/status')).body);
    for (let i = 0; i < 300; i++) { const s = JSON.parse(await state()); if (s.state !== 'starting' && (s.steps || s.decisions || s.seconds > 0 || s.state !== 'running')) { console.log(now(), JSON.stringify(s).slice(0, 300)); break; } await page.waitForTimeout(1000); }
    note('game_starts', 'wait_end'); await page.waitForTimeout(1000 * (Number(playS) || 25));
    if (await page.locator('.ms-btn--stop').count()) { await page.bringToFront(); await click('stop_click', page.locator('.ms-btn--stop').first()); await page.waitForTimeout(3000); }
    console.log('end', (await state()).slice(0, 400));
    }
  } else console.log('no play button:', await text(card()));
  }
  ff.stdin.write('q'); await new Promise(r => ff.on('close', r));
  fs.writeFileSync(path.join(OUT, 'events.json'), JSON.stringify(events, null, 1)); console.log('page errors', errors.length ? errors : 'none'); await b.close(); fs.rmSync(profile, { recursive: true, force: true });
})().catch(e => { console.error(String(e).slice(0, 600)); process.exit(1); });
