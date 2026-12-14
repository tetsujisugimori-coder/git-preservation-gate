"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const EAM = require("./engine.js");

for (const name of Object.keys(EAM.scenarios)) {
  test(EAM.scenarios[name], () => {
    const result = EAM.demoScenario(name);
    assert.equal(result.observed, result.expected);
    assert.equal(result.code, result.expectedCode);
    assert.equal(result.ledgerRows, name === "normal" ? 1 : 0);
  });
}

const ids = ["A", "B"];
function run(workspace, id, stopAfter = "approve", change = () => {}) {
  while (true) {
    const command = EAM.demoCommand(workspace, id);
    assert.ok(command, "Workflow ended too soon");
    if (command.type === "submit" && id === "B") {
      command.data.runId = "1002";
      command.data.source += "-2";
    }
    change(command, workspace);
    const outcome = EAM.apply(workspace, command);
    if (!outcome.ok || command.type === stopAfter) return outcome;
    workspace = outcome.state;
  }
}

test("Generation conflict retains saved evidence and can be reconciled against new generation", () => {
  let workspace = EAM.createWorkspace();
  for (const id of ids) workspace = run(workspace, id).state;
  const first = run(workspace, "A", "commit");
  assert.ok(first.ok);
  const second = run(first.state, "B", "commit");
  assert.equal(second.code, "GENERATION_CONFLICT");
  const held = second.state.requests.B;
  assert.equal(held.receipt.id, "B-save");
  assert.equal(held.verification.result, "PASS");
  workspace = run(second.state, "B", "commit").state;
  assert.equal(workspace.ledger.generation, 9);
  assert.equal(workspace.ledger.rows.length, 2);
});

test("The second duplicate does not block the original claimant", () => {
  let workspace = EAM.createWorkspace();
  workspace = EAM.apply(workspace, EAM.demoCommand(workspace, "A")).state;
  const duplicate = EAM.apply(workspace, EAM.demoCommand(workspace, "B"));
  assert.equal(duplicate.code, "DUPLICATE_REQUEST");
  assert.equal(EAM.apply(duplicate.state, EAM.demoCommand(duplicate.state, "A")).code, "CONFIRMED");
});

test("Distinct artifact IDs on the same Run can be requested", () => {
  let workspace = EAM.createWorkspace();
  for (const id of ids) {
    const command = EAM.demoCommand(workspace, id);
    command.data.kind = "artifact-zip";
    command.data.artifactId = id === "A" ? "22" : "23";
    const next = EAM.apply(workspace, command);
    assert.ok(next.ok);
    workspace = next.state;
  }
});

test("80% warns and 90% requires individual confirmation", () => {
  const eighty = run(EAM.createWorkspace(), "A", "capacity");
  assert.ok(eighty.state.requests.A.capacity.warning);
  const ninety = run(EAM.createWorkspace(), "A", "capacity", (command, workspace) => {
    if (command.type === "capacity") workspace.capacity.used = 8500000;
  });
  assert.equal(ninety.code, "CAPACITY_INDIVIDUAL");
  assert.ok(run(ninety.state, "A", "capacity", command => { command.data.individualConfirmed = true; }).ok);
});

test("Same normalized identity cannot verify its own save", () => {
  const denied = run(EAM.createWorkspace(), "A", "readback", command => {
    if (command.type === "save") command.actor = " SAVE ";
    if (command.type === "readback") command.actor = "ＳＡＶＥ";
  });
  assert.equal(denied.code, "NOT_INDEPENDENT");
});

test("Packet with wrong checkout or provenance cannot be acquired", () => {
  const denied = run(EAM.createWorkspace(), "A", "acquire", command => {
    if (command.type === "acquire") command.data.tree = "f".repeat(40);
  });
  assert.equal(denied.code, "CHECKOUT_MISMATCH");
});

test("A failed verification stores the mismatches and blocks registration", () => {
  const failure = run(EAM.createWorkspace(), "A", "verify", command => {
    if (command.type === "readback") command.data.fullBytesMatch = false;
  });
  assert.equal(failure.state.requests.A.verification.result, "FAIL");
  assert.deepEqual(failure.state.requests.A.verification.mismatches, ["bytes"]);
  assert.equal(failure.state.ledger.rows.length, 0);
});
