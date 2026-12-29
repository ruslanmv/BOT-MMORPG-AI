// Serve docs at localhost:8080, then run with Node and Playwright installed.
// Use real clips and the browser's user-gesture policy, without autoplay exemptions.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

(async () => {
  const browser = await chromium.launch({ args: ["--autoplay-policy=user-gesture-required"] });
  try {
    const page = await browser.newPage({ baseURL: process.env.BASE || "http://127.0.0.1:8080" });
    for (const [path, selector] of [
      ["/games.html", '#readyShelf[data-rendered] [data-store="flightgear-play"] .tile'],
      ["/roadmap.html", ".hero-rm .spot"]
    ]) {
      await page.goto(path);
      await page.waitForFunction(() => window.BotGallery && document.querySelector("#watch-panel"));
      if (path === "/roadmap.html") await page.evaluate(() => window.gameCatalogRequest);
      await page.locator(selector).click();
      await page.waitForURL(/watch=flightgear-play&clip=tutorial/);
      const video = page.locator(".store-video");
      assert.match(await video.getAttribute("src"), /autoteach-flightgear-play\/tutorial-16x9\.mp4$/);
      await page.waitForFunction(() => {
        const v = document.querySelector(".store-video");
        return v && !v.paused && !v.muted && v.volume > 0 && v.currentTime > 0;
      });
      await page.locator(".rail button").filter({ hasText: "Watch it fly" }).click();
      await page.waitForURL(/clip=gameplay/);
      assert.match(await video.getAttribute("src"), /evidence\.mp4$/);
      await page.goBack();
      await page.locator(selector).waitFor({ state: "visible" });
      assert.equal(await video.count(), 0);
    }
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
