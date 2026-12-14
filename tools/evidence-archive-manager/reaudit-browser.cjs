/* Stage 20: reuse the browsers supplied by the existing EAM workflow. */
const assert = require('node:assert/strict');
const { resolve } = require('node:path');
const { pathToFileURL } = require('node:url');
const engines = require('playwright');
(async () => {
  const name = process.argv[2];
  if (!['chromium','webkit'].includes(name)) throw new Error('expected chromium or webkit');
  const executablePath = process.env.EAM_TEST_BROWSER_BINARY;
  const browser = await engines[name].launch(executablePath ? { executablePath } : {});
  try {
    for (const width of [320, 390, 1280]) {
      const c = await browser.newContext({ viewport: {width,height:900} });
      const p = await c.newPage(), unplanned = [], errors = [];
      p.on('pageerror', error => errors.push(String(error)));
      await p.route(/^https?:/, route => { unplanned.push(route.request().url()); return route.abort(); });
      await p.goto(pathToFileURL(resolve(__dirname,'EAM-20-Review-Center.html')).href);
      assert.equal(await p.locator('main section').count(), 14);
      assert.equal(await p.locator('nav a').count(), 14);
      assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      assert.match(await p.locator('#summary').innerText(), /5 \/ 5/);
      await p.getByLabel('検索',{exact:true}).fill('D-04');
      assert.match(await p.locator('#summary').innerText(), /1 \/ 5/);
      await p.getByRole('button',{name:'絞り込みを解除'}).click();
      await p.getByLabel('追加保存の仮定',{exact:true}).selectOption('8');
      assert.match(await p.locator('#cap').innerText(), /90% · 個別確認/);
      await p.getByLabel('台帳と基準の変化',{exact:true}).selectOption('all');
      assert.match(await p.locator('#generation').innerText(), /UNKNOWN/);
      await p.getByLabel('復元候補',{exact:true}).selectOption('mismatch');
      assert.match(await p.locator('#candidate').innerText(), /HOLD/);
      assert.deepEqual(unplanned, []);
      assert.deepEqual(errors, []);
      console.log(`${name} ${browser.version()} ${width}px 10/10`);
      await c.close();
    }
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
