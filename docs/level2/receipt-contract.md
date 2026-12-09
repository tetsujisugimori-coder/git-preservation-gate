# Level 2 receipt extension: synthetic implementation contract

This is a reusable **synthetic-only** extension of `tools/stage1b2/adapter.py`, not a new policy, authenticated approval service, Library adapter, or production authorization. Existing adapter scope/hash/date/ACL checks, bounded regular-file reads, create-only destination reservation, save readback and retrieval checks are reused unchanged. Central new review uses adopted v0.3.0 interpretation; runtime contracts remain v0.2.0 as prescribed by compatibility.md. No automatic migration of existing cases.

## Interface and trusted boundary

Python API: `tools.level2.receipt.save(request, approval, fresh_journal)` and `verify(request, journal, pinned_save_sha256, fresh_area)`. See executable fixtures in `tests/level2/test_receipt.py`. Request/approval use the existing stage1b2 schema plus `receipt_metadata`: repository, issue_pr, artifact_id, head, tree, environment, policy_version, policy_commit, approval_id, destination_id, acquisition_route, acquired_at. All metadata is bound into the existing approval request digest. One already-generated original ZIP per attempt. Do not rezip historical evidence. Local fixture metadata is caller-provided and does not authenticate GitHub identities or internal HEAD/tree against a repository.

Only explicit Level 2, nonsecret synthetic evidence is supported. Other classifications and real originals stop before storage. Existing classification/contract evaluators remain authoritative; this API does not lower levels. Approval authenticity, ACL actuality, owner-only sharing/deletion rights and retention enforcement must be independently established by a future service adapter. `acl_status=PASS` in tests is a trusted synthetic input, not a measured service ACL. Never pass private approval locators to public CI.

## ZIP protocol

This implementation deliberately supports only a canonical synthetic `manifest.json` with `head`, `tree`, and nonempty `files` list of path/size/sha256. Exact entry set, expanded byte limit, CRC for every entry, case-insensitive duplicate/path checks, symlinks/encryption and HEAD/tree comparison are enforced without extraction. Unsupported historical manifest formats stop; a future format-specific adapter must be reviewed against actual bytes. Lab-specific paths/IDs are absent from the module.

## Receipts and history

Fresh create-only journal reservation precedes processing. Successful save.json is generated only after underlying save and ZIP readback. It includes original filename/size/hash, repository/Issue-PR/artifact and HEAD/tree, actor/environment/UTC, destination identifier, approval/policy version/commit and request/approval digests, retention/access observation, operation result, ZIP inspection, retrieval NOT_TESTED and four independent states. Failure emits kind=save-failure, never a success receipt. If journal itself is unavailable/reserved, the caller must retain the raised exception; no writable audit destination is assumed.

`verify` directly reads the saved destination through the existing adapter, creates a fresh separate work area, copies retrieved bytes and checks original bytes/size/hash/CRC/manifest/HEAD/tree. Its immutable verification.json binds the externally pinned save.json SHA-256. Earlier facts are never rewritten. The receipt and each event require externally retained digest anchors; a local hash chain alone is not tamper-proof storage. Multiple verification attempts require separate areas and preserve all old attempts. No automatic latest-success aggregation may erase a failed event.

INDEPENDENCE remains NOT_TESTED and ACCEPTANCE PARTIAL even after technical verification; separate session/execution/person/host/credentials must be evidenced externally. Same caller/local test is no independence claim. `production_permit=false` always. Real permission/retention/availability, crash consistency under power loss and adversarial parent-directory races are not established. Use only controlled private local test roots; hostile concurrent filesystem mutation is outside the inherited adapter's guarantee.

If adapter save completes but later receipt extension fails, its underlying storage receipt remains, while extension emits failure. This is an incomplete extension operation, not permission to remove/retry/overwrite the object. Preserve both records for reconciliation. Interrupted journals/partial files are retained. Collision stops (no automatic rename exception implementation). New service adapter, authenticated approvals, historical ZIP format support and independent real save/readback require a separate reviewed change and scoped permission.

## Validation

Run `python3 tests/level2/test_receipt.py`. Cases include normal receipt/history, write failure injection, bad hash, missing source, receipt and actual mismatch, missing retrieval, ACL unknown, unapproved, real-input rejection, repeat/concurrent attempts and existing evidence non-destruction, unsafe/duplicate ZIP, CRC and manifest/HEAD failures. CI runs these and the unchanged stage1b2 normal/boundary/risk suites in isolated runner-temp areas. Injection is not an actual remote ACL or disk-full measurement. No secrets, real artifacts or external storage are used in CI.
