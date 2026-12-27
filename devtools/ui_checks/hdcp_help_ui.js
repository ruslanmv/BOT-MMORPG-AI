// Settings -> Capture card: a test with a black picture opens the HDCP steps (pretend card, no hardware).
// Usage: OUT=<dir> node devtools/ui_checks/hdcp_help_ui.js <sidecar-url> <token> <repo-root>
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
const ok = (b) => ({ ok: true, body: JSON.stringify(b) });
const tip = "Black picture: is the console on and in the card's HDMI IN? If yes, it is probably HDCP. The steps are below, under \"Black picture?\".";
const intercept = async (m, p) => p === '/premium/capture/devices' ? ok({ devices: [{ index: 0, name: 'Elgato 4K X', likely_capture_card: true }], selected: { kind: 'uvc', device_index: 0 } })
  : p === '/premium/capture/test' ? ok({ ok: false, black: true, width: 1920, height: 1080, fps: 60, tips: [tip] })
  : p === '/premium/capture/screenshot' ? ok({ file: 'C:\\\\Users\\\\you\\\\card.png', width: 1920, height: 1080, black: false, tips: [], picture: 'data:image/jpeg;base64,' + require('fs').readFileSync(process.argv[4] + '/devtools/ui_checks/card.jpg').toString('base64') }) : null;
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1280, height: 1250 }, dsf: 1, intercept });
  await page.evaluate(() => document.getElementById('settings-modal-overlay').classList.add('open'));
  await page.waitForTimeout(400); await page.click('[data-settings-tab="capture"]'); await page.waitForTimeout(600);
  console.log('open before the test:', await page.$eval('#cap-help-hdcp', (x) => x.open));
  await page.click('#cap-test'); await page.waitForTimeout(500);
  console.log('open after a black picture:', await page.$eval('#cap-help-hdcp', (x) => x.open), '| page errors:', JSON.stringify(errors));
  await (await page.$('[data-settings-pane="capture"]')).screenshot({ path: S + 'hdcp.png' });
  await page.click('#cap-shot'); await page.waitForTimeout(500);
  console.log('picture shown:', await page.$eval('#cap-preview', (x) => !x.hidden && x.naturalWidth), '| page errors:', JSON.stringify(errors));
  await (await page.$('[data-settings-pane="capture"]')).screenshot({ path: S + 'shot.png' }); await b.close();
})();
