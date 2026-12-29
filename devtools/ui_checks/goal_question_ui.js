// Premium AutoTeach: "What should your AI learn?" -> To see (today's AutoTeach flow) / To play (Teach it to play).
// Usage: OUT=<dir> node devtools/ui_checks/goal_question_ui.js <sidecar-url> <token> <repo-root>
const { open } = require('./bridge.js'); const S = (process.env.OUT || '/tmp/ui-checks') + '/';
(async () => {
  const { b, page, errors } = await open(process.argv[2], process.argv[3], process.argv[4], { viewport: { width: 1360, height: 950 } });
  await page.click('[data-tab="premium"]'); await page.waitForSelector('#premium-root .pm-panel', { timeout: 30000 });
  const start = await page.$('text=Get started →'); if (start) { await start.click(); await page.waitForTimeout(400); }
  await page.waitForSelector('.pm-goal-card', { timeout: 30000 });
  console.log('question:', await page.textContent('#premium-root h2'), '| choices:', await page.$$eval('.pm-goal-card strong', x => x.map(e => e.textContent)));
  await page.evaluate(() => { const c = document.getElementById('sidecar-status-chip'); if (c) c.hidden = true; });  // the app hides it once the sidecar is ready
  await page.screenshot({ path: S + 'goal-1-question.png' });
  await page.click('[data-goal="see"]'); await page.waitForTimeout(500);
  console.log('see -> stepper:', await page.$$eval('.pm-steps .pm-step-label', x => x.map(e => e.textContent)), '| heading:', await page.textContent('#premium-root h2'));
  await page.screenshot({ path: S + 'goal-2-see.png' });
  await page.click('.pm-back'); await page.waitForTimeout(300);
  await page.click('[data-goal="play"]'); await page.waitForSelector('.tp-step', { timeout: 30000 }); await page.waitForTimeout(1200);
  console.log('play -> steps:', await page.$$eval('.tp-step h4', x => x.map(e => e.textContent)), '| my AI:', await page.$$eval('.tp-mine span', x => x.map(e => e.textContent)));
  await page.screenshot({ path: S + 'goal-3-play.png', fullPage: true });
  await page.click('[data-tab="models"]'); await page.waitForTimeout(300);
  console.log('ModelHub sub-tabs:', await page.$$eval('.mh-subtab', x => x.map(e => e.textContent.trim())));
  console.log('page errors:', JSON.stringify(errors));
  await b.close();
})();
