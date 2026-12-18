"use strict";

(() => {
  const byId = id => document.getElementById(id);
  const fmtDate = value => value ? String(value).replace("T", " ").replace(/:00\.000Z$/, " UTC") : "不明";
  const fmtNumber = new Intl.NumberFormat("ja-JP");
  const bytes = value => Number.isSafeInteger(value) ? `${fmtNumber.format(value)} B` : "未確認";
  const present = value => value !== undefined && value !== null && value !== "";
  const simple = value => present(value) ? String(value) : "—";

  function element(tag, text, attrs = {}) {
    const item = document.createElement(tag);
    if (present(text)) item.textContent = text;
    for (const [name, value] of Object.entries(attrs)) item.setAttribute(name, value);
    return item;
  }

  function fieldList(entries, className = "values") {
    const list = element("dl", null, {"class": className});
    for (const [term, value] of entries) {
      const group = element("div");
      group.append(element("dt", term), element("dd", simple(value)));
      list.append(group);
    }
    return list;
  }

  function empty(text = "作業待ちから依頼を選択してください。") {
    return element("p", text, {"class":"empty"});
  }

  function badge(verdict) {
    return element("span", verdict, {"class":"badge", "data-result":verdict, "data-testid":"request-verdict"});
  }

  function button(text, attrs = {}) {
    return element("button", text, {type:"button", ...attrs});
  }

  function installStore() {
    let memory = EAM25.createWorkspace();
    const key = "isolation";
    const databaseName = "eam25-isolated-manager";
    const storeName = "workspaces";
    let channel;
    let temporary = false;

    const dbPromise = new Promise(resolve => {
      if (!globalThis.indexedDB) {
        resolve(null);
        return;
      }
      try {
        const request = indexedDB.open(databaseName, 1);
        let done = false;
        const finish = database => {
          if (done) {
            database?.close();
            return;
          }
          done = true;
          resolve(database);
        };
        request.onupgradeneeded = () => request.result.createObjectStore(storeName);
        request.onsuccess = () => finish(request.result);
        request.onerror = () => finish(null);
        request.onblocked = () => finish(null);
      } catch {
        resolve(null);
      }
    });

    return {
      async ready(refresh) {
        const db = await dbPromise;
        temporary = !db;
        if (db && globalThis.BroadcastChannel) {
          try {
            channel = new BroadcastChannel(databaseName);
            channel.onmessage = () => refresh();
          } catch {
            // A tab can still refresh its snapshot on focus.
          }
        }
        db?.addEventListener("versionchange", () => {
          db.close();
          byId("storage-status").textContent = "ストレージが更新されました。画面を開き直してください。";
        });
        return !temporary;
      },
      async transact(command) {
        const db = await dbPromise;
        if (temporary || !db) {
          if (!command) return {state:memory};
          const result = applyCommand(memory, command);
          memory = result.state;
          return result;
        }
        return new Promise((resolve, reject) => {
          let result;
          let failure;
          const transaction = db.transaction(storeName, command ? "readwrite" : "readonly");
          const store = transaction.objectStore(storeName);
          const read = store.get(key);
          read.onsuccess = () => {
            const current = read.result ?? EAM25.createWorkspace();
            try {
              result = command ? applyCommand(current, command) : {state:current};
              if (command && result.state !== current) store.put(result.state, key);
            } catch (error) {
              failure = error;
              transaction.abort();
            }
          };
          transaction.oncomplete = () => {
            if (command && channel) channel.postMessage("updated");
            resolve(result);
          };
          transaction.onabort = () => reject(failure ?? transaction.error ?? new Error("隔離ストレージの更新が中断されました。"));
        });
      }
    };
  }

  const workspaceStore = installStore();

  const entryFields = [
    ["id", "依頼ID", "text", "例 EAM-REQ-001"],
    ["project", "プロジェクト名"],
    ["repository", "リポジトリ", "text", "所有者名/リポジトリ名"],
    ["reference", "関連Issue・PR", "text", "IssueまたはPRの参照"],
    ["runId", "Run ID", "text"],
    ["attempt", "attempt", "number"],
    ["head", "対象 HEAD"],
    ["tree", "対象 tree"],
    ["kind", "証拠種別", "text", "例 run-log-zip"],
    ["artifactId", "Artifact ID", "text", "artifact-zip の場合に入力"],
    ["classification", "証拠分類", "text", "例 general-ci"],
    ["source", "取得元", "text", "短寿命URLや認証情報は入力しないでください"],
    ["expiresAt", "取得期限", "text", "2026-12-31T23:59:59+09:00", "日付またはタイムゾーン付き日時。不明は空欄"],
    ["retainUntil", "希望保持期限", "text", "2027-12-31T23:59:59+09:00"],
    ["plannedBytes", "保存予定容量 (B)", "number"],
    ["priority", "優先度", "select", [["normal","通常"], ["high","高"], ["low","低"]]],
    ["requester", "依頼担当者"],
    ["assignee", "作業担当者"],
    ["standard", "適用規約・標準"]
  ];

  const acquisitionFields = [
    ["evidenceId", "証拠 ID"], ["bytes", "原物サイズ (B)", "number"],
    ["sha256", "原物 SHA-256"], ["checkout", "実checkout HEAD"],
    ["zipValid", "ZIP 構造確認", "checkbox"], ["crcPassed", "CRC 合格件数", "number"],
    ["crcTotal", "CRC 検査件数", "number"]
  ];

  const receiptFields = [
    ["id", "保存受領票 ID"], ["evidenceId", "証拠 ID"], ["bytes", "保存サイズ (B)", "number"],
    ["sha256", "保存物 SHA-256"], ["zipValid", "ZIP 構造確認", "checkbox"],
    ["crcPassed", "CRC 合格件数", "number"], ["crcTotal", "CRC 検査件数", "number"],
    ["storeId", "保存先認定 ID"], ["retentionUntil", "保持期限", "text", "2027-12-31T23:59:59+09:00"],
    ["restoreRef", "隔離試験用の復元参照"]
  ];

  const readbackFields = [
    ["id", "独立照合票 ID"], ["receiptId", "保存受領票 ID"], ["evidenceId", "証拠 ID"],
    ["fromStoreId", "直接再取得した認定先 ID"], ["bytes", "再取得サイズ (B)", "number"],
    ["sha256", "再取得物 SHA-256"], ["zipValid", "ZIP 構造確認", "checkbox"],
    ["crcPassed", "CRC 合格件数", "number"], ["crcTotal", "CRC 検査件数", "number"],
    ["direct", "保存先から直接再取得", "checkbox"], ["fullBytesMatch", "原物と全バイト一致", "checkbox"],
    ["provenanceMatch", "対象・来歴一致", "checkbox"]
  ];

  const actions = {
    review: ["confirm", "依頼内容を確認", []],
    acquisition: ["acquire", "原証拠の取得結果を記録", acquisitionFields],
    classification: ["classify", "証拠分類を確定", [["classification", "確認した証拠分類"]]],
    destination: ["qualify", "保存先の適格性を確認", [["storeId", "保存先認定 ID"]]],
    capacity: ["capacity", "容量・保持条件を確認", [["individualConfirmed", "90% 以上の個別確認を実施済み", "checkbox"]]],
    save: ["save", "保存受領票を登録", receiptFields],
    independent: ["readback", "直接再取得を記録", readbackFields],
    bytes: ["verify", "全バイトと来歴を照合", []],
    ledger: ["compare", "台帳登録候補を照合", []],
    conflict: ["reconcile", "最新世代を再確認", []],
    approval: ["approve", "隔離候補を承認", []]
  };

  let workspace = EAM25.createWorkspace();
  let selectedId = "";
  let editingId = "";
  let editingBase = null;
  let pending = false;
  let refreshId = 0;
  let localDemoSequence = 0;

  function formField([name, title, type = "text", options = "", help = ""], value) {
    const wrap = element("label");
    const caption = element("span", title);
    const input = element(type === "select" ? "select" : "input", null, {name});
    if (type === "select") {
      for (const [key, label] of options) input.add(new Option(label, key));
      if (present(value) && !options.some(([key]) => key === value)) input.add(new Option(value, value));
    } else {
      input.type = type;
      if (type === "number") {
        input.min = "0";
        input.step = "1";
      }
      if (type === "text" && options) input.placeholder = options;
    }
    if (type === "checkbox") {
      input.checked = value === true;
      wrap.classList.add("check-field");
    } else if (present(value)) {
      input.value = value;
    }
    wrap.append(caption, input);
    if (help) wrap.append(element("span", help, {"class":"hint"}));
    return wrap;
  }

  function fieldsFrom(form) {
    return Object.fromEntries([...form.elements]
      .filter(item => item.name && (item.tagName === "INPUT" || item.tagName === "SELECT"))
      .map(item => {
        if (item.type === "checkbox") return [item.name, item.checked];
        if (item.type === "number" && item.value !== "") return [item.name, item.valueAsNumber];
        return [item.name, item.value.trim()];
      }));
  }

  function renderEntry(values = {}) {
    byId("request-fields").replaceChildren(...entryFields.map(field => formField(field, values[field[0]])));
    const form = byId("request-form");
    form.elements.namedItem("id").readOnly = Boolean(editingId);
    editingBase = editingId ? fieldsFrom(form) : null;
    byId("request-submit").textContent = editingId ? "依頼を更新" : "依頼を受付";
    byId("request-reset").hidden = !editingId;
    byId("demo-fill").hidden = Boolean(editingId);
    byId("request-mode").textContent = editingId ? `${editingId} を編集中` : "";
  }

  function expiresSoon(request) {
    if (!request.fields.expiresAt) return false;
    const value = Date.parse(request.fields.expiresAt);
    const now = Date.now();
    return Number.isFinite(value) && value <= now + 7 * 864e5;
  }

  const stopped = request => ["HOLD", "FAIL", "UNKNOWN", "NOT_TESTED"].includes(request.verdict);
  const priorityName = key => ({"high":"高", "normal":"通常", "low":"低"})[key] ?? key;

  function renderDashboard(requests) {
    const available = [
      ["保全依頼", requests.length],
      ["原証拠取得待ち", requests.filter(r => r.state === "acquisition").length],
      ["保存待ち", requests.filter(r => r.state === "save").length],
      ["独立照合待ち", requests.filter(r => ["independent", "bytes"].includes(r.state)).length],
      ["台帳登録待ち", requests.filter(r => ["ledger", "conflict", "approval"].includes(r.state)).length],
      ["HOLD", requests.filter(r => r.verdict === "HOLD").length],
      ["取得期限接近", requests.filter(r => r.state !== "complete" && expiresSoon(r)).length],
      ["取得期限不明", requests.filter(r => r.state !== "complete" && !r.fields.expiresAt).length]
    ];
    byId("metrics").replaceChildren(...fieldList(available).children);
    const projects = new Map();
    for (const request of requests) {
      const name = request.fields.project || "プロジェクト未入力";
      if (!projects.has(name)) projects.set(name, []);
      projects.get(name).push(request);
    }
    const container = byId("project-summary");
    container.replaceChildren(...[...projects.entries()].map(([project, records]) => {
      const item = element("div", null, {"class":"record"});
      item.append(element("h3", project));
      const next = records.find(r => r.state !== "complete");
      item.append(fieldList([
        ["依頼", records.length], ["完了", records.filter(r => r.state === "complete").length],
        ["停止中", records.filter(stopped).length],
        ["次の作業", next ? (next.next ?? next.nextAction ?? actions[next.state]?.[1] ?? EAM25.states[next.state]) : "—"]
      ]));
      return item;
    }));
    if (!projects.size) container.append(empty("登録された保全依頼はありません。"));
  }

  function setOptions(id, values, label = value => value) {
    const select = byId(id);
    const selected = select.value;
    const options = [...new Set(values.filter(present))].sort((a, b) => String(a).localeCompare(String(b), "ja"));
    select.replaceChildren(new Option("すべて", ""), ...options.map(value => new Option(label(value), value)));
    if (options.includes(selected)) select.value = selected;
  }

  function rowText(row) {
    const state = EAM25.states[row.state] ?? row.state;
    const label = element("span", state, {"data-testid":"request-state"});
    const rowTitle = button(row.fields.id || "ID未入力", {"aria-pressed":String(row.fields.id === selectedId)});
    const rowElement = element("article", null, {"class":"queue-item", "data-request-id":row.fields.id});
    rowTitle.addEventListener("click", () => {
      selectedId = row.fields.id;
      render();
      byId("work-detail").scrollIntoView({block:"nearest"});
      byId("work-heading")?.focus();
    });
    const header = element("div", null, {"class":"queue-top"});
    header.append(rowTitle, label, badge(row.verdict));
    rowElement.append(header, element("p", [
      row.fields.project, row.fields.assignee, priorityName(row.fields.priority),
      `取得期限 ${fmtDate(row.fields.expiresAt)}`,
      present(row.fields.runId) ? `Run ${row.fields.runId}/${row.fields.attempt || "?"}` : ""
    ].filter(present).join(" · "), {"class":"muted"}));
    if (row.reason) rowElement.append(element("p", row.reason));
    const next = row.next ?? row.nextAction ?? actions[row.state]?.[1] ?? "";
    if (next) rowElement.append(element("p", `次の作業 ${next}`));
    return rowElement;
  }

  function filterQueue(requests) {
    const search = byId("queue-search").value.trim().toLocaleLowerCase("ja");
    const project = byId("queue-project").value;
    const assignee = byId("queue-assignee").value;
    const priority = byId("queue-priority").value;
    const reason = byId("queue-reason").value;
    const mode = byId("queue-mode").value;
    const matchesMode = {
      due: r => r.state !== "complete" && expiresSoon(r),
      unknown: r => r.state !== "complete" && !r.fields.expiresAt,
      hold: stopped,
      next: r => r.state !== "complete",
      done: r => r.state === "complete",
      "": () => true
    };
    return requests.filter(r => {
      const f = r.fields;
      const haystack = [f.id, f.project, f.repository, f.reference, f.runId, f.assignee, f.requester, r.reason].join(" ").toLocaleLowerCase("ja");
      return (!search || haystack.includes(search)) && (!project || f.project === project) &&
        (!assignee || f.assignee === assignee) && (!priority || f.priority === priority) &&
        (!reason || r.reason === reason) && matchesMode[mode](r);
    });
  }

  function renderQueue(requests) {
    setOptions("queue-project", requests.map(row => row.fields.project));
    setOptions("queue-assignee", requests.map(row => row.fields.assignee));
    setOptions("queue-priority", requests.map(row => row.fields.priority), priorityName);
    setOptions("queue-reason", requests.filter(stopped).map(row => row.reason));
    const matches = filterQueue(requests);
    byId("queue-rows").replaceChildren(...(matches.length ? matches.map(rowText) : [empty("条件に一致する依頼はありません。")]));
  }

  function newCommand(type, id, data, actor) {
    return {type, id, data, actor, at:new Date().toISOString()};
  }

  async function refresh() {
    if (pending) return;
    const ticket = ++refreshId;
    try {
      const {state} = await workspaceStore.transact();
      if (ticket === refreshId && !pending) {
        workspace = state;
        render();
      }
    } catch (error) {
      operation({code:"STORAGE", verdict:"FAIL", message:error.message});
    }
  }

  function operation(result) {
    const node = byId("operation-result");
    node.hidden = false;
    node.dataset.result = result.verdict ?? "";
    node.dataset.code = result.code ?? "";
    node.textContent = [result.verdict, result.message].filter(present).join(" · ");
  }

  async function dispatch(command) {
    if (pending || !command) return null;
    pending = true;
    refreshId += 1;
    const clicked = document.activeElement;
    if (clicked instanceof HTMLButtonElement) clicked.disabled = true;
    try {
      const result = await workspaceStore.transact(command);
      workspace = result.state;
      if (Object.hasOwn(workspace.requests, command.id)) selectedId = command.id;
      operation(result);
      return result;
    } catch (error) {
      operation({code:"STORAGE", verdict:"FAIL", message:error.message});
      return null;
    } finally {
      pending = false;
      if (clicked instanceof HTMLButtonElement) clicked.disabled = false;
      render();
    }
  }

  function detailFor(req) {
    const details = element("details");
    details.append(element("summary", "依頼内容と変更履歴"));
    const f = req.fields;
    details.append(fieldList([
      ["リポジトリ", f.repository], ["関連Issue・PR", f.reference],
      ["Run / attempt", `${simple(f.runId)} / ${simple(f.attempt)}`],
      ["Artifact ID", f.artifactId], ["対象 HEAD", f.head], ["対象 tree", f.tree], ["分類", f.classification],
      ["取得元", f.source], ["取得期限", fmtDate(f.expiresAt)], ["希望保持期限", fmtDate(f.retainUntil)],
      ["保存予定容量", bytes(f.plannedBytes)], ["依頼担当", f.requester],
      ["作業担当", f.assignee], ["適用規約・標準", f.standard]
    ]));
    const lastReviewed = req.reviewedFields ?? req.candidate?.fields;
    if (lastReviewed) {
      const difference = entryFields.filter(([key]) => lastReviewed[key] !== f[key]);
      if (difference.length) {
        const changes = element("div", null, {"class":"inset"});
        changes.append(element("h3", "前回照合時からの変更"), fieldList(difference.map(([key, name]) => [
          name, `${simple(lastReviewed[key])} → ${simple(f[key])}`
        ])));
        details.append(changes);
      }
    }
    if (req.history?.length) {
      const history = element("ol", null, {"class":"history"});
      for (const item of req.history) {
        const changes = normalChanges(item.changes);
        const label = [item.at, item.actor, item.type ?? item.action, item.verdict ?? item.result, item.message].filter(present).join(" · ");
        const line = element("li", label);
        if (changes.length) line.append(fieldList(changes));
        history.append(line);
      }
      details.append(history);
    }
    return details;
  }

  function normalChanges(changes) {
    if (!changes) return [];
    return changes.map(({field, before, after}) => [
      entryFields.find(([key]) => key === field)?.[1] ?? field,
      `${simple(before)} → ${simple(after)}`
    ]);
  }

  function assigneeForm(req) {
    const details = element("details");
    details.append(element("summary", "担当者を変更"));
    const form = element("form", null, {"class":"form-actions"});
    const next = formField(["assignee", "変更後の担当者"], req.fields.assignee);
    const actor = formField(["actor", "変更を記録する担当者"], req.fields.requester);
    const submit = element("button", "担当者を変更", {type:"submit"});
    form.append(next, actor, submit);
    form.addEventListener("submit", event => {
      event.preventDefault();
      const values = fieldsFrom(form);
      dispatch(newCommand("assign", req.fields.id, {assignee:values.assignee}, values.actor));
    });
    details.append(form);
    return details;
  }

  function caseFor(req) {
    return caseRecords.find(record => record.repository.toLowerCase() === String(req.fields.repository).toLowerCase() &&
      String(record.runId) === String(req.fields.runId) && String(record.attempt) === String(req.fields.attempt) &&
      String(record.artifactId ?? "") === String(req.fields.artifactId ?? "") &&
      EAM25.caseFields?.(req.fields.id, record)?.kind === req.fields.kind &&
      EAM25.caseFields?.(req.fields.id, record)?.source === req.fields.source);
  }

  function applyCommand(current, command) {
    const existing = Object.hasOwn(current.requests, command.id) ? current.requests[command.id].fields : {};
    const fields = {...existing, ...command.data, id: command.id};
    const record = caseFor({fields});
    if (record?.expectedOutcome === "ISOLATED_LISTING_HOLD") {
      return EAM25.apply(current, {...command, caseContext:"LISTING_FRESHNESS_UNKNOWN"});
    }
    return EAM25.apply(current, command);
  }

  function synthetic(req) {
    const demo = EAM25.demoFields(req.fields.id);
    return demo.repository === req.fields.repository && req.fields.source === `https://github.com/${demo.repository}/actions/runs/${req.fields.runId}`;
  }

  function workflowForm(req) {
    const record = caseFor(req);
    const actionDefinition = req.state === "approval" && (req.approval || req.approvedBy)
      ? ["commit", "隔離台帳へ確定", []] : actions[req.state];
    if (!actionDefinition) return null;
    const [type, title, expectedFields] = actionDefinition;
    const fields = type === "acquire" ? [...expectedFields,
      ["tree", "実checkout tree"], ["source", "実際の取得元"]
    ] : expectedFields;
    const form = element("form", null, {id:"workflow-action-form"});
    const grid = element("div", null, {"class":"field-grid"});
    const data = {
      classification:req.fields.classification,
      evidenceId:req.acquisition?.evidenceId ?? req.evidence?.evidenceId,
      receiptId:req.receipt?.id
    };
    for (const field of fields) grid.append(formField(field, data[field[0]]));
    const needsSeparateActor = ["readback", "verify", "approve"].includes(type);
    const actor = formField(["actor", "この工程の担当者", "text",
      needsSeparateActor ? "保存担当と異なる照合・審査担当" : ""],
    type === "verify" ? req.readback?.verifier : (needsSeparateActor ? "" : req.fields.assignee));
    actor.querySelector("input").required = true;
    grid.append(actor);
    const buttons = element("div", null, {"class":"form-actions"});
    buttons.append(element("button", title, {id:"workflow-next", type:"submit", "class":"primary", "data-command":type}));
    if (record || synthetic(req)) {
      const demo = button(record ? "事例の次工程を再現" : "合成例の次工程", {id:"workflow-demo-next"});
      demo.addEventListener("click", async () => {
        const planned = record ? EAM25.casePlan(workspace, req.fields.id, record) : EAM25.demoCommand(workspace, req.fields.id);
        if (!planned) {
          operation({code:"NO_ACTION", verdict:"HOLD", message:"この事例に実行できる次工程がありません。"});
          return;
        }
        await dispatch(planned.command ?? planned);
        byId("workflow-demo-next")?.focus({preventScroll:true});
      });
      buttons.append(demo);
    }
    form.append(grid, buttons);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      const {actor: actorName, ...payload} = fieldsFrom(form);
      await dispatch(newCommand(type, req.fields.id, payload, actorName));
      byId("workflow-next")?.focus({preventScroll:true});
    });
    return form;
  }

  function renderWork(req) {
    const container = byId("work-detail");
    container.hidden = !req;
    if (!req) {
      container.replaceChildren();
      return;
    }
    const head = element("div", null, {"class":"section-head"});
    const title = element("h3", `${req.fields.id} の作業`, {id:"work-heading", tabindex:"-1"});
    const edit = button("依頼を編集", {id:"request-edit"});
    edit.addEventListener("click", () => {
      editingId = req.fields.id;
      renderEntry(req.fields);
      byId("requests").scrollIntoView({block:"start"});
      byId("request-form").elements.namedItem("project").focus();
    });
    head.append(title);
    if (req.state !== "complete") head.append(edit);
    container.replaceChildren(head, fieldList([
      ["作業状態", EAM25.states[req.state] ?? req.state],
      ["判定", req.verdict],
      ["停止理由", req.reason],
      ["次の作業", req.next ?? req.nextAction ?? actions[req.state]?.[1]]
    ]));
    const capacity = workspace.capacity;
    if (req.state === "capacity" && capacity) {
      container.append(fieldList([
        ["共用容量確認", capacity.account],
        ["確認日時", fmtDate(capacity.observedAt)],
        ["確認元", capacity.source ?? "隔離試験用容量票"],
        ["適用範囲", capacity.scope ?? "アカウント共通"],
        ["有効期限", fmtDate(capacity.validUntil)],
        ["使用量 / 総容量", `${bytes(capacity.used)} / ${bytes(capacity.total)}`],
        ["予約済み容量", bytes(capacity.reserved)]
      ]));
    }
    const workflow = workflowForm(req);
    if (workflow) container.append(workflow);
    if (req.state !== "complete") container.append(assigneeForm(req));
    container.append(detailFor(req));
  }

  function proof(verification, label) {
    const value = verification?.[label];
    return typeof value === "boolean" ? (value ? "一致・確認済み" : "不一致・未確認") : value;
  }

  function renderReceipts(req) {
    const container = byId("receipt-detail");
    if (!req) {
      container.replaceChildren(empty());
      return;
    }
    const receiptBox = element("div", null, {"class":"inset"});
    const verifyBox = element("div", null, {"class":"inset"});
    const acquisition = req.acquisition ?? req.evidence;
    const r = req.receipt;
    const readback = req.readback;
    const v = req.verification ?? readback;
    const crc = row => present(row?.crcTotal) ? `${row.crcPassed}/${row.crcTotal}` : "未確認";
    receiptBox.append(element("h3", "保存受領票"), r ? fieldList([
      ["受領票 ID", r.id], ["証拠 ID", r.evidenceId],
      ["取得元", r.source ?? acquisition?.source ?? req.fields.source],
      ["保存サイズ", bytes(r.bytes)], ["SHA-256", r.sha256],
      ["ZIP / CRC", `${simple(proof(r, "zipValid"))} · ${crc(r)}`],
      ["保存先認定 ID", r.storeId], ["保存日時", fmtDate(r.savedAt ?? r.at)],
      ["保持期限", fmtDate(r.retentionUntil)], ["保存担当", r.keeper ?? r.actor],
      ["復元参照", r.restoreRef], ["適用規約", r.standard ?? req.fields.standard]
    ]) : empty("保存受領票は未登録です。"));
    verifyBox.append(element("h3", "独立照合票"), v ? fieldList([
      ["照合票 ID", v.id], ["対象受領票", v.receiptId], ["対象証拠", v.evidenceId],
      ["独立担当", v.verifier ?? v.actor], ["直接再取得元", v.fromStoreId],
      ["再取得日時", fmtDate(v.retrievedAt ?? v.at)],
      ["原物 / 再取得サイズ", `${bytes(acquisition?.bytes ?? r?.bytes)} / ${bytes(v.bytes)}`],
      ["原物 / 再取得 SHA-256", `${simple(acquisition?.sha256 ?? r?.sha256)} / ${simple(v.sha256)}`],
      ["直接再取得", proof(v, "direct")], ["全バイト", proof(v, "fullBytesMatch")],
      ["ZIP / CRC", `${simple(proof(v, "zipValid"))} · ${crc(v)}`],
      ["来歴", proof(v, "provenanceMatch")],
      ["照合判定", req.verification ? (v.verdict ?? v.result ?? "確認済み") : "全バイト照合待ち"],
      ["不一致", v.mismatches?.join("・") || (req.verdict === "FAIL" ? req.reason : "")]
    ]) : empty("独立した照合結果は未登録です。"));
    container.replaceChildren(receiptBox, verifyBox);
  }

  function renderLedger(req) {
    const container = byId("ledger-detail");
    const ledger = workspace.ledger;
    const candidate = req?.candidate;
    const review = req?.review;
    const generation = review?.generation ?? review?.observedGeneration ?? req?.reviewedGeneration;
    const status = [
      ["現在の隔離台帳世代", ledger.generation],
      ["独立世代下限", ledger.floor],
      ["最新性", ledger.freshness],
      ["更新権限", ledger.canWrite ? "あり" : "なし"],
      ["登録済み", `${ledger.rows.length} 件`]
    ];
    container.replaceChildren(fieldList(status));
    if (!req) {
      container.append(empty());
      return;
    }
    const box = element("div", null, {"class":"inset"});
    const key = candidate?.key ?? EAM25.evidenceKey(req.fields);
    const prior = ledger.rows.find(row => row.key === key);
    const info = [
      ["選択中の依頼", req.fields.id],
      ["照合時の世代", generation],
      ["世代競合", present(generation) && generation !== ledger.generation && req.state !== "complete" ? "再照合が必要" : (present(generation) ? "照合済み" : "未照合")],
      ["原証拠", candidate?.evidence?.evidenceId ?? req.receipt?.evidenceId],
      ["保存受領票", candidate?.preservationReceipt?.id ?? req.receipt?.id],
      ["独立照合票", candidate?.independentVerification?.id ?? req.verification?.id],
      ["差分", review ? `追加 ${review.additions} · 変更 ${review.modifications} · 削除 ${review.removals}` : "未照合"],
      ["既存の登録", prior ? "同一証拠あり" : "該当行なし"],
      ["更新可否", req.state === "complete" ? "隔離台帳に確定済み" : (req.verdict === "HOLD" || req.verdict === "UNKNOWN" ? req.verdict : "確定審査待ち")],
      ["停止理由", req.reason]
    ];
    box.append(element("h3", "候補と登録前後の比較"), fieldList(info));
    if (candidate) {
      const compare = element("details");
      const before = element("pre", prior ? JSON.stringify(prior, null, 2) : "追加前に該当する登録行はありません。");
      const after = element("pre", JSON.stringify(candidate, null, 2));
      compare.append(element("summary", "候補の内容と登録前の内容"), element("h3", "登録前"), before, element("h3", "登録候補"), after);
      box.append(compare);
    }
    container.append(box);
  }

  function render() {
    const requests = Object.values(workspace.requests);
    const selected = workspace.requests[selectedId];
    renderDashboard(requests);
    renderQueue(requests);
    renderWork(selected);
    renderReceipts(selected);
    renderLedger(selected);
  }

  const caseRecords = typeof EAM25_CASES === "undefined" ? [] : (EAM25_CASES.cases ?? EAM25_CASES);

  function renderCasebook() {
    const container = byId("casebook-list");
    for (const record of caseRecords) {
      const item = element("article", null, {"class":"case"});
      const title = element("h3", `${record.project} · ${record.id}`, {"class":"case-title"});
      const status = record.expectedStop ? "隔離対照 HOLD" : `CI ${record.ciVerdict ?? "記録"}`;
      const result = badge(status.replace("CI ", ""));
      if (record.expectedStop) result.dataset.result = "HOLD";
      item.append(title, result, fieldList([
        ["Run / attempt", `${record.runId} / ${record.attempt}`],
        ["証拠種別", record.kind], ["先行保全", record.historicalVerdict],
        ["原ZIP", bytes(record.bytes)],
        ["保存・再取得", "先行記録を使用"]
      ]));
      if (record.expectedStop) {
        item.append(element("p", "現用台帳の最新性、更新権限、重複確認は未確定です。", {"class":"muted"}));
      } else if (record.ciVerdict === "FAIL") {
        item.append(element("p", "失敗時の固定版と後続修正を対応づける原証拠です。", {"class":"muted"}));
      }
      const load = button("この事例を隔離依頼に入力", {"data-testid":"case-load", "data-case-id":record.id});
      load.addEventListener("click", () => {
        editingId = "";
        renderEntry(EAM25.caseFields(`CASE-${record.id}`, record));
        byId("request-mode").textContent = "実案件由来の先行記録 · 隔離試験";
        byId("requests").scrollIntoView({block:"start"});
        byId("request-submit").focus({preventScroll:true});
      });
      item.append(load);
      container.append(item);
    }
    const additional = element("details");
    additional.append(element("summary", "先行研究と照合先"));
    const list = element("ul", null, {"class":"history"});
    const references = [
      ["期限失効後の復元 · Calculator Memo", "https://github.com/tetsujisugimori-coder/calculator-memo/issues/157"],
      ["掲載漏れ復旧 · Loading Museum", "https://github.com/tetsujisugimori-coder/Loading-museum/issues/107"],
      ["世代競合・確定票 · Storage Reliability Lab", "https://github.com/tetsujisugimori-coder/storage-reliability-lab/issues/29"],
      ["原証拠取得障害 · git-preservation-gate", "https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/72"]
    ];
    for (const [label, href] of references) {
      const item = element("li");
      item.append(element("a", label, {href, target:"_blank", rel:"noreferrer"}));
      list.append(item);
    }
    additional.append(list);
    container.append(additional);
  }

  const fault = byId("lab-fault");
  for (const [key, label] of Object.entries(EAM25.scenarios)) fault.add(new Option(label, key));
  byId("lab-form").addEventListener("submit", event => {
    event.preventDefault();
    const result = EAM25.demoScenario(fault.value);
    const body = byId("lab-result");
    const status = element("p", `${result.observed} · ${result.code}`, {
      "data-testid":"lab-observed", "data-code":result.code, "data-result":result.observed
    });
    const steps = element("ol", null, {"class":"history"});
    for (const step of result.steps) {
      steps.append(element("li", `${step.verdict} · ${step.message}`));
    }
    const count = element("p", `隔離台帳の登録 ${result.ledgerRows} 件`, {
      "data-testid":"lab-ledger-count", "data-count":String(result.ledgerRows)
    });
    body.hidden = false;
    body.replaceChildren(element("h3", result.label), status, count,
      element("p", `期待 ${result.expected} · ${result.expectedCode ?? "—"}`), steps);
  });

  byId("request-form").addEventListener("submit", async event => {
    event.preventDefault();
    const fields = fieldsFrom(event.currentTarget);
    const payload = editingBase ? Object.fromEntries(Object.entries(fields).filter(([key, value]) =>
      key !== "id" && value !== editingBase[key])) : fields;
    const result = await dispatch(newCommand(editingId ? "edit" : "submit", fields.id, payload, fields.requester || "隔離受付担当"));
    if (result && Object.hasOwn(result.state.requests, fields.id) && result.code !== "ID_EXISTS") {
      editingId = "";
      renderEntry();
      if (result.ok) {
        byId("work-detail").scrollIntoView({block:"nearest"});
        byId("work-heading")?.focus({preventScroll:true});
      }
    }
  });
  byId("request-reset").addEventListener("click", () => {
    editingId = "";
    renderEntry();
    byId("request-form").elements.namedItem("id").focus();
  });
  byId("demo-fill").addEventListener("click", () => {
    let sample;
    do {
      sample = EAM25.demoFields(localDemoSequence ? `DEMO-${1001 + localDemoSequence}` : "DEMO-1001");
      localDemoSequence += 1;
    } while (Object.hasOwn(workspace.requests, sample.id));
    const signature = sample.id.split("-").at(-1);
    sample.runId = signature;
    if (signature !== "1001") sample.source = sample.source.replace(/1001$/, signature);
    renderEntry(sample);
    byId("request-mode").textContent = "合成例";
  });

  const updateQueue = () => renderQueue(Object.values(workspace.requests));
  byId("queue-search").addEventListener("input", updateQueue);
  for (const id of ["queue-project","queue-assignee","queue-priority","queue-mode","queue-reason"]) {
    byId(id).addEventListener("change", updateQueue);
  }

  function navigation() {
    const current = location.hash || "#dashboard";
    for (const link of document.querySelectorAll(".rail nav a")) {
      if (link.getAttribute("href") === current) link.setAttribute("aria-current", "location");
      else link.removeAttribute("aria-current");
    }
  }

  renderEntry();
  renderCasebook();
  render();
  navigation();
  window.addEventListener("hashchange", navigation);
  window.addEventListener("focus", refresh);
  workspaceStore.ready(refresh).then(persistent => {
    byId("storage-status").textContent = persistent
      ? "このブラウザーに隔離データを保持" : "一時モード · 画面を閉じると入力内容は失われます";
    return refresh();
  });
})();
