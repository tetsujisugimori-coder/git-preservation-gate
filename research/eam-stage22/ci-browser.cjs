const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const playwright = require("playwright");

const [directory, engine] = process.argv.slice(2);
const filterSelectors = ["#project", "#kind", "#state", "#deadline", "#audit"];
const publicFaults = {
  "#deadline": { 期限接近: "DEMO-01", 失効: "DEMO-02", 期限不明: "DEMO-03", 期限内: "DEMO-04" },
  "#audit": { MISSING_LISTING: "DEMO-02", DUPLICATE: "DEMO-03", CONFLICT: "DEMO-03" },
};

async function withPage(browser, name, width, callback, javaScriptEnabled = true) {
  const file = path.join(directory, name + ".html");
  const original = fs.readFileSync(file);
  const context = await browser.newContext({ viewport: { width, height: 820 }, javaScriptEnabled });
  try {
    const page = await context.newPage();
    const unexpected = [];
    await context.route(/^https?:/, route => route.abort());
    page.on("request", request => {
      if (/^https?:/.test(request.url())) unexpected.push("network");
    });
    page.on("pageerror", error => unexpected.push(error.message));
    page.on("download", () => unexpected.push("download"));
    await page.addInitScript(() => {
      window.persistenceCalls = [];
      const observe = (object, names) => {
        for (const name of names) {
          const original = object.prototype[name];
          object.prototype[name] = function (...args) {
            window.persistenceCalls.push(name);
            return original.apply(this, args);
          };
        }
      };
      observe(Storage, ["setItem", "removeItem", "clear"]);
      observe(IDBFactory, ["open", "deleteDatabase"]);
    });
    await page.goto(pathToFileURL(file).href);
    assert.match(await page.locator("#latest").innerText(), /UNKNOWN/);
    assert.equal(await page.locator("form, script[src], link[rel=stylesheet]").count(), 0);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await callback(page);
    if (javaScriptEnabled) assert.deepEqual(await page.evaluate(() => window.persistenceCalls), []);
    assert.deepEqual(unexpected, []);
    assert.deepEqual(fs.readFileSync(file), original);
    console.log(engine, name, width, javaScriptEnabled ? "JS" : "no JS", "PASS");
  } finally {
    await context.close();
  }
}

async function browserCheck(page, name) {
  const records = page.locator(".record");
  const visible = page.locator(".record:visible");
  assert.equal(await visible.count(), 4);
  assert.ok(await records.getByText("HOLD", { exact: true }).count());
  const summary = records.first().locator("summary");
  await summary.focus();
  await summary.press("Enter");
  assert.equal(await summary.evaluate(element => element.parentElement.open), true);
  const fields = await records.first().innerText();
  for (const label of ["来歴", "保存先・認定範囲", "保管先での保持期限", "復元参照", "監査所見"]) {
    assert.ok(fields.includes(label), label);
  }
  assert.equal(await records.locator("a").count(), name === "owner" ? 4 : 0);
  const identity = await records.first().locator("strong").innerText();
  await page.locator("#search").fill(identity);
  assert.equal(await visible.count(), 1);
  await page.locator("#clear").click();
  assert.equal(await visible.count(), 4);
  for (const selector of filterSelectors) {
    const choices = await page.locator(selector + " option").evaluateAll(options =>
      options.map(option => option.value).filter(Boolean));
    for (const value of choices) {
      await page.locator(selector).selectOption(value);
      const expectedIdentity = name === "public" && publicFaults[selector]?.[value];
      if (expectedIdentity) {
        assert.deepEqual(await visible.locator("strong").allTextContents(), [expectedIdentity]);
        continue;
      }
      const matching = await records.evaluateAll((entries, { key, value }) => entries.filter(row => {
        if (key === "project") return row.closest(".project").dataset.project === value;
        if (key === "audit") return row.dataset.audit.split(" ").includes(value);
        return row.dataset[key] === value;
      }).length, { key: selector.slice(1), value });
      assert.equal(await visible.count(), matching, selector + " " + value);
    }
    await page.locator("#clear").click();
    assert.equal(await visible.count(), 4);
  }
}

async function main() {
  const browser = await playwright[engine].launch();
  try {
    for (const name of ["public", "owner"]) {
      for (const width of [320, 390, 768, 1280]) {
        await withPage(browser, name, width, page => browserCheck(page, name));
      }
      await withPage(browser, name, 390, async page => {
        assert.equal(await page.locator("#filters:visible").count(), 0);
        await page.locator(".record summary").first().click();
        assert.equal(await page.locator(".record details[open]").count(), 1);
      }, false);
    }
    for (const width of [390, 768, 1280]) {
      await withPage(browser, "load", width, async page => {
        assert.equal(await page.locator(".record:visible").count(), 1200);
        assert.equal(await page.locator(".project").count(), 25);
        await page.locator("#search").fill("LOAD-0123");
        assert.equal(await page.locator(".record:visible").count(), 1);
        await page.locator(".record:visible summary").click();
        assert.match(await page.locator(".record:visible").innerText(), /<em>リテラル対照<\/em>/);
        assert.equal(await page.locator(".record em").count(), 0);
        await page.locator("#clear").click();
        assert.equal(await page.locator(".record:visible").count(), 1200);
      });
    }
  } finally {
    await browser.close();
  }
}

main().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
