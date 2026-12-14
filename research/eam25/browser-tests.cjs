"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFileSync } = require("node:fs");
const { createServer } = require("node:http");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium, webkit } = require("playwright");

const filename = resolve(process.argv[2] || "EAM-25-Manual-Preservation-Manager.html");
const requestedBrowser = process.argv[3] || "all";
const offlineWidths = [320, 390, 1280];
const scenarioClock = new Date("2026-12-14T09:31:00.000Z");

async function launch(engine) {
  if (engine === "webkit") {
    const executablePath = process.env.EAM25_WEBKIT;
    return webkit.launch(executablePath ? { executablePath } : {});
  }
  if (process.env.EAM25_CHROMIUM_BUNDLE === "1") {
    const bundled = require("@sparticuz/chromium");
    const excluded = new Set(["--single-process", "--disable-web-security", "--allow-running-insecure-content"]);
    return chromium.launch({
      executablePath: await bundled.executablePath(),
      args: bundled.args.filter((argument) => !excluded.has(argument)),
    });
  }
  const executablePath = process.env.EAM25_CHROMIUM;
  return chromium.launch(executablePath ? { executablePath } : {});
}

async function serve(html) {
  const server = createServer((request, response) => {
    if (request.url !== "/manager.html") {
      response.writeHead(404);
      response.end();
      return;
    }
    response.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
    response.end(html);
  });
  await new Promise((resolveStart, rejectStart) => {
    server.once("error", rejectStart);
    server.listen(0, "127.0.0.1", resolveStart);
  });
  return { server, url: `http://127.0.0.1:${server.address().port}/manager.html` };
}

async function openContext(browser, width, url) {
  const context = await browser.newContext({ viewport: { width, height: 900 } });
  const errors = [];
  const external = [];
  await context.route(/^https?:/, async (route) => {
    const address = route.request().url();
    if (address === url) {
      await route.continue();
    } else {
      external.push(address);
      await route.abort();
    }
  });
  context.on("page", (page) => {
    page.on("pageerror", (error) => errors.push(String(error)));
  });
  const page = await context.newPage();
  page.setDefaultTimeout(3500);
  await page.clock.setFixedTime(scenarioClock);
  await page.goto(url, { waitUntil: "domcontentloaded" });
  return { context, page, errors, external };
}

async function check(record, name, test) {
  try {
    await test();
    record.assertions.push({ name, status: "PASS" });
  } catch (error) {
    record.assertions.push({ name, status: "FAIL", error: error.message });
  }
}

async function noHorizontalOverflow(page) {
  const dimensions = await page.evaluate(() => ({
    width: window.innerWidth,
    documentWidth: document.documentElement.scrollWidth,
  }));
  assert.ok(dimensions.documentWidth <= dimensions.width, JSON.stringify(dimensions));
}

const faultExpectations = [
  [/入力不足/, "HOLD"],
  [/重複依頼/, "HOLD"],
  [/原証拠未取得/, "NOT_TESTED"],
  [/取得期限不明/, "UNKNOWN"],
  [/保存先未認定/, "HOLD"],
  [/認定範囲外/, "HOLD"],
  [/容量不足/, "FAIL"],
  [/保持条件不一致/, "FAIL"],
  [/SHA-256不一致/, "FAIL"],
  [/ZIP構造異常/, "FAIL"],
  [/保存受領票.*欠損/, "HOLD"],
  [/独立再取得未実施/, "NOT_TESTED"],
  [/独立照合票.*不一致/, "FAIL"],
  [/受領票流用/, "FAIL"],
  [/不正遷移/, "HOLD"],
  [/台帳世代競合/, "HOLD"],
  [/候補差し替え/, "HOLD"],
  [/確定直前.*競合/, "HOLD"],
  [/最新性UNKNOWN/, "UNKNOWN"],
  [/更新権限不足/, "HOLD"],
  [/全基準同時巻き戻り/, "UNKNOWN"],
];

async function testFaultMatrix(page, record) {
  await check(record, "Navigate to fault lab using in-page controls", async () => {
    await page.getByRole("navigation", { name: "画面" }).getByRole("link", { name: "故障実験" }).click();
    assert.equal(new URL(page.url()).hash, "#lab");
  });

  const options = await page.locator("#lab-fault option").evaluateAll((nodes) =>
    nodes.map(({ value, textContent }) => ({ value, name: textContent.trim() })),
  );
  await check(record, "22 distinct scenarios are offered", () => {
    assert.equal(options.length, 22);
    assert.equal(new Set(options.map((option) => option.value)).size, 22);
  });

  const normal = options.find((option) => /正常/.test(option.name));
  const cases = [[normal, "PASS"], ...faultExpectations.map(([name, result]) => [
    options.find((option) => name.test(option.name)),
    result,
    name.source,
  ])];
  for (const [option, expected, missing] of cases) {
    await check(record, option ? `Fault lab: ${option.name}` : `Missing fault: ${missing ?? "normal"}`, async () => {
      assert.ok(option, "Required control missing");
      await page.locator("#lab-fault").selectOption(option.value);
      await page.locator("#lab-run").click();
      const observed = page.getByTestId("lab-observed");
      await observed.waitFor({ state: "visible" });
      assert.equal(await observed.getAttribute("data-result"), expected);
      assert.equal(await page.getByTestId("lab-ledger-count").getAttribute("data-count"),
        expected === "PASS" ? "1" : "0");
      assert.ok((await page.locator("#lab-result li").last().innerText()).trim());
      await noHorizontalOverflow(page);
    });
  }

  await check(record, "Running controls leaves the working queue empty", async () => {
    assert.equal(await page.locator(".queue-item[data-request-id]").count(), 0);
  });
}

async function measureOffline(browser, engine, width) {
  const record = { engine, mode: "file", width, assertions: [] };
  const { context, page, errors, external } = await openContext(browser, width, pathToFileURL(filename).href);
  try {
    await check(record, "Standalone HTML loads with all seven navigation links", async () => {
      assert.match(await page.title(), /EAM/);
      assert.equal(await page.getByRole("navigation", { name: "画面" }).getByRole("link").count(), 7);
      assert.equal(await page.locator("#request-form [name=id]").count(), 1);
      await noHorizontalOverflow(page);
    });
    await testFaultMatrix(page, record);
    await check(record, "Casebook has public historical case rows", async () => {
      await page.getByRole("navigation", { name: "画面" }).getByRole("link", { name: "事例集" }).click();
      await page.locator("#casebook-list").waitFor({ state: "visible" });
      assert.match(await page.locator("#casebook-list").innerText(), /49230822454/);
      assert.match(await page.locator("#casebook-list").innerText(), /49229629443/);
      await noHorizontalOverflow(page);
    });
    await check(record, "An authorized historical case prefills the request without creating a row", async () => {
      const historical = page.locator(".case").filter({ hasText: "49230822454" });
      await historical.getByTestId("case-load").click();
      assert.equal(await field(page, "runId").inputValue(), "49230822454");
      assert.match(await page.locator("#request-mode").innerText(), /実案件由来/);
      assert.equal(await page.locator(".queue-item[data-request-id]").count(), 0);
    });
    await check(record, "No script exceptions or external requests", () => {
      assert.deepEqual(errors, []);
      assert.deepEqual(external, []);
    });
  } finally {
    await context.close();
  }
  return record;
}

const field = (page, name) => page.locator(`#request-form [name=${name}]`);
const row = (page, id) => page.locator(`.queue-item[data-request-id="${id}"]`);

async function fillDemo(page, id) {
  await page.locator("#demo-fill").click();
  await field(page, "id").fill(id);
  await page.locator("#request-submit").click();
}

async function selectRow(page, id) {
  await row(page, id).locator("button").click();
  await row(page, id).getByTestId("request-state").waitFor({ state: "visible" });
}

async function progressDemo(page, id) {
  const next = page.locator("#workflow-demo-next");
  let testedRoleSeparation = false;
  for (let count = 0; count < 15; count += 1) {
    if (!(await next.count()) || !(await next.isVisible()) || !(await next.isEnabled())) break;
    const before = await row(page, id).getByTestId("request-state").innerText();
    if (/完了/.test(before)) break;
    if (!testedRoleSeparation && before === "独立再取得待ち") {
      await page.locator('#workflow-action-form [name="actor"]').fill("隔離保存担当");
      await page.locator('#workflow-action-form [name="direct"]').check();
      await page.locator("#workflow-next").click();
      await page.locator('#operation-result[data-code="NOT_INDEPENDENT"]').waitFor();
      assert.equal(await row(page, id).getByTestId("request-state").innerText(), before);
      assert.equal(await row(page, id).getByTestId("request-verdict").innerText(), "HOLD");
      testedRoleSeparation = true;
    }
    const previousMessage = await page.locator("#operation-result").textContent();
    await next.click();
    await page.waitForFunction(({requestId, state, message}) => {
      const selected = document.querySelector(`[data-request-id="${requestId}"] [data-testid="request-state"]`);
      const result = document.querySelector("#operation-result");
      return selected?.innerText.trim() !== state || result?.textContent !== message;
    }, { requestId: id, state: before.trim(), message: previousMessage }, { timeout: 3000 });
  }
  assert.ok(testedRoleSeparation, "Must actively verify that the keeper cannot be the independent verifier");
}

async function measureStored(browser, engine, url) {
  const record = { engine, mode: "loopback IndexedDB", width: 390, assertions: [] };
  const { context, page, errors, external } = await openContext(browser, record.width, url);
  const id = "BROWSER-CONTRACT-001";
  const racingIds = ["BROWSER-RACE-A", "BROWSER-RACE-B"];
  let raceWinner;
  try {
    await check(record, "Submit a distinct synthetic request through the form", async () => {
      await fillDemo(page, id);
      await row(page, id).waitFor({ state: "visible" });
      await selectRow(page, id);
      assert.match(await row(page, id).getByTestId("request-state").innerText(), /確認/);
      assert.doesNotMatch(await page.locator("#receipt-detail").innerText(), /SHA-256/);
      await noHorizontalOverflow(page);
    });
    await check(record, "Search and state filters select the appropriate request", async () => {
      await page.locator("#queue-search").fill("DOES-NOT-EXIST");
      assert.equal(await row(page, id).count(), 0);
      await page.locator("#queue-search").fill(id);
      assert.equal(await row(page, id).count(), 1);
      await page.locator("#queue-mode").selectOption("done");
      assert.equal(await row(page, id).count(), 0);
      await page.locator("#queue-mode").selectOption("");
      await page.locator("#queue-search").fill("");
    });
    await check(record, "Normal workflow reaches one completed, isolated ledger row", async () => {
      await selectRow(page, id);
      await progressDemo(page, id);
      assert.match(await row(page, id).getByTestId("request-state").innerText(), /完了/);
      assert.match(await row(page, id).getByTestId("request-verdict").innerText(), /PASS/);
      assert.match(await page.locator("#receipt-detail").innerText(), /保存受領票/);
      assert.match(await page.locator("#receipt-detail").innerText(), /独立照合/);
      assert.match(await page.locator("#ledger-detail").innerText(), /世代/);
      await noHorizontalOverflow(page);
    });
    await check(record, "Work and separate receipts survive a browser reload", async () => {
      await page.reload({ waitUntil: "domcontentloaded" });
      await row(page, id).waitFor({ state: "visible" });
      await selectRow(page, id);
      assert.match(await row(page, id).getByTestId("request-state").innerText(), /完了/);
      assert.match(await page.locator("#receipt-detail").innerText(), /保存受領票/);
      assert.match(await page.locator("#receipt-detail").innerText(), /独立照合/);
    });
    await check(record, "Two browser tabs cannot create duplicate evidence requests", async () => {
      const other = await context.newPage();
      other.setDefaultTimeout(3500);
      await other.clock.setFixedTime(scenarioClock);
      await other.goto(url, { waitUntil: "domcontentloaded" });
      for (const [index, tab] of [page, other].entries()) {
        await tab.locator("#demo-fill").click();
        await field(tab, "id").fill(racingIds[index]);
        await field(tab, "runId").fill("12345678");
        await field(tab, "source").fill("https://github.com/example/workflow/actions/runs/12345678");
      }
      await Promise.all([page, other].map((tab) => tab.locator("#request-submit").click()));
      await Promise.all([page, other].map((tab) =>
        tab.locator("#operation-result").waitFor({ state: "visible" })));
      await page.reload({ waitUntil: "domcontentloaded" });
      await row(page, id).waitFor({ state: "visible" });
      const existing = [];
      for (const racingId of racingIds) {
        if (await row(page, racingId).count()) {
          const verdict = await row(page, racingId).getByTestId("request-verdict").innerText();
          existing.push({ id: racingId, verdict });
        }
      }
      const accepted = existing.filter(({verdict}) => verdict === "PASS");
      assert.equal(accepted.length, 1);
      raceWinner = accepted[0].id;
      await selectRow(page, raceWinner);
      await page.locator("#workflow-next").click();
      await page.waitForFunction((requestId) => document.querySelector(
        `[data-request-id="${requestId}"] [data-testid="request-state"]`,
      )?.innerText.includes("原証拠取得待ち"), accepted[0].id, { timeout: 3000 });
      await other.close();
    });
    await check(record, "Manual acquisition rejects a different tree then accepts a matching observation", async () => {
      assert.ok(raceWinner, "Race control did not establish an accepted request");
      await selectRow(page, raceWinner);
      const input = (name) => page.locator(`#workflow-action-form [name=${name}]`);
      const enter = async (tree) => {
        await input("evidenceId").fill("BROWSER-CHECKOUT-1");
        await input("bytes").fill("4096");
        await input("sha256").fill("d".repeat(64));
        await input("checkout").fill("a".repeat(40));
        await input("tree").fill(tree);
        await input("source").fill("https://github.com/example/workflow/actions/runs/12345678");
        await input("crcPassed").fill("3");
        await input("crcTotal").fill("3");
        await input("zipValid").check();
        await page.locator("#workflow-next").click();
      };
      await enter("c".repeat(40));
      await page.locator('#operation-result[data-code="CHECKOUT_MISMATCH"]').waitFor();
      assert.match(await row(page, raceWinner).getByTestId("request-state").innerText(), /原証拠取得待ち/);
      await enter("b".repeat(40));
      await page.locator('#operation-result[data-code="ACQUIRED"]').waitFor();
      assert.match(await row(page, raceWinner).getByTestId("request-state").innerText(), /証拠分類待ち/);
    });
    await check(record, "No script exceptions or external requests during workflow", () => {
      assert.deepEqual(errors, []);
      assert.deepEqual(external, []);
    });
  } finally {
    await context.close();
  }
  return record;
}

async function measureListingHold(browser, engine) {
  const record = { engine, mode: "file historical listing hold", width: 390, assertions: [] };
  const { context, page, errors, external } = await openContext(browser, record.width, pathToFileURL(filename).href);
  const artifactCases = [
    { caseId: "LM-48236119348-16253040410", requestId: "CASE-LM-48236119348-16253040410" },
    { caseId: "LM-48236119348-16252995024", requestId: "BROWSER-EDITED-LISTING-HOLD", editedArtifactId: "16252995024" },
  ];
  const runLogCase = "LM-48236119348-attempt1-logs";
  const ledgerCount = () => page.locator("#ledger-detail")
    .getByText("登録済み", { exact: true }).locator("..").locator("dd");
  const load = async (caseId, id = `CASE-${caseId}`, editedArtifactId) => {
    await page.locator(`[data-case-id="${caseId}"]`).click();
    assert.equal(await field(page, "id").inputValue(), `CASE-${caseId}`);
    if (id !== `CASE-${caseId}`) await field(page, "id").fill(id);
    if (editedArtifactId) await field(page, "artifactId").fill("9999999999");
    await page.locator("#request-submit").click();
    await row(page, id).waitFor();
    await selectRow(page, id);
    if (editedArtifactId) {
      assert.equal(await page.locator("#workflow-demo-next").count(), 0);
      await page.locator("#request-edit").click();
      assert.equal(await field(page, "artifactId").inputValue(), "9999999999");
      await field(page, "artifactId").fill(editedArtifactId);
      await page.locator("#request-submit").click();
      await page.locator('#operation-result[data-code="CHANGED"]').waitFor();
      assert.equal(await page.locator("#workflow-demo-next").count(), 1);
    }
    return id;
  };

  try {
    for (const { caseId, requestId, editedArtifactId } of artifactCases) {
      await check(record, `Historical Loading artifact stops before listing: ${caseId} as ${requestId}`, async () => {
        const id = await load(caseId, requestId, editedArtifactId);
        const next = page.locator("#workflow-next");
        for (let count = 0; count < 12; count += 1) {
          const action = await next.getAttribute("data-command");
          if (action === "compare") break;
          await page.locator("#workflow-demo-next").click();
          await page.waitForFunction((previous) => document.querySelector("#workflow-next")
            ?.getAttribute("data-command") !== previous, action, { timeout: 3000 });
        }
        assert.equal(await next.getAttribute("data-command"), "compare");
        const verify = page.locator("#receipt-detail").getByText("照合判定", { exact: true }).locator("..").locator("dd");
        assert.equal(await verify.innerText(), "PASS");
        await next.click();
        await page.locator('#operation-result[data-code="FRESHNESS_UNKNOWN"]').waitFor();
        assert.equal(await row(page, id).getByTestId("request-state").innerText(), "台帳登録審査待ち");
        assert.equal(await row(page, id).getByTestId("request-verdict").innerText(), "UNKNOWN");
        assert.equal(await ledgerCount().innerText(), "0 件");
        assert.equal(await next.getAttribute("data-command"), "compare");
      });
    }

    await check(record, "Historical Loading Run log never invents missing provenance", async () => {
      const id = await load(runLogCase);
      assert.match(await page.locator("#operation-result").getAttribute("data-code"), /INPUT_MISSING|PROVENANCE_UNKNOWN/);
      assert.equal(await row(page, id).getByTestId("request-state").innerText(), "依頼内容確認待ち");
      assert.equal(await ledgerCount().innerText(), "0 件");
    });

    await check(record, "Standalone reload preserves the historical hold and zero ledger writes", async () => {
      await page.reload({ waitUntil: "domcontentloaded" });
      for (const { requestId } of artifactCases) {
        await row(page, requestId).waitFor({ state: "visible" });
        await selectRow(page, requestId);
        assert.equal(await row(page, requestId).getByTestId("request-verdict").innerText(), "UNKNOWN");
        assert.equal(await ledgerCount().innerText(), "0 件");
      }
      assert.deepEqual(errors, []);
      assert.deepEqual(external, []);
      await noHorizontalOverflow(page);
    });
  } finally {
    await context.close();
  }
  return record;
}

async function main() {
  const html = readFileSync(filename);
  const { server, url } = await serve(html);
  const results = {
    html: filename,
    htmlBytes: html.length,
    htmlSha256: createHash("sha256").update(html).digest("hex"),
    date: new Date().toISOString(),
    platform: process.platform,
    architecture: process.arch,
    node: process.version,
    playwright: require("playwright/package.json").version,
    scenarioClock: scenarioClock.toISOString(),
    browsers: {},
    measurements: [],
  };
  try {
    const engines = requestedBrowser === "all" ? ["chromium", "webkit"] : [requestedBrowser];
    for (const engine of engines) {
      assert.ok(["chromium", "webkit"].includes(engine), `Unknown browser: ${engine}`);
      const browser = await launch(engine);
      results.browsers[engine] = browser.version();
      try {
        for (const width of offlineWidths) {
          results.measurements.push(await measureOffline(browser, engine, width));
        }
        results.measurements.push(await measureStored(browser, engine, url));
        results.measurements.push(await measureListingHold(browser, engine));
      } finally {
        await browser.close();
      }
    }
  } finally {
    server.close();
    console.log(JSON.stringify(results, null, 2));
  }
  if (results.measurements.some((record) => record.assertions.some((item) => item.status !== "PASS"))) {
    process.exitCode = 1;
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
