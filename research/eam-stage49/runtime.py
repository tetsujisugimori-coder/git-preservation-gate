"""Provision disposable synthetic credentials and a Stage 49 registry."""

import argparse
from contextlib import closing
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_hex, token_bytes
import sqlite3
from time import time
from uuid import uuid4

from authority import Authority, Hold, SAVED_FIELDS, TransferRegistry, check_bytes, provision
from central45 import CONTRACT, delivery
from eam_bridge import catalog_roundtrip, fixture_path, provenance
from preflight import ROLES
from prepare_eam import BLOBS, git_blob_id
from trace46 import TraceRegistry
from transfer44 import Principal, canonical, strict_json
from witness import Witness

SOURCE = "synthetic-source"
DESTINATION = "synthetic-existing-storage"
OBJECT = "synthetic-fixed-123"
EVIDENCE = "synthetic-evidence"


def native(registry, operation, subject, action, *args):
    request = "stage49-" + operation
    expected = registry.snapshot()["generation"]
    command = {"request": request, "operation": operation, "arguments": {},
               "expected_generation": expected, "registry": registry.snapshot()["id"]}
    with registry.authorized(command, Principal(subject, subject, "custodian", "0" * 64), None):
        return action(request, expected, *args)


def initialize(root, witness, upstream, *, pilot=None, promote=False, ttl=3600, clock=time):
    root, witness, upstream = [Path(p).resolve() for p in (root, witness, upstream)]
    if not 30 <= ttl <= 7200 or root == witness.parent or witness.exists():
        raise Hold("INVALID_RUNTIME_LOCATIONS_OR_LIFETIME")
    if pilot is not None and promote:
        raise Hold("ACTIVATION_REQUIRES_DEDICATED_SYNTHETIC_REGISTRY")
    if any(git_blob_id((upstream / name).read_bytes()) != expected for name, expected in BLOBS.items()):
        raise Hold("N3_FIXED_FILES_MISMATCH")
    root.mkdir(exist_ok=False)
    path = root / "registry.sqlite"
    now, epoch = int(clock()), uuid4().hex
    until = date.today() + timedelta(days=365)
    if pilot is None:
        source = (b"Central Stage 49 synthetic fixed specimen. " * 3)[:123]
        draft = {"schema": 3, "holds": [], "stores": [
            {"store_id": SOURCE, "provider": "LOCAL", "state": "CONNECTED", "origin": "MANUAL",
             "certification": "HOLD"}], "copies": [
            {"copy_id": "central-synthetic-original", "store_id": SOURCE,
             "object_id": OBJECT, "name": "synthetic-specimen.bin", "evidence_id": EVIDENCE,
             "project": "central-synthetic-project", "role": "ORIGINAL",
             "url": "https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/69",
             "retain_until": until.isoformat(), "size": len(source), "sha256": sha256(source).hexdigest()}]}
        normalized = catalog_roundtrip(upstream, draft, root / "catalog-normalized")
        original = normalized["copies"][0]
        with closing(TraceRegistry(path, create_id="stage49-synthetic-" + epoch)) as registry:
            registry.bind_input(canonical(draft), normalized, initialize=True)
            native(registry, "register_location", "actor-custodian", registry.register_location,
                   SOURCE, "SSD_FIXTURE", "synthetic-source-fixture")
            native(registry, "enroll", "actor-custodian", registry.register_evidence,
                   original["evidence_id"], original["copy_id"], original["store_id"],
                   source, provenance(original), "actor-custodian", until.isoformat(), until.isoformat())
            old_rev = 1
    else:
        pilot = Path(pilot).resolve(strict=True)
        if root.is_relative_to(pilot) or witness.is_relative_to(pilot):
            raise Hold("RUNTIME_MUST_BE_OUTSIDE_LEGACY_PILOT")
        # Read the previously nominated isolated state. Never open the old registry rw.
        legacy = pilot / "registry.sqlite"
        if not (pilot / "CENTRAL-OWNER-HANDOFF.json").is_file():
            raise Hold("ISOLATED_PILOT_HANDOFF_MISSING")
        with (closing(sqlite3.connect(legacy.as_uri() + "?mode=ro", uri=True)) as old,
              closing(sqlite3.connect(path)) as clone):
            if old.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise Hold("LEGACY_INTEGRITY")
            old.backup(clone)
        old_catalog = (pilot / "catalog-schema3.json").read_bytes()
        draft = strict_json(old_catalog)
        normalized = catalog_roundtrip(upstream, draft, root / "catalog-normalized")
        original = normalized["copies"][0]
        source = fixture_path(pilot / "fixtures", original["store_id"], original["object_id"]).read_bytes()
        old_rev = strict_json((pilot / "delivery.json").read_bytes())["payload"]["revision"]
        with closing(TraceRegistry(path)) as registry:
            registry.bind_input(old_catalog, normalized, initialize=False)
    with closing(TraceRegistry(path)) as registry:
        registry_id = registry.snapshot()["id"]
        native(registry, "destination", "actor-custodian", registry.register_location,
               DESTINATION, "DRIVE_FIXTURE", "stage49-synthetic-existing-version")
    trial = "stage49-synthetic-" + epoch
    key = token_bytes(32)
    scope = {"contract": CONTRACT, "issuer": "stage49-synthetic", "route": "loopback",
             "audience": registry_id}
    # This version is confined to the new disposable registry's scope.
    revision = old_rev + 1
    packet = delivery(scope, revision, now, now + ttl, draft, key)
    plan = {"registry": registry_id, "epoch": epoch, "trial": trial, "transfer": "stage49-transfer",
            "evidence": original["evidence_id"], "size": 123, "sha256": original["sha256"],
            "provenance": provenance(original), "revision": revision,
            "delivery_digest": sha256(packet).hexdigest(),
            "source_copy": original["copy_id"], "source_location": original["store_id"],
            "destination_copy": "stage49-synthetic-destination", "destination_location": DESTINATION,
            "origin_trial": "stage49-synthetic-prior-preservation", "origin_revision": old_rev,
            "object_id": "synthetic-saved-object", "drive_revision": "synthetic-saved-revision",
            "drive_folder": "synthetic-recognized-location", "create_request": "synthetic-prior-create",
            "recognition": "synthetic-recognition", "retain_until": now + 86400,
            "custody_subject": "actor-copier", "source_evidence": "synthetic-prior-source-evidence"}
    check_bytes(source, plan)
    common = {k: plan[k] for k in SAVED_FIELDS}
    common.update(observed_at=now - 10, verified_at=now, verified_until=now + ttl,
                  method="SYNTHETIC_PINNED_REVISION", direct_revision=True)
    stored = {**common, "reference": "synthetic-saved-observation", "subject": "actor-copier"}
    received = {**common, "reference": "synthetic-received-observation", "subject": "actor-receiver",
                "derived_from": stored["reference"]}
    old_restored = {**common, "reference": "synthetic-historical-restore", "subject": "actor-receiver",
                    "derived_from": received["reference"], "was_empty": True, "readback": True}
    # Preserve the original receipt's shared receiver/restorer, and supply a separate new observation.
    restored = {**old_restored, "reference": "synthetic-independent-restore", "subject": "actor-restorer",
                "observed_at": now}
    binding = {"reference": "stage49-synthetic-adoption", "subject": "synthetic-central-verifier",
               "reason": "Reuse an existing pinned synthetic version",
               "historical": {"stored": stored, "received": received, "restored": old_restored}}
    # Synthetic only. Read an existing payload and directly verify its isolated restoration.
    existing = root / "synthetic-existing.bin"
    with existing.open("xb") as f:
        f.write(source)
    received_bytes = existing.read_bytes()
    restore_area = root / "synthetic-restore"
    restore_area.mkdir()
    restored_file = restore_area / "specimen.bin"
    with restored_file.open("xb") as f:
        f.write(received_bytes)
    observations = {"stored": (stored, existing.read_bytes()), "received": (received, received_bytes),
                    "restored": (restored, restored_file.read_bytes())}
    credentials = {role: token_hex(32) for role in (*ROLES.values(), "auditor")}
    grants = [(sha256(token.encode()).hexdigest(), "actor-" + role, role, "synthetic-grant-" + role,
               trial, now, now + ttl) for role, token in credentials.items()]
    adoption = provision(path, witness, plan=plan, source=source, binding=binding, observations=observations,
                         grants=grants, delivery=packet, key=key, scope=scope, max_age=ttl, synthetic=True,
                         allow_activation=promote, clock=clock)
    for role, token in credentials.items():
        with (root / (role + ".token")).open("x", encoding="ascii") as f:
            f.write(token + "\n")
    (root / "connection.json").write_bytes(canonical({
        "plan": plan, "expires": now + ttl, "adoption_ref": adoption,
        "activate": promote, "registry_file": str(path), "witness_file": str(witness)}))
    return path, plan, credentials


def reflect(authority, credential):
    point, prior = authority.checkpoint_material(credential)
    authority.witness.append(point, prior)
    # This is an immediate direct read; the auditor can repeat it in a separate process.
    return authority.witness.read()


def set_hold(path, held):
    with closing(TransferRegistry(path)) as registry, registry.transaction(write=True) as db:
        adoption = db.execute("SELECT receipt FROM eam49_adoption").fetchone()
        if not held and (adoption is None or json.loads(adoption["receipt"]).get("synthetic") is not True):
            raise Hold("REAL_HOLD_MUST_REMAIN")
        db.execute("UPDATE eam49_control SET held=? WHERE singleton=1", (int(held),))


def revoke(path, reference):
    with closing(TransferRegistry(path)) as registry, registry.transaction(write=True) as db:
        if db.execute("UPDATE eam49_grants SET revoked=1 WHERE reference=?", (reference,)).rowcount != 1:
            raise Hold("QUALIFICATION_NOT_FOUND")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--runtime", type=Path, required=True)
    init.add_argument("--witness", type=Path, required=True)
    init.add_argument("--upstream", type=Path, required=True)
    init.add_argument("--pilot", type=Path)
    init.add_argument("--promote", action="store_true")
    init.add_argument("--ttl", type=int, default=3600)
    publish = sub.add_parser("reflect")
    publish.add_argument("--registry", type=Path, required=True)
    publish.add_argument("--witness", type=Path, required=True)
    publish.add_argument("--token", type=Path, required=True)
    read = sub.add_parser("witness-read")
    read.add_argument("--witness", type=Path, required=True)
    for name in ("stop", "resume"):
        sub.add_parser(name).add_argument("--registry", type=Path, required=True)
    deny = sub.add_parser("revoke")
    deny.add_argument("--registry", type=Path, required=True)
    deny.add_argument("--reference", required=True)
    args = parser.parse_args()
    if args.command == "init":
        initialize(args.runtime, args.witness, args.upstream, pilot=args.pilot, promote=args.promote, ttl=args.ttl)
        print("SYNTHETIC_RUNTIME_PROVISIONED")
    elif args.command == "reflect":
        print(json.dumps(reflect(Authority(args.registry, args.witness), args.token.read_text().strip())))
    elif args.command == "witness-read":
        print(json.dumps(Witness(args.witness).read()))
    elif args.command == "revoke":
        revoke(args.registry, args.reference)
        print("REVOKED")
    else:
        set_hold(args.registry, args.command == "stop")
        print("HELD" if args.command == "stop" else "SYNTHETIC_HOLD_RELEASED")


if __name__ == "__main__":
    main()
