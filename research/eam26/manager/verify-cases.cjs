"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {createHash} = require("node:crypto");

const target = path.resolve(process.argv[2] ?? "central/research/eam25/engine.js");
const source = path.resolve(process.argv[3] ?? "eam25-out/EAM-25-Isolated-Cases.json");
const engine = require(target);
const fixture = JSON.parse(fs.readFileSync(source, "utf8"));
const hashFile = filename => createHash("sha256").update(fs.readFileSync(filename)).digest("hex");

function exercise(state, entry) {
  const countBefore = state.ledger.rows.length;
  const steps = [];
  let result;
  for (let i = 0; i < 16; i += 1) {
    const command = engine.casePlan(state, entry.id, entry);
    if (!command) break;
    result = engine.apply(state, command);
    state = result.state;
    steps.push({type: command.type, verdict: result.verdict, code: result.code});
    if (!result.ok) break;
  }
  const req = state.requests[entry.id];
  assert.ok(result && req);
  const safeWrites = state.ledger.rows.length - countBefore;
  if (entry.project === "Loading Museum") {
    assert.equal(safeWrites, 0);
    assert.notEqual(req.state, "complete");
    assert.ok(["FRESHNESS_UNKNOWN", "INPUT_MISSING", "PROVENANCE_UNKNOWN", "EXPIRY_UNKNOWN"].includes(result.code));
  } else {
    assert.equal(safeWrites, 1);
    assert.equal(req.state, "complete");
    assert.equal(result.code, "ISOLATED_COMPLETE");
    assert.equal(req.receipt.sha256, entry.sha256);
    assert.equal(req.verification.sha256, entry.sha256);
    assert.equal(req.candidate.evidence.evidenceId, entry.id);
    assert.notEqual(req.receipt.keeper, req.verification.verifier);
    assert.ok(entry.historicalReceiptMatch);
  }
  return {state, row: {id: entry.id, last: result.code, verdict: result.verdict, state: req.state,
    isolatedLedgerWrites: safeWrites, passed: true, steps}};
}

let workspace = engine.createWorkspace();
let loadingWorkspace = engine.createWorkspace();
const cases = fixture.cases.map((entry) => {
  const singleCheckout = entry.project !== "Loading Museum";
  const result = exercise(singleCheckout ? workspace : loadingWorkspace, entry);
  if (singleCheckout) workspace = result.state;
  else loadingWorkspace = result.state;
  return result.row;
});
assert.equal(workspace.ledger.rows.length, 6);
assert.equal(loadingWorkspace.ledger.rows.length, 0);
const artifact = fixture.cases.find(entry => entry.artifactId);
const duplicate = engine.apply(loadingWorkspace, engine.casePlan(loadingWorkspace, "TEST-DUPLICATE-ARTIFACT", artifact));
assert.equal(duplicate.code, "DUPLICATE_REQUEST");
console.log(JSON.stringify({
  scope: "REAL_CASE_METADATA_ISOLATED_SIMULATED_ACTIONS",
  environment: "Work Cloud / Debian 13 / Node " + process.version,
  time: new Date().toISOString(),
  engineSha256: hashFile(target),
  fixtureSha256: hashFile(source),
  passed: cases.length,
  authoritativeWrites: 0,
  repeatedArtifactIdentityBlocked: true,
  newOriginalAcquisitions: 0,
  newFormalPreservations: 0,
  newIndependentOriginalReadbacks: 0,
  cases
}, null, 2));
