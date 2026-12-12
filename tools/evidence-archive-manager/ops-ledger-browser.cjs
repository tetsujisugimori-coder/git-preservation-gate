const assert = require('node:assert/strict');
const { readFile } = require('node:fs/promises');
const { pathToFileURL } = require('node:url');
const { chromium, webkit } = require('playwright');

async function upload(input, name, data) {
  await input.setInputFiles({ name, mimeType: 'application/json', buffer: Buffer.from(data) });
}

async function download(page, button) {
  const [result] = await Promise.all([page.waitForEvent('download'), button.click()]);
  return readFile(await result.path());
}

async function run() {
  const [input, engineName] = process.argv.slice(2);
  const engine = { chromium, webkit }[engineName];
  assert.ok(input && engine);
  const options = engineName === 'chromium' && process.env.EAM_CHROMIUM_PATH
    ? { executablePath: process.env.EAM_CHROMIUM_PATH }
    : {};
  const browser = await engine.launch(options);
  try {
    const page = await browser.newPage({ viewport: { width: 320, height: 820 }, acceptDownloads: true });
    const target = pathToFileURL(input).href;
    await page.goto(target);
    const openLedger = () => page.locator('#ledger-title').click();
    await openLedger();

    const importInput = page.locator('#ledger-import');
    const commit = page.locator('#ledger-commit');
    const backupButton = page.locator('#ledger-export');
    const status = page.locator('#ledger-status');
    const backup = await download(page, backupButton);
    await upload(importInput, 'same.json', backup);
    await status.filter({ hasText: /再読込み一致/ }).waitFor();
    assert.equal(await commit.isDisabled(), true);

    const candidate = JSON.parse(backup);
    candidate.ledgerEntries.push({
      id: 'a'.repeat(64), caseId: 'gpg15-intake-practice', sha256: 'a'.repeat(64), size: 31,
    });
    await upload(importInput, 'candidate.json', JSON.stringify(candidate));
    await status.filter({ hasText: /候補として確認/ }).waitFor();
    assert.equal(await commit.isEnabled(), true);

    await upload(importInput, 'invalid.json', '!');
    await status.filter({ hasText: /JSON|unexpected/i }).waitFor();
    assert.equal(await commit.isDisabled(), true);
    assert.match(await page.locator('#ledger-entries').textContent(), /受付記録はありません/);

    await upload(importInput, 'valid.json', JSON.stringify(candidate));
    await status.filter({ hasText: /候補として確認/ }).waitFor();
    await commit.click();
    assert.match(await page.locator('#ledger-entries').textContent(), /SHA-256/);
    await upload(importInput, 'obsolete.json', backup);
    await status.filter({ hasText: /過去版/ }).waitFor();
    assert.equal(await commit.isDisabled(), true);

    candidate.ledgerEntries.push(candidate.ledgerEntries[0]);
    await upload(importInput, 'duplicate.json', JSON.stringify(candidate));
    await status.filter({ hasText: /重複/ }).waitFor();
    assert.equal(await commit.isDisabled(), true);

    const restored = await download(page, backupButton);
    await page.reload();
    await openLedger();
    await upload(importInput, 'restored.json', restored);
    await status.filter({ hasText: /候補として確認/ }).waitFor();
    await commit.click();
    assert.match(await page.locator('#ledger-entries').textContent(), /SHA-256/);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    console.log(engineName, browser.version(), 'backup, canceled candidate, rollback, duplicate, restore PASS');
  } finally {
    await browser.close();
  }
}

run().catch(error => { console.error(error); process.exitCode = 1; });
