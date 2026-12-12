const assert = require('node:assert/strict');
const { readFileSync, mkdirSync } = require('node:fs');
const { createServer } = require('node:http');
const { once } = require('node:events');
const { join } = require('node:path');
const { chromium, webkit } = require('playwright');

async function run() {
  const engine = process.argv[3] === 'webkit' ? webkit : chromium;
  const html = readFileSync(process.argv[2]);
  const output = process.argv[4];
  mkdirSync(output, { recursive: true });
  const server = createServer((_, response) => {
    response.writeHead(200, {'Content-Type':'text/html; charset=utf-8'});
    response.end(html);
  });
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  let browser;
  try {
    const mode = process.argv[3];
    const options = process.env.EAM_CHROMIUM_PATH && mode !== 'webkit'
      ? {executablePath: process.env.EAM_CHROMIUM_PATH}
      : mode === 'edge' ? {channel: 'msedge'} : {};
    browser = await engine.launch(options);
    for (const width of [1280,390]) {
      const page = await browser.newPage({viewport:{width,height:820}});
      await page.goto('http://127.0.0.1:' + server.address().port);
      const range = page.locator('#count');
      const failed = page.locator('.evidence-card').filter({hasText:'latest-failed.zip'});
      assert.match(await failed.innerText(), /最終照合 FAIL/);
      assert.equal(await failed.getAttribute('data-verified'),'no');
      assert.match(await page.locator('section').filter({has:page.getByRole('heading',{name:'照合の追記履歴',exact:true})}).innerText(), /PASS[\s\S]*FAIL/);
      assert.equal(await range.textContent(), '244 件');
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      for (const [id,value] of [['project','試作案件A'],['store','space'],['verified','yes']]) {
        await page.locator('#'+id).selectOption(value);
      }
      assert.equal(await range.textContent(), '1 件');
      await page.reload();
      assert.equal(await range.textContent(), '1 件');
      const visible = page.locator('.evidence-card:visible');
      assert.match(await visible.innerText(), /受領期限.*2026-12-28/s);
      assert.match(await visible.innerText(), /指定IDを直接取得/);
      await visible.locator('summary').click();
      assert.equal(await visible.locator('a[href="https://chatgpt.com/library"]').count(),1);
      assert.equal(await visible.locator('a[href="https://drive.google.com/"]').count(),1);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),true);
      await page.locator('#results').screenshot({path:join(output,`${mode}-${width}.png`)});
      await page.locator('#verified').selectOption('no');
      assert.equal(await range.textContent(), '0 件');
      await page.close();
      console.log(mode,browser.version(),width,'244 rows; filters; reload; read-only links; wrapping; empty results PASS');
    }
  } finally {
    if (browser) await browser.close();
    server.close();
  }
}
run().catch(error => {console.error(error); process.exitCode=1;});
