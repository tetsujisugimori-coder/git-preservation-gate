const assert = require('node:assert/strict');
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { pathToFileURL } = require('node:url');
const { chromium, webkit } = require('playwright');

const sample = {
  mode: 'synthetic',
  asOf: '2026-12-12',
  stores: [{ id: 'sample-store', label: '合成保存領域', state: 'OFFLINE' }],
  certifications: [{ id: 'SYNTHETIC-CERT', storeId: 'sample-store', status: 'PASS', scope: '合成CI', expires: '2027-01-01', impacted: ['case-a'] }],
  cases: [
    {
      id: 'case-a', project: '合成プロジェクト', title: '合成案件A #123', ref: 'https://example.com/pull/123',
      head: 'a'.repeat(40), tree: 'b'.repeat(40), technical: 'PASS', ci: 'PASS', review: 'PASS',
      preservation: 'HOLD', certification: 'PASS', certificationId: 'SYNTHETIC-CERT', acceptance: 'HOLD', publication: 'HOLD',
      approval: 'UNKNOWN', reasons: ['個別照合待ち'],
      references: [
        { label: 'HTTPSの根拠', url: 'https://example.com/receipt/a' },
        { label: '表示のみ', url: 'javascript:alert(1)' },
      ],
    },
    { id: 'case-b', project: '合成プロジェクト', title: '合成案件B', technical: 'FAIL', preservation: 'HOLD',
      recordedPreservation: 'PASS', automaticCheck: 'HOLD' },
    { id: 'case-c', project: '別の合成プロジェクト', title: '合成案件C', technical: 'NOT_TESTED', preservation: 'UNKNOWN' },
  ],
  evidence: [{ caseId: 'case-a', id: 'sample-evidence', runId: 'run-sample', class: 'GENERAL_CI', status: 'HOLD',
    axes: { preservation: { status: 'PASS' }, automaticCheck: { status: 'HOLD' }, classification: { status: 'CU' } },
    automaticActions: ['照合側のセッション識別記録を確認する'],
    receipt: { id: 'receipt-a', size: 500, sha256: 'c'.repeat(64), locator: 'https://example.com/raw/a' } }],
  capacity: [{ storeId: 'sample-store', status: 'UNKNOWN', scope: '合成対象', source: '未取得' }],
  deadlines: [
    { kind: '受領期限', caseId: 'case-a', date: '2027-01-11', status: 'OPEN' },
    { kind: '保持期限', caseId: 'case-b', date: '2026-12-11', status: 'OPEN' },
    { kind: '定期照合', caseId: 'case-a', date: '2026-12-11', status: 'COMPLETE' },
    { kind: '復元期限', caseId: 'case-c', date: null, status: 'UNKNOWN' },
  ],
  events: [{ kind: '復元', status: 'BLOCKED', caseId: 'case-b', source: 'https://example.com/restore/b' }],
  devices: [{ id: 'device-1', label: '合成PC', state: 'OFFLINE' }],
  media: [{ id: 'medium-1', label: '合成SSD', state: 'OFFLINE', deviceId: 'device-1', failureDomain: 'sample-ssd-1' }],
};

async function ensureViewport(page) {
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
}

async function verifySample(page) {
  const count = page.locator('#count');
  assert.equal(await count.textContent(), '3 / 3 件');
  assert.match(await page.locator('#mode').textContent(), /合成データ/);
  assert.match(await page.locator('#deadline-list').innerText(), /OVERDUE[\s\S]+NEAR[\s\S]+UNKNOWN/);
  assert.equal(await page.locator('#deadline-list').getByText('定期照合').count(), 0);
  assert.match(await page.locator('#storage-list').innerText(), /OFFLINE[\s\S]+容量観測[\s\S]+UNKNOWN[\s\S]+sample-ssd-1/);
  assert.match(await page.locator('#event-list').innerText(), /復元[\s\S]+BLOCKED/);
  assert.match(await page.locator('#certification-list').innerText(), /SYNTHETIC-CERT[\s\S]+PASS[\s\S]+合成案件A/);

  await page.locator('#classification-list').getByRole('button', { name: '証拠の詳細を開く' }).click();
  const focused = page.locator('.evidence-card > summary');
  assert.equal(await focused.evaluate(node => document.activeElement === node), true);
  assert.equal(await page.locator('.evidence-card').evaluate(node => node.open), true);
  assert.ok(await focused.evaluate(node => node.getBoundingClientRect().height) >= 44);
  await page.locator('#project').selectOption('合成プロジェクト');
  assert.equal(await count.textContent(), '2 / 3 件');
  await page.locator('#query').fill('sample-evidence');
  assert.equal(await count.textContent(), '1 / 3 件');
  await page.locator('#query').fill('案件Ａ ＃１２３');
  assert.equal(await count.textContent(), '1 / 3 件');
  await page.locator('#date-filter').selectOption('near');
  assert.equal(await count.textContent(), '1 / 3 件');
  await page.locator('#status').selectOption('PASS');
  assert.equal(await count.textContent(), '0 / 3 件');
  assert.match(await page.locator('#case-list').textContent(), /条件に合う案件はありません/);
  await page.locator('#status').selectOption('HOLD');
  await page.locator('.case > summary').click();
  await page.locator('.evidence-card summary').click();
  const row = await page.locator('.case').innerText();
  for (const phrase of ['技術完成\nPASS', '案件別保全\nHOLD', '本番公開\nHOLD', '個別照合待ち',
    '保存先認定\nPASS', '用途別認定ID\nSYNTHETIC-CERT', '受領票ID\nreceipt-a',
    '正式保全\nPASS', '自動照合\nHOLD', '情報分類\nCU', '照合側のセッション識別記録を確認する']) {
    assert.ok(row.includes(phrase), phrase);
  }
  assert.equal(await page.getByRole('link', { name: 'HTTPSの根拠' }).count(), 1);
  assert.equal(await page.getByRole('link', { name: '表示のみ' }).count(), 0);
  await ensureViewport(page);

  await page.locator('#query').fill('');
  await page.locator('#project').selectOption('');
  await page.locator('#status').selectOption('');
  await page.locator('#date-filter').selectOption('overdue');
  assert.match(await page.locator('.case').innerText(), /合成案件B/);
  await page.locator('#axis').selectOption('auto');
  await page.locator('#status').selectOption('HOLD');
  assert.equal(await count.textContent(), '1 / 3 件');
  await page.locator('#axis').selectOption('formal');
  assert.equal(await count.textContent(), '0 / 3 件');
  await page.locator('#status').selectOption('');
  await page.locator('#date-filter').selectOption('unknown');
  assert.match(await page.locator('.case').innerText(), /合成案件C/);
}

async function run() {
  const temporary = mkdtempSync(join(tmpdir(), 'eam-ops-test-'));
  const path = join(temporary, 'eam-ops.html');
  const [input, engineName = 'chromium'] = process.argv.slice(2);
  const engine = { chromium, webkit }[engineName];
  assert.ok(engine, 'engine must be chromium or webkit');
  const html = input
    ? readFileSync(input, 'utf8')
    : readFileSync(join(__dirname, 'ops-view.html'), 'utf8').replace('__OPS_DATA__', JSON.stringify(sample));
  writeFileSync(path, html);
  const options = engineName === 'chromium' && process.env.EAM_CHROMIUM_PATH
    ? { executablePath: process.env.EAM_CHROMIUM_PATH }
    : {};
  let browser;
  try {
    browser = await engine.launch(options);
    for (const width of [1280, 390, 320]) {
      const page = await browser.newPage({ viewport: { width, height: 820 } });
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(pathToFileURL(path).href);
      assert.equal(await page.locator('#dashboard').isVisible(), true);
      await ensureViewport(page);
      if (!input) await verifySample(page);
      assert.deepEqual(errors, []);
      console.log(engineName, browser.version(), width, input ? 'generated file and overflow PASS' : 'fixed synthetic contrasts PASS');
      await page.close();
    }
  } finally {
    if (browser) await browser.close();
    rmSync(temporary, { recursive: true, force: true });
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
