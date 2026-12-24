// Premium Setup panel: functional checks + screenshots (uses setup_sidecar.py).
// node setup_checks.js SIDECAR_URL TOKEN REPO_ROOT [EMPTY_SIDECAR_URL]
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
const [, , URL, TOK, REPO, EMPTY] = process.argv;
const results = {}; const ok = (k, v, extra) => { results[k] = extra === undefined ? !!v : { pass: !!v, ...extra }; };
async function toSetup(page, platform, game) {
  await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel');
  await page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });
  const start = await page.$('text=Get started →'); if (start) { await start.click(); await page.waitForTimeout(300); } const see = await page.$('[data-goal="see"]'); if (see) { await see.click(); await page.waitForTimeout(300); }
  await page.click(`[data-platform="${platform}"]`); await page.waitForTimeout(300);
  if (game) { await page.selectOption('#pm-game', game); await page.waitForTimeout(300); }
  const conn = await page.$('.pm-conns [role=radio]'); if (conn) { await conn.click(); await page.waitForTimeout(200); }
  await page.click('text=Continue →'); await page.waitForSelector('#pm-start'); await page.waitForTimeout(900);
}
const startState = (page) => page.$eval('#pm-start', (el) => ({ disabled: el.disabled, bottom: Math.round(el.getBoundingClientRect().bottom) }));
(async () => {
  let errorsAll = [];
  { // Steam/PC + Other game, 1366x768
    const { b, page, errors } = await open(URL, TOK, REPO, { viewport: { width: 1366, height: 768 }, dsf: 1 }); errorsAll = errorsAll.concat(errors);
    await toSetup(page, 'steam_pc', 'custom');
    const recs = await page.$$eval('.pm-rec', (r) => r.map((x) => ({ id: x.dataset.dataset, disabled: x.disabled, text: x.innerText.replace(/\s+/g, ' ') })));
    ok('recordings_listed_for_this_game_only', recs.length === 2 && !recs.some((r) => r.id === 'gta-drive'), { recs });
    ok('incomplete_recording_not_selectable', recs.find((r) => r.id === 'river-path').disabled && /8 of 30/.test(recs.find((r) => r.id === 'river-path').text));
    ok('start_disabled_without_recording', (await startState(page)).disabled);
    // presets: all from the catalog, each selectable
    const labels = await page.$$eval('.pm-eff', (e) => e.map((x) => x.innerText.replace(/\s+/g, ' ')));
    ok('presets_from_catalog', labels.length === 3 && /Quick Up to 15 min/.test(labels[0]) && /Balanced Up to 30 min/.test(labels[1]) && /Advanced Up to 60 min/.test(labels[2]), { labels });
    for (const k of ['balanced', 'advanced', 'quick']) await page.click(`[data-effort="${k}"]`);
    ok('preset_click_selects', await page.$eval('[data-effort="quick"]', (e) => e.getAttribute('aria-checked') === 'true'));
    // keyboard: arrow right moves the preset selection
    await page.focus('[data-effort="quick"]'); await page.keyboard.press('ArrowRight'); await page.waitForTimeout(200);
    ok('keyboard_arrow_moves_preset', await page.$eval('[data-effort="balanced"]', (e) => e.getAttribute('aria-checked') === 'true'));
    await page.click('[data-effort="quick"]');
    // choose the ready recording -> plan -> start enabled
    await page.click('[data-dataset="forest-run"]'); await page.waitForFunction(() => !document.getElementById('pm-start').disabled, null, { timeout: 15000 }).catch(() => {});
    const st = await startState(page);
    const sum = await page.$eval('.pm-sum', (e) => e.innerText.replace(/\s+/g, ' '));
    ok('ready_recording_makes_plan', !st.disabled && /Up to 15 min · 200 MB limit · \$0\.00/.test(sum), { sum, start_bottom: st.bottom, fits_768: st.bottom <= 768 });
    await page.screenshot({ path: S + 'after-pc-selected-1366.png' });
    // plan invalidation: changing the preset clears the plan until the new one is made
    await page.click('[data-effort="balanced"]');
    const mid = await page.$eval('#pm-start', (e) => e.disabled);
    await page.waitForFunction(() => !document.getElementById('pm-start').disabled, null, { timeout: 15000 }).catch(() => {});
    ok('plan_invalidated_then_remade', mid && /30 min · 500 MB/.test(await page.$eval('.pm-sum', (e) => e.innerText)));
    // advanced settings: teacher in summary; teacher, manual dataset, full plan inside
    ok('advanced_summary_shows_teacher', /Built-in learning/.test(await page.$eval('#pm-adv > summary', (e) => e.innerText)));
    await page.click('#pm-adv > summary'); await page.waitForTimeout(200);
    const adv = await page.$eval('#pm-adv', (e) => e.innerText);
    ok('advanced_has_teacher_dataset_plan', /AI Teacher/.test(adv) && !!(await page.$('#pm-adv #pm-dataset')) && /Plan hash/.test(adv));
    await page.screenshot({ path: S + 'after-advanced-1366.png', fullPage: false });
    // teacher: local without a model -> blocker visible outside the collapsed section
    await page.selectOption('#pm-teacher-sel', 'ollabridge_local'); await page.waitForTimeout(400);
    await page.click('#pm-adv > summary'); await page.waitForTimeout(200); // collapse
    ok('blocker_visible_when_advanced_closed', /vision model/i.test(await page.$eval('.pm-setup', (e) => e.innerText)) && (await startState(page)).disabled);
    await page.click('#pm-adv > summary'); await page.selectOption('#pm-teacher-sel', 'none'); await page.waitForTimeout(400);
    // game tips
    await page.click('#pm-recipe > summary'); await page.waitForTimeout(200);
    ok('game_tips_open', await page.$eval('#pm-recipe', (d) => d.open) && /Teach:/.test(await page.$eval('#pm-recipe', (d) => d.innerText)));
    // label frames link opens the existing label panel
    await page.click('.pm-sec-head .pm-link'); await page.waitForTimeout(300);
    ok('label_link_opens_label_panel', await page.$eval('#label-panel', (d) => d.open));
    // change game -> back to the game step
    await page.click('.pm-gb-change'); await page.waitForTimeout(300);
    ok('change_game_returns_to_game_step', !!(await page.$('#pm-game')) && !(await page.$('#pm-start')));
    await b.close();
  }
  { // 1920x1080 selected state
    const { b, page, errors } = await open(URL, TOK, REPO, { viewport: { width: 1920, height: 1080 }, dsf: 1 }); errorsAll = errorsAll.concat(errors);
    await toSetup(page, 'steam_pc', 'custom');
    await page.click('[data-dataset="forest-run"]'); await page.waitForFunction(() => !document.getElementById('pm-start').disabled, null, { timeout: 15000 }).catch(() => {});
    const st = await startState(page); ok('fits_1920x1080', st.bottom <= 1080, { start_bottom: st.bottom });
    await page.screenshot({ path: S + 'after-pc-selected-1920.png' });
    await b.close();
  }
  { // cloud teacher: consent stays visible and required (mocked teacher prefs + account)
    const intercept = async (m, p) => {
      if (p === '/premium/teacher/settings') return { ok: true, body: JSON.stringify({ prefs: { route: 'none', local_model: '', cloud_model: 'llava-cloud' } }) };
      if (p === '/premium/ollabridge/account') return { ok: true, body: JSON.stringify({ optional: true, signed_in: true }) };
      return null;
    };
    const { b, page, errors } = await open(URL, TOK, REPO, { viewport: { width: 1366, height: 768 }, dsf: 1, intercept }); errorsAll = errorsAll.concat(errors);
    await toSetup(page, 'steam_pc', 'custom');
    await page.click('[data-dataset="forest-run"]'); await page.waitForTimeout(500);
    await page.click('#pm-adv > summary'); await page.selectOption('#pm-teacher-sel', 'ollabridge_cloud'); await page.waitForTimeout(600);
    await page.click('#pm-adv > summary'); await page.waitForTimeout(200); // collapse: consent must still show
    const consent = await page.$('.pm-setup > .pm-consent');
    ok('cloud_consent_visible_outside_advanced', !!consent && (await startState(page)).disabled);
    await page.screenshot({ path: S + 'after-cloud-consent-1366.png' });
    await page.check('.pm-consent input'); await page.waitForFunction(() => !document.getElementById('pm-start').disabled, null, { timeout: 15000 }).catch(() => {});
    ok('consent_tick_allows_plan', !(await startState(page)).disabled);
    await page.click('[data-effort="balanced"]'); await page.waitForTimeout(200);
    ok('consent_cleared_on_change', !(await page.$eval('.pm-consent input', (e) => e.checked)));
    await b.close();
  }
  { // practice simulator: no recordings section; approve starts a job, then cancel
    const { b, page, errors } = await open(URL, TOK, REPO, { viewport: { width: 1366, height: 768 }, dsf: 1 }); errorsAll = errorsAll.concat(errors);
    await toSetup(page, 'research_sim', null);
    ok('sim_has_no_recordings', !(await page.$('.pm-recs')));
    ok('sim_goal_selector_kept', !!(await page.$('#pm-goal')));
    await page.waitForFunction(() => !document.getElementById('pm-start').disabled, null, { timeout: 15000 }).catch(() => {});
    await page.screenshot({ path: S + 'after-sim-1366.png' });
    await page.click('#pm-start'); await page.waitForTimeout(1500);
    const txt = await page.$eval('#premium-root', (e) => e.innerText);
    ok('approve_starts_training', /learning/i.test(txt));
    const stop = await page.$('text=Stop training'); if (stop) { await stop.click(); await page.waitForTimeout(800); }
    await b.close();
  }
  if (EMPTY) { // no recordings at all
    const { b, page, errors } = await open(EMPTY, TOK, REPO, { viewport: { width: 1366, height: 768 }, dsf: 1 }); errorsAll = errorsAll.concat(errors);
    await toSetup(page, 'steam_pc', 'custom');
    ok('empty_list_message', /No recordings for this game yet/.test(await page.$eval('.pm-recs', (e) => e.innerText)) && (await startState(page)).disabled);
    await page.screenshot({ path: S + 'after-empty-1366.png' });
    await b.close();
  }
  results.page_errors = errorsAll;
  console.log(JSON.stringify(results, null, 1));
})();
