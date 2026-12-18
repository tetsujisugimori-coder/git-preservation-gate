"use strict";

const EAM25 = (() => {
  const states = Object.freeze({
    review: "依頼内容確認待ち", acquisition: "原証拠取得待ち", classification: "証拠分類待ち",
    destination: "保存先適格性確認待ち", capacity: "容量確認待ち", save: "保存待ち",
    independent: "独立再取得待ち", bytes: "全バイト照合待ち", ledger: "台帳登録審査待ち",
    conflict: "世代競合解消待ち", approval: "所有者承認待ち", complete: "完了",
  });
  const commands = Object.freeze({
    review: "confirm", acquisition: "acquire", classification: "classify", destination: "qualify",
    capacity: "capacity", save: "save", independent: "readback", bytes: "verify",
    ledger: "compare", conflict: "reconcile", approval: "approve", complete: null,
  });
  const fields = ["id", "project", "repository", "reference", "runId", "attempt", "head", "tree", "kind",
    "artifactId", "classification", "source", "expiresAt", "retainUntil", "plannedBytes", "priority", "requester",
    "assignee", "standard"];
  const evidenceFields = ["repository", "runId", "attempt", "kind", "artifactId", "head", "tree", "source"];
  const reviewFields = ["project", "reference", "expiresAt", "classification", "retainUntil", "plannedBytes", "standard"];
  const hex40 = /^[0-9a-f]{40}$/i;
  const hex64 = /^[0-9a-f]{64}$/i;
  const identifier = /^[A-Za-z0-9._-]{1,96}$/;
  const atFixed = "2026-12-14T09:30:00.000Z";
  const copy = value => JSON.parse(JSON.stringify(value));
  const has = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
  const date = value => typeof value === "string" && value.length > 9 && Number.isFinite(Date.parse(value));
  const integer = value => Number.isSafeInteger(value) && value > 0;
  const nonempty = value => typeof value === "string" && value.trim().length > 0;
  const textValue = value => typeof value === "string" ? value.trim() : value;
  const actorKey = actor => String(actor).normalize("NFKC").trim().toLowerCase();
  const positiveId = /^[1-9]\d*$/;
  const evidenceKey = fields => JSON.stringify([
    String(fields.repository).toLowerCase(), String(fields.runId), Number(fields.attempt), String(fields.kind).toLowerCase(),
    fields.kind === "artifact-zip" ? String(fields.artifactId) : "",
  ]);
  const snapshot = value => JSON.stringify(value);
  const intersects = (keys, list) => keys.some(key => list.includes(key));
  const proofFields = ["evidence", "classified", "storeId", "capacity", "receipt", "readback", "verification", "candidate", "review", "approval"];

  function createWorkspace() {
    return {
      format: 1, revision: 0, requests: {},
      ledger: {generation: 7, floor: 7, freshness: "PASS", canWrite: true, rows: []},
      destinations: {
        "DEMO-A": {id: "DEMO-A", recognized: true, classes: ["general-ci"], kinds: ["run-log-zip", "artifact-zip"], retainUntil: "2027-12-31T14:59:59.000Z", account: "DEMO-QUOTA"},
        "DEMO-B": {id: "DEMO-B", recognized: true, classes: ["general-artifact"], kinds: ["artifact-zip"], retainUntil: "2028-12-31T14:59:59.000Z", account: "DEMO-QUOTA"},
        "DEMO-UNRECOGNIZED": {id: "DEMO-UNRECOGNIZED", recognized: false, classes: ["general-ci"], kinds: ["run-log-zip"], retainUntil: "2027-12-31T14:59:59.000Z", account: "DEMO-QUOTA"},
      },
      capacity: {account: "DEMO-QUOTA", observedAt: "2026-12-14T00:00:00.000Z", validUntil: "2027-01-14T00:00:00.000Z", source: "隔離用共用容量票", scope: "DEMO-A / DEMO-B", total: 10000000, used: 7500000, reserved: 0},
    };
  }

  function result(state, verdict, code, message) {
    return {ok: verdict === "PASS", state, code, message, verdict};
  }

  function revise(state, request, command, verdict, code, message, previous) {
    state.revision += 1;
    request.verdict = verdict;
    request.reason = verdict === "PASS" ? "" : message;
    request.history.push({at: command.at, actor: command.actor, action: command.type,
      from: previous, to: request.state, verdict, code, message, changes: command.changes ?? []});
    return result(state, verdict, code, message);
  }

  function dataIssues(item, workspace) {
    const blank = fields.filter(name => !["expiresAt", "artifactId"].includes(name) && !nonempty(String(item[name] ?? "")));
    if (blank.length) return ["HOLD", "INPUT_MISSING", "未入力: " + blank.join(", ")];
    let source;
    try { source = new URL(item.source); } catch { source = null; }
    if (!/^[\w.-]+\/[\w.-]+$/.test(item.repository) || !positiveId.test(String(item.runId)) ||
        !integer(Number(item.attempt)) || !hex40.test(item.head) || !hex40.test(item.tree) ||
        !["run-log-zip", "artifact-zip"].includes(item.kind) ||
        (item.kind === "artifact-zip" && !positiveId.test(String(item.artifactId))) ||
        source?.protocol !== "https:" || !source.hostname || source.username || source.password) {
      return ["UNKNOWN", "PROVENANCE_UNKNOWN", "リポジトリ、Run、attempt、固定HEAD/tree、取得元を確認してください。"];
    }
    if (!date(item.expiresAt)) return ["UNKNOWN", "EXPIRY_UNKNOWN", "取得期限を確認してください。"];
    if (!date(item.retainUntil) || !integer(Number(item.plannedBytes)) ||
        !["high", "normal", "low"].includes(item.priority)) {
      return ["HOLD", "INPUT_INVALID", "保持期限、予定バイト数、優先度を確認してください。"];
    }
    if (Object.values(workspace.requests).some(other => other.fields.id !== item.id && !other.duplicate &&
        evidenceKey(other.fields) === evidenceKey(item))) {
      return ["HOLD", "DUPLICATE_REQUEST", "同じリポジトリ・Run・attempt・証拠種別の依頼があります。"];
    }
    return null;
  }

  function proofMatches(record, evidence, verifyHash = true) {
    return record.evidenceId === evidence.evidenceId && record.bytes === evidence.bytes &&
      (!verifyHash || record.sha256 === evidence.sha256) && record.zipValid === true &&
      record.crcPassed === evidence.crcPassed && record.crcTotal === evidence.crcTotal;
  }

  function eligibility(store, request) {
    if (store?.recognized !== true) return ["HOLD", "STORE_UNRECOGNIZED", "保存先の認定を確認してください。"];
    if (!store.classes.includes(request.classified) || !store.kinds.includes(request.fields.kind)) {
      return ["HOLD", "STORE_SCOPE", "証拠分類または種別が認定範囲外です。"];
    }
    if (!date(store.retainUntil) || Date.parse(store.retainUntil) < Date.parse(request.fields.retainUntil)) {
      return ["FAIL", "RETENTION_MISMATCH", "必要な保持期限を満たしません。"];
    }
    return null;
  }

  function inspectCapacity(workspace, request, actorAt, individualConfirmed) {
    const quota = workspace.capacity;
    const store = workspace.destinations[request.storeId];
    if (!quota || !store || quota.account !== store.account || !nonempty(quota.source) || !nonempty(quota.scope) ||
        !quota.scope.split("/").map(scope => scope.trim()).includes(store.id) ||
        !date(quota.observedAt) || !date(quota.validUntil) ||
        Date.parse(actorAt) < Date.parse(quota.observedAt) || Date.parse(actorAt) >= Date.parse(quota.validUntil)) {
      return {issue: ["UNKNOWN", "CAPACITY_STALE", "対象アカウントの有効な容量票が必要です。"]};
    }
    if (!integer(quota.total) || !Number.isSafeInteger(quota.used) || !Number.isSafeInteger(quota.reserved) ||
        quota.used < 0 || quota.reserved < 0) {
      return {issue: ["UNKNOWN", "CAPACITY_INVALID", "容量票の総量・使用量・予約量が不明です。"]};
    }
    const bytes = Math.max(request.evidence.bytes, Number(request.fields.plannedBytes));
    const projected = quota.used + quota.reserved + bytes;
    if (!Number.isSafeInteger(projected) || projected > quota.total) {
      return {issue: ["FAIL", "CAPACITY_INSUFFICIENT", "保存予定量が利用可能容量を超えます。"]};
    }
    if (projected / quota.total >= 0.9 && individualConfirmed !== true) {
      return {issue: ["HOLD", "CAPACITY_INDIVIDUAL", "使用見込み90%以上のため保存前の個別確認が必要です。"]};
    }
    return {record: {...copy(quota), projected, bytes, individualConfirmed: individualConfirmed === true,
      warning: projected / quota.total >= 0.8}};
  }

  function verifiedLedger(ledger, request) {
    if (ledger.freshness !== "PASS" || !integer(ledger.floor) || !integer(ledger.generation)) {
      return ["UNKNOWN", "FRESHNESS_UNKNOWN", "権限の異なる独立世代下限で最新性を確認できません。"];
    }
    if (ledger.generation < ledger.floor) return ["HOLD", "BELOW_FLOOR", "台帳世代が独立下限を下回っています。"];
    if (ledger.canWrite !== true) return ["HOLD", "PERMISSION", "隔離台帳の更新権限がありません。"];
    if (ledger.rows.some(row => row.key === evidenceKey(request.fields))) {
      return ["HOLD", "DUPLICATE_LEDGER", "隔離台帳に同じ証拠が登録済みです。"];
    }
    return null;
  }

  function candidate(request) {
    return {key: evidenceKey(request.fields), requestId: request.fields.id, fields: copy(request.fields),
      evidence: copy(request.evidence), preservationReceipt: copy(request.receipt), independentVerification: copy(request.verification)};
  }

  const handlers = {
    confirm(workspace, request, _data, command) {
      const issue = dataIssues(request.fields, workspace);
      if (issue) return issue;
      request.duplicate = false;
      const mode = request.evidence && request.verification ? "ledger" : "acquisition";
      if (mode === "acquisition" && Date.parse(request.fields.expiresAt) <= Date.parse(command.at)) {
        return ["HOLD", "SOURCE_DEADLINE", "取得期限を過ぎています。取得済み原物や根拠を確認してください。"];
      }
      request.state = mode;
      return ["PASS", "CONFIRMED", "依頼内容を確認しました。"];
    },
    acquire(workspace, request, data, command) {
      if (!nonempty(data.evidenceId)) return ["NOT_TESTED", "SOURCE_MISSING", "原証拠取得の記録がありません。"];
      if (Date.parse(request.fields.expiresAt) <= Date.parse(command.at)) {
        return ["HOLD", "SOURCE_DEADLINE", "記録した取得期限を過ぎています。取得時点の根拠を確認してください。"];
      }
      if (Object.values(workspace.requests).some(item => item.fields.id !== request.fields.id && item.evidence?.evidenceId === data.evidenceId)) {
        return ["HOLD", "EVIDENCE_REUSE", "別の依頼に結び付く原証拠IDです。"];
      }
      if (data.checkout !== request.fields.head || data.tree !== request.fields.tree || data.source !== request.fields.source) {
        return ["HOLD", "CHECKOUT_MISMATCH", "取得元または実checkout HEAD/treeが依頼と一致しません。"];
      }
      if (!integer(data.bytes) || !hex64.test(data.sha256)) return ["HOLD", "ORIGINAL_METADATA", "原証拠のバイト数とSHA-256を確認してください。"];
      if (data.zipValid !== true || !integer(data.crcTotal) || data.crcTotal !== data.crcPassed) {
        return ["FAIL", "ORIGINAL_ZIP", "原ZIPの構造または全メンバーCRCを確認できません。"];
      }
      request.evidence = copy(data);
      request.state = "classification";
      return ["PASS", "ACQUIRED", "取得結果を登録しました。"];
    },
    classify(_workspace, request, data) {
      if (!nonempty(data.classification) || data.classification !== request.fields.classification) {
        return ["HOLD", "CLASSIFICATION_MISMATCH", "依頼上の証拠分類と照合してください。"];
      }
      request.classified = data.classification;
      request.state = "destination";
      return ["PASS", "CLASSIFIED", "証拠分類を確認しました。"];
    },
    qualify(workspace, request, data) {
      const store = has(workspace.destinations, data.storeId) ? workspace.destinations[data.storeId] : null;
      const issue = eligibility(store, request);
      if (issue) return issue;
      request.storeId = store.id;
      request.state = "capacity";
      return ["PASS", "QUALIFIED", "保存先認定範囲と保持条件を確認しました。"];
    },
    capacity(workspace, request, data, command) {
      const {issue, record} = inspectCapacity(workspace, request, command.at, data.individualConfirmed);
      if (issue) return issue;
      request.capacity = record;
      request.state = "save";
      return ["PASS", "CAPACITY", record.warning ? "使用見込み80%以上です。容量確認を記録しました。" : "共用容量票を確認しました。"];
    },
    save(workspace, request, data, command) {
      const store = workspace.destinations[request.storeId];
      const issue = eligibility(store, request);
      if (issue) return issue;
      const changed = ["account", "observedAt", "validUntil", "source", "scope", "total", "used", "reserved"]
        .some(key => workspace.capacity?.[key] !== request.capacity[key]);
      const {issue: quotaIssue} = inspectCapacity(workspace, request, command.at, !changed && request.capacity.individualConfirmed);
      if (changed || quotaIssue) {
        request.state = "capacity";
        return quotaIssue ?? ["HOLD", "CAPACITY_CHANGED", "容量票が変化しました。保存前に再確認してください。"];
      }
      if (!identifier.test(data.id ?? "") || !nonempty(data.restoreRef) || !date(data.retentionUntil)) {
        return ["HOLD", "RECEIPT_MISSING", "保存受領票ID、復元参照、保持期限を確認してください。"];
      }
      if (!proofMatches(data, request.evidence) || data.storeId !== request.storeId ||
          Date.parse(data.retentionUntil) < Date.parse(request.fields.retainUntil) ||
          Date.parse(data.retentionUntil) > Date.parse(store.retainUntil)) {
        return ["FAIL", "RECEIPT_MISMATCH", "保存受領票の対象証拠・照合値・保存先・保持期限を確認してください。"];
      }
      if (Object.values(workspace.requests).some(item => item.fields.id !== request.fields.id && item.receipt?.id === data.id)) {
        return ["HOLD", "RECEIPT_REUSE", "別の証拠で使われている保存受領票です。"];
      }
      request.receipt = {...copy(data), source: request.fields.source, keeper: command.actor,
        savedAt: command.at, recognitionId: store.id, standard: request.fields.standard};
      request.state = "independent";
      return ["PASS", "SAVED", "保存受領票を登録しました。独立直接再取得の記録を待ちます。"];
    },
    readback(workspace, request, data, command) {
      if (data.direct !== true) return ["NOT_TESTED", "READBACK_MISSING", "保存先から直接再取得した記録が必要です。"];
      if (actorKey(command.actor) === actorKey(request.receipt.keeper)) {
        return ["HOLD", "NOT_INDEPENDENT", "保存担当と異なる照合担当を指定してください。"];
      }
      if (!identifier.test(data.id ?? "") || data.receiptId !== request.receipt.id ||
          data.evidenceId !== request.receipt.evidenceId || data.fromStoreId !== request.receipt.storeId) {
        return ["HOLD", "READBACK_LINK", "独立再取得先と対象受領票を確認してください。"];
      }
      if (Object.values(workspace.requests).some(item => item.fields.id !== request.fields.id && item.readback?.id === data.id)) {
        return ["HOLD", "VERIFICATION_REUSE", "別の証拠に結び付く照合票IDです。"];
      }
      request.readback = {...copy(data), verifier: command.actor, retrievedAt: command.at};
      request.state = "bytes";
      return ["PASS", "READBACK", "直接再取得を記録しました。全バイト照合は照合票で判定します。"];
    },
    verify(_workspace, request, _data, command) {
      const ticket = request.readback;
      if (actorKey(command.actor) !== actorKey(ticket.verifier)) {
        return ["HOLD", "VERIFIER_CHANGED", "直接再取得を担当した別担当の照合記録が必要です。"];
      }
      const sizeMatch = ticket.bytes === request.receipt.bytes;
      const sha256Match = ticket.sha256 === request.receipt.sha256;
      const zipMatch = ticket.zipValid === true && ticket.crcPassed === request.receipt.crcPassed &&
        ticket.crcTotal === request.receipt.crcTotal;
      const checks = {size: sizeMatch, sha256: sha256Match, zip: zipMatch, bytes: ticket.fullBytesMatch === true,
        provenance: ticket.provenanceMatch === true, evidence: ticket.evidenceId === request.evidence.evidenceId};
      const mismatches = Object.keys(checks).filter(key => !checks[key]);
      request.verification = {...copy(ticket), checkedAt: command.at, result: mismatches.length ? "FAIL" : "PASS",
        sizeMatch, sha256Match, zipMatch, mismatches};
      if (mismatches.length) {
        request.state = "independent";
        if (!zipMatch) return ["FAIL", "ZIP_MISMATCH", "再取得ZIPの構造またはCRCが一致しません。"];
        if (!sha256Match) return ["FAIL", "SHA_MISMATCH", "再取得物のSHA-256が一致しません。"];
        return ["FAIL", "VERIFICATION_MISMATCH", "サイズ・全バイト・来歴・全CRCを確認してください。"];
      }
      request.state = "ledger";
      return ["PASS", "VERIFIED", "独立照合票を登録しました。台帳審査を待ちます。"];
    },
    compare(workspace, request) {
      if (request.caseContext === "LISTING_FRESHNESS_UNKNOWN") {
        return ["UNKNOWN", "FRESHNESS_UNKNOWN", "掲載漏れの対照です。現用正本の最新性と独立世代下限を確認できません。"];
      }
      const issue = verifiedLedger(workspace.ledger, request);
      if (issue) return issue;
      if (!request.evidence || !request.receipt || request.verification?.result !== "PASS" ||
          request.verification.receiptId !== request.receipt.id || !proofMatches(request.receipt, request.evidence)) {
        return ["HOLD", "UNVERIFIED", "同じ原証拠の保存受領票と独立照合票を確認してください。"];
      }
      request.candidate = candidate(request);
      request.review = {generation: workspace.ledger.generation, floor: workspace.ledger.floor,
        rows: snapshot(workspace.ledger.rows), reviewed: snapshot(request.candidate), additions: 1, modifications: 0, removals: 0};
      request.approval = null;
      request.state = "approval";
      return ["PASS", "COMPARED", "隔離台帳に対する登録差分を照合しました。"];
    },
    reconcile(workspace, request) {
      const issue = verifiedLedger(workspace.ledger, request);
      if (issue) return issue;
      request.candidate = null;
      request.review = null;
      request.approval = null;
      request.state = "ledger";
      return ["PASS", "RECONCILED", "現世代を確認しました。既存照合票を使い登録差分を再照合できます。"];
    },
    approve(workspace, request, _data, command) {
      const issue = confirmCandidate(workspace, request);
      if (issue) return issue;
      const actors = [request.receipt.keeper, request.verification.verifier].map(actorKey);
      if (actors.includes(actorKey(command.actor))) {
        return ["HOLD", "APPROVER_ROLE", "隔離審査は保存・照合のいずれとも異なる担当で記録します。"];
      }
      request.approval = {actor: command.actor, at: command.at, reviewed: request.review.reviewed};
      return ["PASS", "APPROVED", "隔離台帳の登録候補を承認しました。"];
    },
    commit(workspace, request) {
      const issue = confirmCandidate(workspace, request);
      if (issue) return issue;
      if (!request.approval || request.approval.reviewed !== request.review.reviewed) {
        return ["HOLD", "APPROVAL_NEEDED", "登録候補に結び付く隔離審査の承認が必要です。"];
      }
      workspace.ledger.rows.push(copy(request.candidate));
      workspace.ledger.generation += 1;
      request.state = "complete";
      return ["PASS", "ISOLATED_COMPLETE", "隔離台帳に登録しました。"];
    },
  };

  function confirmCandidate(workspace, request) {
    const {ledger} = workspace;
    if (!request.review || ledger.generation !== request.review.generation ||
        ledger.floor !== request.review.floor || snapshot(ledger.rows) !== request.review.rows) {
      request.state = "conflict";
      return ["HOLD", "GENERATION_CONFLICT", "照合時の台帳世代・独立下限・内容が変化しました。"];
    }
    const issue = verifiedLedger(ledger, request);
    if (issue) return issue;
    if (snapshot(request.candidate) !== request.review.reviewed ||
        snapshot(candidate(request)) !== request.review.reviewed) {
      request.state = "conflict";
      return ["HOLD", "CANDIDATE_CHANGED", "照合時の候補と確定対象が異なります。"];
    }
    return null;
  }

  function apply(workspace, command) {
    const {type, id, data = {}, actor, at} = command;
    if (!identifier.test(id ?? "") || !nonempty(actor) || !date(at) || !data || typeof data !== "object") {
      return result(workspace, "HOLD", "COMMAND_INVALID", "依頼ID・担当者・操作時刻を確認してください。");
    }
    const state = copy(workspace);
    const existing = has(state.requests, id) ? state.requests[id] : null;
    if (type === "submit") {
      if (existing) return result(workspace, "HOLD", "ID_EXISTS", "依頼IDが登録済みです。");
      const item = Object.fromEntries(fields.map(key => [key, textValue(data[key]) ?? ""]));
      item.id = id;
      const request = {fields: item, state: "review", verdict: "PENDING", reason: "", history: []};
      if (command.caseContext === "LISTING_FRESHNESS_UNKNOWN") request.caseContext = command.caseContext;
      state.requests = {...state.requests, [id]: request};
      const issue = dataIssues(item, state);
      request.duplicate = issue?.[1] === "DUPLICATE_REQUEST" || Object.values(state.requests)
        .some(other => other.fields.id !== id && !other.duplicate && evidenceKey(other.fields) === evidenceKey(item));
      return revise(state, request, command, ...(issue ?? ["PASS", "ACCEPTED", "保全依頼を受け付けました。"]), null);
    }
    if (!existing) return result(workspace, "HOLD", "REQUEST_MISSING", "保全依頼が見つかりません。");
    if (command.caseContext === "LISTING_FRESHNESS_UNKNOWN") existing.caseContext = command.caseContext;
    const previous = existing.state;
    if (previous === "complete") {
      return type === "commit" ? result(workspace, "PASS", "ALREADY_COMPLETE", "隔離台帳への登録は完了済みです。") :
        result(workspace, "HOLD", "REQUEST_FINAL", "完了した依頼の照合対象は固定されています。");
    }
    if (type === "edit" || type === "assign") {
      const changes = (type === "assign" ? ["assignee"] : fields.filter(key => key !== "id"))
        .filter(key => has(data, key) && textValue(data[key]) !== existing.fields[key])
        .map(key => ({field: key, before: existing.fields[key], after: textValue(data[key]) ?? ""}));
      if (!changes.length) return result(workspace, "PASS", "NO_CHANGE", "変更はありません。");
      for (const change of changes) existing.fields[change.field] = change.after;
      const keys = changes.map(change => change.field);
      if (intersects(keys, evidenceFields.concat(reviewFields))) {
        const keep = intersects(keys, evidenceFields) ? 0 : 1;
        for (const key of proofFields.slice(keep)) delete existing[key];
        existing.state = "review";
      } else if (existing.state === "approval") {
        for (const key of proofFields.slice(7)) delete existing[key];
        existing.state = "ledger";
      }
      const issue = dataIssues(existing.fields, state);
      existing.duplicate = issue?.[1] === "DUPLICATE_REQUEST" || Object.values(state.requests)
        .some(other => other.fields.id !== id && !other.duplicate && evidenceKey(other.fields) === evidenceKey(existing.fields));
      return revise(state, existing, {...command, changes}, ...(issue ?? ["PASS", "CHANGED", "依頼変更と差分を記録しました。"]), previous);
    }
    const allowed = commands[previous] === type || (previous === "approval" && type === "commit");
    if (!allowed) return revise(state, existing, command, "HOLD", "TRANSITION", "必要な前工程が完了していません。", previous);
    const issue = type === "confirm" ? null : dataIssues(existing.fields, state);
    if (issue) return revise(state, existing, command, ...issue, previous);
    return revise(state, existing, command, ...handlers[type](state, existing, data, command), previous);
  }

  const scenarios = Object.freeze({
    normal: "正常対照", missing: "保全依頼の入力不足", duplicate: "重複依頼", noSource: "原証拠未取得",
    expiry: "取得期限不明", unrecognized: "保存先未認定", scope: "保存先認定範囲外", capacity: "容量不足",
    retention: "保持条件不一致", sha: "SHA-256不一致", zip: "ZIP構造異常", noReceipt: "保存受領票の欠損",
    noReadback: "独立再取得未実施", readbackMismatch: "独立照合票の不一致", reuse: "別証拠への受領票流用",
    transition: "作業状態の不正遷移", generation: "台帳世代競合", swap: "照合後の候補差し替え",
    lateConflict: "確定直前の競合", freshness: "最新性UNKNOWN", permission: "更新権限不足",
    allRollback: "全基準同時巻き戻り",
  });

  function demoFields(id = "DEMO-1001") {
    return {id, project: "隔離デモ", repository: "example/workflow", reference: "PR 1",
      runId: "1001", attempt: 1, head: "a".repeat(40), tree: "b".repeat(40), kind: "run-log-zip",
      classification: "general-ci", source: "https://github.com/example/workflow/actions/runs/1001",
      expiresAt: "2026-12-31T14:59:59.000Z", retainUntil: "2027-12-31T14:59:59.000Z",
      plannedBytes: 500000, priority: "normal", requester: "隔離依頼担当", assignee: "隔離作業担当",
      standard: "GPG-CI-LOG-ACQUISITION v1.0.0（制定候補）"};
  }

  function caseFields(id, fixture) {
    const fields = demoFields(id);
    return {...fields, project: fixture.project ?? (fixture.repository?.endsWith("git-preservation-gate") ? "git-preservation-gate" : "Loading Museum"),
      repository: fixture.repository, reference: fixture.pr ? "PR " + fixture.pr : "Issue 107",
      runId: String(fixture.runId), attempt: Number(fixture.attempt), head: fixture.head ?? "", tree: fixture.tree ?? "",
      kind: fixture.kind?.toLowerCase().replaceAll("_", "-") ?? "run-log-zip",
      artifactId: fixture.artifactId ?? "",
      source: fixture.sourceUrl, retainUntil: fixture.retentionUntil ?? fields.retainUntil,
      plannedBytes: fixture.bytes,
      expiresAt: fixture.acquisitionDeadline ?? (fixture.kind === "historical-formal-preservation" ||
        fixture.cohort === "phase23" || String(fixture.id).startsWith("GPG") ? fields.expiresAt : "")};
  }

  function demoCommand(workspace, id = "DEMO-1001", fixture, when = atFixed) {
    const request = has(workspace.requests, id) ? workspace.requests[id] : null;
    const fields = request?.fields ?? (fixture ? caseFields(id, fixture) : demoFields(id));
    const evidence = {evidenceId: fixture?.id ?? (id + "-evidence"), bytes: fixture?.bytes ?? 4096,
      sha256: fixture?.sha256 ?? "d".repeat(64), zipValid: true, crcPassed: fixture?.crcPassed ?? 3,
      crcTotal: fixture?.crcTotal ?? 3, checkout: fields.head, tree: fields.tree, source: fields.source};
    const check = {...evidence, id: id + "-verify", receiptId: id + "-save", direct: true, fromStoreId: "DEMO-A",
      fullBytesMatch: true, provenanceMatch: true};
    const actor = "隔離作業担当";
    const plan = {
      new: ["submit", fields, "隔離依頼担当"], review: ["confirm", {}, actor],
      acquisition: ["acquire", evidence, "隔離取得担当"], classification: ["classify", {classification: fields.classification}, actor],
      destination: ["qualify", {storeId: "DEMO-A"}, actor], capacity: ["capacity", {}, actor],
      save: ["save", {...evidence, id: id + "-save", restoreRef: "隔離受領票 " + id, storeId: "DEMO-A",
        retentionUntil: fields.retainUntil}, "隔離保存担当"],
      independent: ["readback", check, "隔離独立照合担当"], bytes: ["verify", {}, "隔離独立照合担当"],
      ledger: ["compare", {}, "隔離台帳審査担当"], conflict: ["reconcile", {}, "隔離台帳審査担当"],
      approval: request?.approval ? ["commit", {}, "隔離確定担当"] : ["approve", {}, "隔離所有者役"],
    };
    const entry = plan[request?.state ?? "new"];
    return entry ? {type: entry[0], id, data: entry[1], actor: entry[2], at: when} : null;
  }

  function casePlan(workspace, id, fixture) {
    const command = demoCommand(workspace, id, fixture);
    if (command?.type === "submit" && fixture.expectedOutcome === "ISOLATED_LISTING_HOLD") {
      command.caseContext = "LISTING_FRESHNESS_UNKNOWN";
    }
    return command;
  }

  const expectedFaults = {
    missing: ["submit", "HOLD", "INPUT_MISSING"], duplicate: ["submit", "HOLD", "DUPLICATE_REQUEST"],
    noSource: ["acquire", "NOT_TESTED", "SOURCE_MISSING"], expiry: ["submit", "UNKNOWN", "EXPIRY_UNKNOWN"],
    unrecognized: ["qualify", "HOLD", "STORE_UNRECOGNIZED"], scope: ["qualify", "HOLD", "STORE_SCOPE"],
    capacity: ["capacity", "FAIL", "CAPACITY_INSUFFICIENT"], retention: ["qualify", "FAIL", "RETENTION_MISMATCH"],
    sha: ["verify", "FAIL", "SHA_MISMATCH"], zip: ["verify", "FAIL", "ZIP_MISMATCH"],
    noReceipt: ["save", "HOLD", "RECEIPT_MISSING"], noReadback: ["readback", "NOT_TESTED", "READBACK_MISSING"],
    readbackMismatch: ["verify", "FAIL", "VERIFICATION_MISMATCH"], reuse: ["save", "FAIL", "RECEIPT_MISMATCH"],
    transition: ["confirm", "HOLD", "TRANSITION"], generation: ["approve", "HOLD", "GENERATION_CONFLICT"],
    swap: ["commit", "HOLD", "CANDIDATE_CHANGED"], lateConflict: ["commit", "HOLD", "GENERATION_CONFLICT"],
    freshness: ["compare", "UNKNOWN", "FRESHNESS_UNKNOWN"], permission: ["commit", "HOLD", "PERMISSION"],
    allRollback: ["compare", "UNKNOWN", "FRESHNESS_UNKNOWN"],
  };

  function injectFault(name, step, state, command, id) {
    if (step === "readback") {
      if (name === "sha") command.data.sha256 = "e".repeat(64);
      if (name === "zip") command.data.zipValid = false;
      if (name === "readbackMismatch") command.data.fullBytesMatch = false;
    }
    if (step !== expectedFaults[name]?.[0]) return state;
    if (name === "missing") command.data.project = "";
    if (name === "expiry") command.data.expiresAt = "";
    if (name === "duplicate") {
      const existing = demoCommand(state, "DEMO-ORIGINAL");
      state = apply(state, existing).state;
    }
    if (name === "noSource") command.data.evidenceId = "";
    if (name === "unrecognized") command.data.storeId = "DEMO-UNRECOGNIZED";
    if (name === "scope") command.data.storeId = "DEMO-B";
    if (name === "capacity") state.capacity.used = 9999999;
    if (name === "retention") state.destinations["DEMO-A"].retainUntil = "2027-01-01";
    if (name === "noReceipt") command.data.id = "";
    if (name === "noReadback") command.data.direct = false;
    if (name === "reuse") command.data.evidenceId = "OTHER-EVIDENCE";
    if (name === "transition") command.type = "commit";
    if (name === "generation" || name === "lateConflict") state.ledger.generation += 1;
    if (name === "swap") state.requests[id].candidate.fields.reference = "差し替え";
    if (name === "freshness" || name === "allRollback") state.ledger.freshness = "UNKNOWN";
    if (name === "allRollback") { state.ledger.floor = 6; state.ledger.generation = 6; }
    if (name === "permission") state.ledger.canWrite = false;
    return state;
  }

  function demoScenario(name) {
    if (!has(scenarios, name)) throw new RangeError("Unknown scenario");
    let state = createWorkspace();
    const id = "DEMO-1001";
    const steps = [];
    let last;
    for (let count = 0; count < 14; count += 1) {
      const command = demoCommand(state, id);
      if (!command) break;
      state = injectFault(name, command.type, state, command, id);
      last = apply(state, command);
      steps.push({type: command.type, code: last.code, verdict: last.verdict, message: last.message});
      state = last.state;
      if (!last.ok) break;
    }
    return {label: scenarios[name], expected: expectedFaults[name]?.[1] ?? "PASS",
      expectedCode: expectedFaults[name]?.[2] ?? "ISOLATED_COMPLETE", observed: last.verdict,
      code: last.code, steps, ledgerRows: state.ledger.rows.length};
  }

  return Object.freeze({states, commands, fields, scenarios, createWorkspace, apply, demoFields, demoCommand,
    demoScenario, casePlan, caseFields, evidenceKey});
})();
if (typeof module !== "undefined") module.exports = EAM25;
