// Click every visible, enabled button on each original launcher tab and in
// Settings, and report uncaught page errors. The desktop runtime is faked:
// every Tauri command answers "nothing" (null), so buttons run their real
// click code without touching a game, a model or the network.
// Usage: node tests/ui/click_all_buttons.js <repo>   -> prints one JSON line.
const { chromium } = require("playwright");
const path = require("path");

const TABS = ["dashboard", "wizard", "teach", "train", "models", "run", "strategist"];
const SKIP = /premium|ollabridge|sign in|open .*page|github|star on/i; // external links

(async () => {
  const repo = process.argv[2];
  const b = await chromium.launch();
  const page = await b.newPage({ viewport: { width: 1360, height: 900 } });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e).slice(0, 300)));
  page.on("dialog", (d) => d.dismiss().catch(() => {}));
  await page.addInitScript(() => {
    window.__TAURI__ = {
      invoke: async () => null,
      event: { listen: async () => () => {}, emit: async () => {} },
      shell: { open: async () => {} },
      dialog: { open: async () => null, save: async () => null, message: async () => {}, ask: async () => false, confirm: async () => false },
      fs: {}, path: {}, window: { appWindow: { listen: async () => () => {} } },
    };
    window.open = () => null;
  });
  await page.goto("file://" + path.join(repo, "tauri-ui/index.html"));
  await page.waitForTimeout(800);
  const clicked = {};
  for (const tab of TABS) {
    await page.click(`[data-tab="${tab}"]`);
    await page.waitForTimeout(300);
    const ids = await page.$$eval(`#tab-${tab} button`, (bs) => bs.map((x, i) => { x.dataset.clickTest = `${x.closest('[id^="tab-"]').id}-${i}`; return x.dataset.clickTest; }));
    clicked[tab] = 0;
    for (const id of ids) {
      const btn = await page.$(`[data-click-test="${id}"]`);
      if (!btn || !(await btn.isVisible()) || !(await btn.isEnabled())) continue;
      const label = ((await btn.textContent()) || "").trim();
      if (SKIP.test(label)) continue;
      await btn.click({ timeout: 2000 }).catch(() => {});
      clicked[tab] += 1;
      await page.waitForTimeout(80);
      if (!(await page.isVisible(`#tab-${tab}`))) { await page.click(`[data-tab="${tab}"]`).catch(() => {}); await page.waitForTimeout(150); }
    }
  }
  // Settings: open it and switch through every tab (including the new AI Teacher pane).
  await page.click("#btn-open-settings");
  const settingsTabs = await page.$$eval("[data-settings-tab]:not([hidden])", (bs) => bs.map((x) => x.dataset.settingsTab));
  for (const st of settingsTabs) {
    await page.click(`[data-settings-tab="${st}"]`);
    await page.waitForTimeout(150);
  }
  clicked.settings_tabs = settingsTabs.length;
  console.log(JSON.stringify({ clicked, errors }));
  await b.close();
})().catch((e) => { console.log(JSON.stringify({ fatal: String(e) })); process.exit(1); });
