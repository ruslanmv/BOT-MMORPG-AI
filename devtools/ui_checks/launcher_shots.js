// README pictures of the launcher (real UI, example data): Dashboard, Teach, Run Bot and Settings -> AI Provider
// (choosing OllaBridge Cloud, pairing with a code, choosing a model).
// CLEAN_SHOTS=1 OUT=folder node devtools/ui_checks/launcher_shots.js SIDECAR_URL TOKEN REPO_ROOT
const { open } = require('./bridge.js'); const fs = require('fs'); const path = require('path');
const S = (process.env.OUT || '/tmp/ui-checks') + '/';
const picture = fs.readFileSync(path.join(__dirname, 'assets/flare-game.jpg')).toString('base64');  // Flare, a free RPG
const model = { id: 'flare_quest_v1', name: 'flare_quest_v1', path: 'models/custom/flare_quest_v1', arch: 'efficientnet_lstm', has_artifacts: true };
const config = { provider: 'ollabridge_cloud', gemini_key: '', openai_key: '', ollabridge_cloud_key: '', ollabridge_model: '', ollabridge_signed_in: false };
const canned = {
  get_ai_config: config, app_info: {},
  check_for_update: { update_available: false }, drain_early_log: [], modelhub_is_available: { available: true },
  modelhub_list_games: { games: [{ id: 'custom', name: 'My game' }] },
  mh_get_catalog_data: { builtin_models: [], datasets: [{ id: 'flare_quest_01', name: 'flare_quest_01' }], models: [], local_models: [model], active: { ...model, model_dir: model.path } },
  list_datasets: { datasets: [{ id: 'flare_quest_01', name: 'flare_quest_01', frames: 9200, created_at: '2026-12-26T10:00:00' }] },
  list_monitors: [{ id: 1, name: 'Monitor 1' }], get_screen_preview: { ok: true, image: picture }, generate_dataset_name: 'flare_quest_02',
  ollabridge_pair: { paired: true, device_id: 'dev_example' }, save_configuration: true, ollabridge_models: [{ id: 'free-best', name: 'Free Best', note: 'Cloud route · 12 providers', available: true }, { id: 'grok-best', name: 'Grok Best', note: 'Cloud route · single provider', available: true }], preflight_action: { ok: true, checks: [] },
};
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 860 }, dsf: 1.25, canned });
  const shot = async (name) => { await page.waitForTimeout(500); await page.screenshot({ path: S + name + '.png' }); };
  await shot('launcher-dashboard');
  await page.click('[data-tab="teach"]'); await page.waitForTimeout(300);
  await page.evaluate(() => { const set = (id, v) => { const e = document.getElementById(id); if (e) { e.value = v; e.dispatchEvent(new Event('change')); } }; set('teach-game-id', 'flare'); });
  await page.evaluate(() => refreshTeachPreview()); await shot('launcher-teach');
  await page.click('[data-tab="run"]'); await page.waitForTimeout(300);
  await page.evaluate(() => refreshRunPreview()); await shot('launcher-run');
  await page.evaluate(async () => { window.openSettings(); await window.loadSettingsIntoModal(); }); await page.waitForTimeout(400);
  await page.click('[data-settings-tab="ai-provider"]'); await shot('launcher-settings-code');
  await page.fill('#settings-pair-code', 'ABCD-1234'); await page.click('#btn-settings-pair'); await page.waitForTimeout(600);  // example code
  await shot('launcher-settings');
  console.log('errors', errors); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
