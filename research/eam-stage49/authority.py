"""Stage49 API over the existing Central N3 transfer registry and state machine."""

from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from time import time

from dependencies import load
from witness import Witness, WitnessError, matches

load()

from central45 import CentralFixture
from eam42 import expected_schema, identify, schema_entries
from preflight import ROLES, STATES
from trace46 import RECEIPT, STAGES, TraceRegistry
from transfer44 import Principal
from transfer_contract import SCHEMA, confirmed, digest, encode, reconcile, valid_binding, valid_command

OPERATIONS = {state: operation for operation, (state, _) in STAGES.items()}
DESTINATION = dict(zip(STATES, ("ABSENT", "STAGED", "RECEIVED", "RESTORED", "ACTIVE")))
OBSERVATIONS = dict(zip(STATES[1:], ("stored", "received", "restored", "restored")))
SAVED_FIELDS = ("origin_trial", "origin_revision", "evidence", "provenance", "source_evidence",
                "object_id", "drive_revision", "drive_folder", "create_request", "recognition",
                "retain_until", "custody_subject", "size", "sha256")
CONTRACT = "central.n3-adoption/1"
AUTHORITY_SCHEMA = """
CREATE TABLE eam49_control (singleton INT PRIMARY KEY CHECK(singleton=1), plan TEXT NOT NULL,
    base INT NOT NULL, base_digest TEXT NOT NULL, delivery BLOB NOT NULL, revision INT NOT NULL,
    packet_sha TEXT NOT NULL, key BLOB NOT NULL, scope TEXT NOT NULL, max_age INT NOT NULL,
    held INT NOT NULL, allow_activation INT NOT NULL);
CREATE TABLE eam49_adoption (ref TEXT PRIMARY KEY, receipt TEXT NOT NULL, source BLOB NOT NULL);
CREATE TABLE eam49_grants (credential TEXT PRIMARY KEY, subject TEXT NOT NULL, role TEXT NOT NULL,
    reference TEXT NOT NULL UNIQUE, trial TEXT NOT NULL, valid_from INT NOT NULL,
    expires INT NOT NULL, revoked INT NOT NULL);
CREATE TABLE eam49_observations (kind TEXT PRIMARY KEY, detail TEXT NOT NULL, data BLOB NOT NULL);
"""


class Hold(ValueError):
    pass


class TransferRegistry(TraceRegistry):
    """Reuse the existing request ledger and stage methods in one SQLite transaction."""

    def __init__(self, path, *, provision=False):
        self.path = Path(path).resolve(strict=True)
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, isolation_level=None,
                                  timeout=4)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            if self.db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise Hold("REGISTRY_JOURNAL_MODE")
            if self.db.execute("PRAGMA synchronous").fetchone()[0] < 2:
                raise Hold("REGISTRY_DURABILITY")
            expected = expected_schema()
            if not provision:
                with closing(sqlite3.connect(":memory:")) as fixture:
                    fixture.executescript(AUTHORITY_SCHEMA)
                    expected = sorted(expected + schema_entries(fixture))
            if schema_entries(self.db) != expected:
                raise Hold("REGISTRY_SCHEMA_MISMATCH")
        except BaseException:
            self.db.close()
            raise

    @contextmanager
    def _transaction(self):
        if not self.db.in_transaction or self._authorization is None:
            raise Hold("TRANSACTION_REQUIRED")
        # The API owns the outer transaction, including the trace and final admission check.
        yield

    @contextmanager
    def transaction(self, write=False):
        self.db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        try:
            yield self.db
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise


def hash_bytes(data):
    return sha256(data).hexdigest()


def receipt_point(plan, generation, receipt=None):
    return {"registry": plan["registry"], "epoch": plan["epoch"], "generation": generation,
            "receipt_digest": digest(receipt) if receipt is not None else None}


def check_bytes(data, plan):
    if type(data) is not bytes or len(data) != plan["size"] or hash_bytes(data) != plan["sha256"]:
        raise Hold("EVIDENCE_BYTES_MISMATCH")


def check_observation(kind, detail, plan, now, *, fresh):
    if not isinstance(detail, dict) or any(detail.get(k) != plan[k] for k in SAVED_FIELDS):
        raise Hold("SAVED_REVISION_OR_CUSTODY_MISMATCH")
    for name in ("reference", "subject", "method"):
        identify(detail.get(name))
    observed, verified, until = [detail.get(k) for k in ("observed_at", "verified_at", "verified_until")]
    if (any(type(t) is not int for t in (observed, verified, until))
            or not 0 < observed <= verified <= now or until <= verified or fresh and now >= until):
        raise Hold("OBSERVATION_EXPIRED_OR_INVALID")
    if kind == "stored" and detail["subject"] != plan["custody_subject"]:
        raise Hold("STORAGE_SUBJECT_MISMATCH")
    if kind in ("received", "restored"):
        identify(detail.get("derived_from"))
        if detail.get("direct_revision") is not True:
            raise Hold("DIRECT_REVISION_UNCONFIRMED")
    if kind == "restored" and (detail.get("was_empty") is not True or detail.get("readback") is not True):
        raise Hold("RESTORE_READBACK_REQUIRED")
    result = {k: detail[k] for k in ("reference", "subject", "method", "observed_at")}
    if kind in ("received", "restored"):
        result["derived_from"] = detail["derived_from"]
    return {"kind": kind, **result}


def check_grants(grants, plan):
    subjects = {}
    for row in grants:
        token, subject, role, ref, trial, start, end = row
        for value in (subject, ref):
            identify(value)
        if (type(token) is not str or len(token) != 64
                or any(char not in "0123456789abcdef" for char in token)
                or role not in {*ROLES.values(), "auditor"} or trial != plan["trial"]
                or type(start) is not int or type(end) is not int or not 0 < start < end):
            raise Hold("GRANT_INVALID")
        subjects.setdefault(subject, set()).add(role)
    if any("auditor" in roles and len(roles) != 1 for roles in subjects.values()):
        raise Hold("AUDIT_SUBJECT_REUSED")
    if {role for roles in subjects.values() for role in roles} != {*ROLES.values(), "auditor"}:
        raise Hold("REQUIRED_GRANT_MISSING")


def base_fingerprint(db, generation):
    return digest([list(row) for row in db.execute(
        "SELECT id,payload,generation,outcome FROM requests WHERE generation<=? ORDER BY generation",
        (generation,))])


def validate_source(db, plan, allow_retained=False):
    source = db.execute("SELECT * FROM copies WHERE id=?", (plan["source_copy"],)).fetchone()
    evidence = db.execute("SELECT * FROM evidence WHERE id=?", (plan["evidence"],)).fetchone()
    if (source is None or evidence is None
            or (source["location"], source["evidence"]) != (plan["source_location"], plan["evidence"])
            or (evidence["size"], evidence["sha"], evidence["provenance"])
            != (plan["size"], plan["sha256"], plan["provenance"])
            or source["state"] != ("RETAINED" if allow_retained else "ACTIVE")):
        raise Hold("SOURCE_REGISTRY_MISMATCH")


def provision(path, witness, *, plan, source, binding, observations, grants, delivery, key, scope,
              max_age, synthetic, allow_activation=False, clock=time):
    """Extend a verified isolated registry and record the adoption, without copying a stored object."""
    now = int(clock())
    if (not valid_binding(plan) or plan["size"] != 123 or plan["trial"] == plan["origin_trial"]
            or type(synthetic) is not bool or type(allow_activation) is not bool
            or allow_activation and not synthetic or now >= plan["retain_until"]):
        raise Hold("ADOPTION_SCOPE_INVALID")
    check_bytes(source, plan)
    check_grants(grants, plan)
    for k in ("reference", "subject", "reason"):
        identify(binding.get(k))
    old = binding.get("historical")
    if type(old) is not dict or set(old) != {"stored", "received", "restored"}:
        raise Hold("HISTORICAL_RECEIPTS_REQUIRED")
    seen = set()
    previous = None
    for kind in ("stored", "received", "restored"):
        evidence = check_observation(kind, old[kind], plan, now, fresh=False)
        if (evidence["reference"] in seen or previous is not None and (
                evidence["derived_from"] != previous["reference"]
                or evidence["observed_at"] < previous["observed_at"])):
            raise Hold("HISTORICAL_RECEIPT_LINEAGE")
        previous = evidence
        seen.add(evidence["reference"])
    if "stored" not in observations or any(k not in {"stored", "received", "restored"} for k in observations):
        raise Hold("SAVED_OBSERVATION_REQUIRED")
    for kind, (detail, data) in observations.items():
        check_bytes(data, plan)
        if data != source:
            raise Hold("EVIDENCE_BYTES_MISMATCH")
        check_observation(kind, detail, plan, now, fresh=True)
    for field in ("reference", "subject", "observed_at", "method"):
        if observations["stored"][0][field] != old["stored"][field]:
            raise Hold("SAVED_OBSERVATION_REPLACED")
    witness = Path(witness).resolve()
    if witness.exists() or witness.parent == Path(path).resolve().parent:
        raise Hold("WITNESS_REQUIRES_SEPARATE_LOCATION")
    verify_delivery(plan, delivery, (plan["revision"], plan["delivery_digest"]), key, scope,
                    max_age, clock)
    if scope["audience"] != plan["registry"]:
        raise Hold("DELIVERY_SCOPE_MISMATCH")
    with closing(TransferRegistry(path, provision=True)) as registry:
        db = registry.db
        # DDL begins the same transaction as all adoption and grant writes.
        db.executescript("BEGIN IMMEDIATE;\n" + AUTHORITY_SCHEMA)
        try:
            snapshot = registry.snapshot()
            base = snapshot["generation"]
            if (snapshot["id"] != plan["registry"]
                    or db.execute("SELECT 1 FROM transfers LIMIT 1").fetchone() is not None
                    or db.execute("SELECT 1 FROM copies WHERE id=?", (plan["destination_copy"],)).fetchone()
                    or db.execute("SELECT 1 FROM locations WHERE id=?", (plan["destination_location"],)).fetchone()
                    is None
                    or db.execute("SELECT count(*) FROM requests").fetchone()[0] != base):
                raise Hold("REGISTRY_NOT_ELIGIBLE")
            validate_source(db, plan)
            record = {"schema": CONTRACT, "plan": plan, "basis": binding,
                      "observations": {kind: digest(detail) for kind, (detail, _) in observations.items()},
                      "issued_at": now, "synthetic": synthetic}
            ref = digest(record)
            db.execute("INSERT INTO eam49_adoption VALUES (?,?,?)", (ref, encode(record), source))
            db.execute("INSERT INTO eam49_control VALUES (1,?,?,?,?,?,?,?,?,?,?,?)",
                       (encode(plan), base, base_fingerprint(db, base), delivery, plan["revision"],
                        plan["delivery_digest"], key, encode(scope), max_age, 0, int(allow_activation)))
            db.executemany("INSERT INTO eam49_grants VALUES (?,?,?,?,?,?,?,0)", grants)
            db.executemany("INSERT INTO eam49_observations VALUES (?,?,?)",
                           [(kind, encode(detail), data) for kind, (detail, data) in observations.items()])
            db.commit()
        except BaseException:
            db.rollback()
            raise
    Witness(witness).initialize(receipt_point(plan, base))
    return ref


def verify_delivery(plan, raw, head, key, scope, max_age, clock):
    if head != (plan["revision"], plan["delivery_digest"]):
        raise Hold("DELIVERY_BINDING_MISMATCH")
    fixture = CentralFixture(Path("."), Path("."), issuer=scope["issuer"], route=scope["route"],
                             audience=scope["audience"], key=key, now=lambda: int(clock()), max_age=max_age)
    packet = fixture.validate(raw, head)
    catalog = packet["catalog"]
    if (not isinstance(catalog, dict) or type(catalog.get("schema")) is not int
            or catalog["schema"] != 3 or type(catalog.get("holds")) is not list
            or type(catalog.get("copies")) is not list):
        raise Hold("CATALOG_INVALID")
    sources = [row for row in catalog["copies"] if isinstance(row, dict)
               and row.get("copy_id") == plan["source_copy"]]
    expected = {"store_id": plan["source_location"], "evidence_id": plan["evidence"],
                "size": plan["size"], "sha256": plan["sha256"]}
    if (len(sources) != 1 or any(sources[0].get(k) != v for k, v in expected.items())
            or type(sources[0].get("project")) is not str or not sources[0]["project"]):
        raise Hold("CATALOG_BINDING_MISMATCH")
    for hold in catalog["holds"]:
        if not isinstance(hold, dict) or not isinstance(hold.get("project", ""), str):
            raise Hold("CATALOG_HOLD_INVALID")
        if hold.get("project", "") in ("", sources[0]["project"]):
            raise Hold("CENTRAL_HOLD")


class Authority:
    def __init__(self, registry, witness, *, clock=time):
        self.path = Path(registry).resolve(strict=True)
        self.witness = witness if isinstance(witness, Witness) else Witness(witness)
        if self.path.parent == self.witness.path.parent or self.path == self.witness.path:
            raise Hold("WITNESS_REQUIRES_SEPARATE_LOCATION")
        if self.witness.path.exists() and self.path.samefile(self.witness.path):
            raise Hold("WITNESS_REQUIRES_SEPARATE_LOCATION")
        self.clock = clock

    @contextmanager
    def context(self, credential, *, write=False, role=None, command=None):
        with closing(TransferRegistry(self.path)) as registry, registry.transaction(write) as db:
            control = db.execute("SELECT * FROM eam49_control WHERE singleton=1").fetchone()
            if control is None:
                raise Hold("AUTHORITY_MISSING")
            plan = json.loads(control["plan"])
            actor = self.authorize(db, plan, credential, int(self.clock()), role)
            if command is not None and command["plan"] != plan:
                raise Hold("TRIAL_OR_PLAN_MISMATCH")
            history, adoption = self.history(registry, control, plan)
            yield registry, control, plan, actor, history, adoption

    @staticmethod
    def authorize(db, plan, credential, now, role):
        if type(credential) is not str or not 1 <= len(credential) <= 512:
            raise Hold("QUALIFICATION_DENIED")
        actor = db.execute("SELECT * FROM eam49_grants WHERE credential=?",
                           (hash_bytes(credential.encode("utf-8")),)).fetchone()
        if (actor is None or actor["trial"] != plan["trial"] or actor["revoked"] != 0
                or not actor["valid_from"] <= now < actor["expires"]
                or role is not None and actor["role"] != role):
            raise Hold("QUALIFICATION_DENIED")
        return actor

    @staticmethod
    def history(registry, control, plan):
        db = registry.db
        base = control["base"]
        snapshot = registry.snapshot()
        if (snapshot["id"] != plan["registry"]
                or base_fingerprint(db, base) != control["base_digest"]):
            raise Hold("REGISTRY_BASE_MISMATCH")
        records = db.execute("SELECT * FROM eam49_adoption").fetchall()
        if len(records) != 1:
            raise Hold("ADOPTION_MISSING")
        adoption = records[0]
        record = json.loads(adoption["receipt"])
        if (record.get("schema") != CONTRACT or record.get("plan") != plan
                or adoption["ref"] != digest(record)
                or record.get("synthetic") is not True and control["allow_activation"] != 0):
            raise Hold("ADOPTION_MISMATCH")
        commands, receipts, lookups = [], [], {}
        for row in db.execute("SELECT * FROM requests WHERE generation>? ORDER BY generation", (base,)):
            stored = json.loads(row["outcome"])
            command, receipt = stored.get("eam49_command"), stored.get("eam49_receipt")
            trace = stored.get(RECEIPT)
            if (not isinstance(receipt, dict) or not isinstance(trace, dict)
                    or stored.get("status") != "COMMITTED" or receipt.get("plan") != plan
                    or receipt.get("adoption_ref") != adoption["ref"]
                    or row["generation"] != base + len(receipts) + 1
                    or (receipt.get("request"), receipt.get("generation"), receipt.get("state"))
                    != (row["id"], row["generation"], stored.get("state"))
                    or any(trace.get(key) != receipt.get(key) for key in
                           ("request", "previous_request", "generation", "state", "subject", "role"))
                    or any(trace.get(key) != plan[key] for key in
                           ("registry", "transfer", "evidence", "provenance", "size", "sha256",
                            "source_copy", "source_location", "destination_copy", "destination_location"))):
                raise Hold("LEDGER_RECEIPT_INCONSISTENT")
            commands.append(command)
            receipts.append(receipt)
            lookups[row["id"]] = {"status": "COMMITTED", "receipt": receipt}
        checked = reconcile(commands, receipts, lookups)
        if len(receipts) > len(STATES) or any(checked[s] != "MATCHED" for s in STATES[:len(receipts)]):
            raise Hold("LEDGER_RECEIPT_INCONSISTENT")
        if snapshot["generation"] != base + len(receipts):
            raise Hold("LEDGER_GENERATION_INCONSISTENT")
        Authority.check_copies(db, plan, receipts)
        return receipts, adoption

    @staticmethod
    def check_copies(db, plan, receipts):
        current = receipts[-1]["state"] if receipts else None
        validate_source(db, plan, current == "ACTIVATED")
        jobs = db.execute("SELECT * FROM transfers").fetchall()
        target = db.execute("SELECT * FROM copies WHERE id=?", (plan["destination_copy"],)).fetchone()
        if current is None:
            if jobs or target:
                raise Hold("LEDGER_COPY_STATE_INCONSISTENT")
            return
        if len(jobs) != 1:
            raise Hold("LEDGER_COPY_STATE_INCONSISTENT")
        job = jobs[0]
        if (job["id"], job["source"], job["destination"], job["replica"], job["state"]) != (
                plan["transfer"], plan["source_copy"], plan["destination_location"],
                plan["destination_copy"], current):
            raise Hold("LEDGER_COPY_STATE_INCONSISTENT")
        for index, column in enumerate(("copy_actor", "received_by", "restored_by"), 1):
            if job[column] != (receipts[index]["subject"] if len(receipts) > index else None):
                raise Hold("LEDGER_COPY_STATE_INCONSISTENT")
        if current == "REQUESTED":
            if target is not None:
                raise Hold("LEDGER_COPY_STATE_INCONSISTENT")
            return
        if target is None or (target["location"], target["evidence"], target["state"]) != (
                plan["destination_location"], plan["evidence"],
                "ACTIVE" if current == "ACTIVATED" else "STAGED"):
            raise Hold("LEDGER_COPY_STATE_INCONSISTENT")

    def checkpoint(self, control, plan, history, *, allow_unavailable=False):
        base = control["base"]
        current = receipt_point(plan, base + len(history), history[-1] if history else None)
        try:
            stored = self.witness.read()
        except (OSError, sqlite3.Error, WitnessError):
            if allow_unavailable:
                return current, "UNAVAILABLE"
            raise Hold("CHECKPOINT_UNAVAILABLE") from None
        position = stored["generation"] - base
        if not 0 <= position <= len(history):
            raise Hold("REGISTRY_ROLLBACK_OR_CHECKPOINT_DIVERGENCE")
        earlier = receipt_point(plan, base + position, history[position - 1] if position else None)
        if not matches(stored, earlier):
            raise Hold("CHECKPOINT_BRANCH_OR_EPOCH_MISMATCH")
        if not isinstance(stored["updated_at"], str) or not stored["updated_at"]:
            raise Hold("CHECKPOINT_TIME_MISSING")
        return current, "MATCHED" if position == len(history) else "PENDING"

    @staticmethod
    def recorded(registry, command):
        stored = registry.lookup(command["request"])
        if stored == {"status": "UNKNOWN"}:
            return None
        if stored.get("eam49_command") != command:
            raise Hold("REQUEST_CONTENT_CONFLICT")
        return {"status": "COMMITTED", "receipt": stored["eam49_receipt"]}

    def admission(self, control, plan, record, state, now):
        if control["held"] != 0:
            raise Hold("CENTRAL_HOLD")
        if now >= plan["retain_until"]:
            raise Hold("RETENTION_EXPIRED")
        if state == "ACTIVATED" and control["allow_activation"] != 1:
            raise Hold("SOURCE_MUST_STAY_ACTIVE")
        if record.get("synthetic") is not True:
            raise Hold("REAL_ADOPTION_REQUIRES_APPROVED_RUNTIME")
        verify_delivery(plan, control["delivery"], (control["revision"], control["packet_sha"]),
                        control["key"], json.loads(control["scope"]), control["max_age"], self.clock)

    @staticmethod
    def prerequisite(command, history, actor, now):
        index = STATES.index(command["state"])
        if len(history) != index:
            raise Hold("PREDECESSOR_UNKNOWN_OR_STAGE_CONFLICT")
        if actor["subject"] in {receipt["subject"] for receipt in history}:
            raise Hold("SUBJECT_REUSED")
        if history:
            previous = history[-1]
            if (previous["request"] != command["previous_request"]
                    or digest(previous) != command["previous_receipt"]
                    or previous["generation"] != command["expected_generation"]
                    or previous["issued_at"] > now):
                raise Hold("PREDECESSOR_MISMATCH")

    @staticmethod
    def evidence(db, plan, state, actor, history, adoption, now):
        source = adoption["source"]
        check_bytes(source, plan)
        if state == "REQUESTED":
            return {"kind": "source", "reference": plan["source_evidence"], "subject": actor["subject"],
                    "observed_at": now, "method": "CENTRAL_PINNED_N3"}
        stamps = json.loads(adoption["receipt"])["observations"]
        stored = Authority.observation(db, "stored", plan, source, now, stamps)
        if state == "COPIED":
            if stored["subject"] != actor["subject"]:
                raise Hold("OBSERVATION_SUBJECT_MISMATCH")
            return stored
        if stored != history[1]["attestation"]:
            raise Hold("SAVED_OBSERVATION_CHANGED")
        result = Authority.observation(db, OBSERVATIONS[state], plan, source, now, stamps)
        previous = history[-1]["attestation"]
        if state == "ACTIVATED":
            if result != previous:
                raise Hold("RESTORE_ATTESTATION_CHANGED")
        elif (result["subject"] != actor["subject"] or result["derived_from"] != previous["reference"]
              or result["observed_at"] < previous["observed_at"]):
            raise Hold("OBSERVATION_LINEAGE_OR_SUBJECT")
        return result

    @staticmethod
    def observation(db, kind, plan, source, now, stamps):
        row = db.execute("SELECT * FROM eam49_observations WHERE kind=?", (kind,)).fetchone()
        if row is None:
            raise Hold("OBSERVATION_MISSING")
        if row["data"] != source:
            raise Hold("EVIDENCE_BYTES_MISMATCH")
        detail = json.loads(row["detail"])
        result = check_observation(kind, detail, plan, now, fresh=True)
        if stamps.get(kind) != digest(detail):
            raise Hold("ADOPTION_OBSERVATION_CHANGED")
        return result

    def execute(self, command, credential):
        if not valid_command(command):
            raise Hold("INVALID_COMMAND")
        state = command["state"]
        role = ROLES[state]
        with self.context(credential, write=True, role=role) as parts:
            registry, control, plan, actor, history, adoption = parts
            _, checkpoint = self.checkpoint(control, plan, history, allow_unavailable=True)
            prior = self.recorded(registry, command)
            if prior is not None:
                if prior["receipt"]["subject"] != actor["subject"]:
                    raise Hold("REQUEST_SUBJECT_CONFLICT")
                return prior
            if command["plan"] != plan:
                raise Hold("TRIAL_OR_PLAN_MISMATCH")
            if checkpoint != "MATCHED":
                raise Hold("CHECKPOINT_" + checkpoint)
            now = int(self.clock())
            record = json.loads(adoption["receipt"])
            self.admission(control, plan, record, state, now)
            if registry.snapshot()["generation"] != command["expected_generation"]:
                raise Hold("GENERATION_CONFLICT")
            self.prerequisite(command, history, actor, now)
            evidence = self.evidence(registry.db, plan, state, actor, history, adoption, now)
            qualification = self.authorize(registry.db, plan, credential, int(self.clock()), role)
            outcome = self.transition(registry, command, actor, adoption["source"])
            issued = int(self.clock())
            if issued < now:
                raise Hold("CLOCK_REGRESSION")
            receipt = {"schema": SCHEMA, "plan": plan, "request": command["request"],
                       "request_digest": digest(command), "state": state,
                       "previous_request": command["previous_request"],
                       "previous_receipt": command["previous_receipt"], "generation": outcome["generation"],
                       "subject": actor["subject"], "role": role, "issued_at": issued,
                       "qualification_ref": qualification["reference"], "adoption_ref": adoption["ref"],
                       "attestation": evidence}
            reply = {"status": "COMMITTED", "receipt": receipt}
            if not confirmed(command, reply):
                raise Hold("RECEIPT_INVALID")
            outcome.update(eam49_command=command, eam49_receipt=receipt)
            registry.db.execute("UPDATE requests SET outcome=? WHERE id=?",
                                (encode(outcome), command["request"]))
            self.check_copies(registry.db, plan, [*history, receipt])
            if self.checkpoint(control, plan, history)[1] != "MATCHED":
                raise Hold("CHECKPOINT_CHANGED_DURING_COMMIT")
            final = int(self.clock())
            self.authorize(registry.db, plan, credential, final, role)
            self.admission(control, plan, record, state, final)
            if final < issued:
                raise Hold("CLOCK_REGRESSION")
            if state != "REQUESTED" and self.evidence(
                    registry.db, plan, state, actor, history, adoption, final) != evidence:
                raise Hold("EVIDENCE_CHANGED")
            return reply

    @staticmethod
    def transition(registry, command, actor, source):
        plan, state = command["plan"], command["state"]
        transfer = plan["transfer"]
        action, args = {
            "REQUESTED": (registry.request_transfer, (transfer, plan["source_copy"],
                                                     plan["destination_location"], plan["destination_copy"])),
            "COPIED": (registry.record_copy, (transfer, source, actor["subject"])),
            "RECEIVED": (registry.record_receipt, (transfer, source, actor["subject"])),
            "RESTORED": (registry.record_isolated_restore, (transfer, source, actor["subject"])),
            "ACTIVATED": (registry.activate, (transfer,)),
        }[state]
        legacy = {"operation": OPERATIONS[state], "arguments": {"transfer": transfer},
                  "expected_generation": command["expected_generation"], "registry": plan["registry"],
                  "request": command["request"]}
        principal = Principal(actor["subject"], actor["subject"], actor["role"], actor["credential"])
        with registry.authorized(legacy, principal, None):
            action(command["request"], command["expected_generation"], *args)
            registry._record_transition(command["request"], actor["subject"], actor["role"], legacy)
        return registry.lookup(command["request"])

    def lookup(self, command, credential):
        if not valid_command(command):
            raise Hold("INVALID_COMMAND")
        with self.context(credential, command=command) as parts:
            registry, control, plan, actor, history, _ = parts
            self.checkpoint(control, plan, history, allow_unavailable=True)
            return self.recorded(registry, command) or {"status": "UNKNOWN"}

    def readback(self, credential):
        with self.context(credential, role="auditor") as parts:
            registry, control, plan, auditor, history, adoption = parts
            if auditor["subject"] in {row["subject"] for row in history}:
                raise Hold("AUDIT_SUBJECT_REUSED")
            point, status = self.checkpoint(control, plan, history, allow_unavailable=True)
            state = history[-1]["state"] if history else None
            return {"history": history, "checkpoint": {"schema": SCHEMA, **point},
                    "central_schema": 3, "external_checkpoint": status, "adoption_ref": adoption["ref"],
                    "adoption_receipt": json.loads(adoption["receipt"]),
                    "source_state": "RETAINED" if state == "ACTIVATED" else "ACTIVE",
                    "destination_state": DESTINATION.get(state, "ABSENT"),
                    "integrity": registry.db.execute("PRAGMA integrity_check").fetchone()[0]}

    def checkpoint_material(self, credential):
        """Read a committed point and its predecessor for a separate witness writer."""
        with self.context(credential, role="auditor") as parts:
            _, control, plan, _, history, _ = parts
            point, status = self.checkpoint(control, plan, history)
            if not history or status == "MATCHED":
                return point, point
            prior = receipt_point(plan, point["generation"] - 1,
                                  history[-2] if len(history) > 1 else None)
            return point, prior
