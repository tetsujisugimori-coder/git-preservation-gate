"""Stage 29 synthetic SQLite verification. No production adapters."""

from contextlib import closing
from dataclasses import asdict, dataclass
from hashlib import sha256
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eam28"))
from persistent_ledger import Version, canonical, digest, open_ledger


GENESIS = Version(0, digest(b"eam29 synthetic genesis"))
DOMAIN = "independent-fixture"


@dataclass(frozen=True)
class Receipt:
    operation_id: str
    evidence_id: str
    content_sha256: str
    repository: str
    run: int
    attempt: int
    job: int
    reviewer: str

    def valid(self):
        return (
            all(isinstance(value, str) and value.strip()
                for value in (self.operation_id, self.evidence_id, self.repository, self.reviewer))
            and all(type(value) is int and value > 0 for value in (self.run, self.attempt, self.job))
            and hex_digest(self.content_sha256)
        )


@dataclass(frozen=True)
class Observation:
    version: Version
    domain: str
    challenge: str
    at: int
    tag: str


def hex_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(ch in "0123456789abcdef" for ch in value)


def valid_version(value):
    return (isinstance(value, Version) and type(value.generation) is int
            and value.generation >= 0 and hex_digest(value.sha256))


def signature(key, version, domain, challenge, at):
    fields = [version.generation, version.sha256, domain, challenge, at]
    return hmac.new(key, canonical(fields), sha256).hexdigest()


def observe(provider, key, minimum, now):
    """Verify a fresh challenged response against a separately retained checkpoint."""
    if not valid_version(minimum):
        return "NO_RETAINED_CHECKPOINT", None
    challenge = secrets.token_hex(16)
    try:
        record = provider(challenge)
    except (OSError, sqlite3.Error):
        return "ANCHOR_UNAVAILABLE", None
    if not isinstance(record, Observation) or not valid_version(record.version):
        return "ANCHOR_INVALID", None
    version = record.version
    if (
        record.domain != DOMAIN or record.challenge != challenge or type(record.at) is not int
        or not 0 <= now() - record.at <= 30 or not hex_digest(record.tag)
    ):
        return "ANCHOR_STALE_OR_INVALID", None
    if not hmac.compare_digest(record.tag, signature(key, version, record.domain, challenge, record.at)):
        return "ANCHOR_INVALID", None
    if version.generation < minimum.generation:
        return "ANCHOR_ROLLBACK", None
    if version.generation == minimum.generation and version.sha256 != minimum.sha256:
        return "ANCHOR_CONFLICT", None
    return "OK", version


def event_version(parent, body):
    return Version(parent.generation + 1, digest(canonical([parent.generation + 1, parent.sha256, body])))


def create_ledger(path):
    with Path(path).open("xb"):
        pass
    with closing(open_ledger(path)) as db:
        db.execute("""CREATE TABLE events (
            generation INTEGER PRIMARY KEY, digest TEXT NOT NULL, parent TEXT NOT NULL,
            operation_id TEXT NOT NULL UNIQUE, evidence_id TEXT NOT NULL,
            repository TEXT NOT NULL, run_id INTEGER NOT NULL, attempt INTEGER NOT NULL, job INTEGER NOT NULL,
            receipt BLOB NOT NULL, UNIQUE(evidence_id, repository, run_id, attempt, job)
        )""")


class CheckpointConflict(ValueError):
    """An audited local history conflicts with a separately retained checkpoint."""


def audit(connection):
    """Recompute every retained generation and validate each materialized index."""
    parent = GENESIS
    previous = None
    last = None
    identities = {}
    for number, stored, link, op, evidence_id, repo, run, attempt, job, raw in connection.execute(
        "SELECT * FROM events ORDER BY generation"
    ):
        try:
            receipt = Receipt(**json.loads(raw))
        except (ValueError, TypeError) as error:
            raise ValueError("INVALID_RECEIPT") from error
        if not receipt.valid() or raw != canonical(asdict(receipt)):
            raise ValueError("INVALID_RECEIPT")
        fields = (receipt.operation_id, receipt.evidence_id, receipt.repository,
                  receipt.run, receipt.attempt, receipt.job)
        if fields != (op, evidence_id, repo, run, attempt, job):
            raise ValueError("INDEX_DIFFERS_FROM_RECEIPT")
        known = identities.setdefault(evidence_id, receipt.content_sha256)
        if known != receipt.content_sha256:
            raise ValueError("INCONSISTENT_CONTENT")
        expected = event_version(parent, asdict(receipt))
        if (number, stored, link) != (expected.generation, expected.sha256, parent.sha256):
            raise ValueError("BROKEN_HISTORY")
        previous, parent, last = parent, expected, receipt
    return parent, previous, last


def check_checkpoint(db, current, minimum):
    if minimum is None or current.generation < minimum.generation:
        return
    entry = db.execute("SELECT digest FROM events WHERE generation=?", (minimum.generation,)).fetchone()
    local_digest = GENESIS.sha256 if minimum.generation == 0 else entry[0] if entry else None
    if local_digest != minimum.sha256:
        raise CheckpointConflict("CHECKPOINT_NOT_IN_LEDGER_HISTORY")


def readback(path, minimum=None):
    with closing(open_ledger(path, "ro")) as db:
        db.execute("BEGIN")
        snapshot = audit(db)
        check_checkpoint(db, snapshot[0], minimum)
        return snapshot


def append(path, expected, receipt, content, provider, key, minimum, now):
    if not receipt.valid() or digest(content) != receipt.content_sha256:
        return "INVALID_RECEIPT"
    try:
        with closing(open_ledger(path)) as db:
            db.execute("BEGIN IMMEDIATE")
            current, prior, _ = audit(db)
            result, floor = observe(provider, key, minimum, now)
            if result != "OK":
                return result
            check_checkpoint(db, current, minimum)
            body = asdict(receipt)
            old = db.execute("SELECT generation, receipt FROM events WHERE operation_id=?",
                             (receipt.operation_id,)).fetchone()
            if old is not None:
                if old[1] != canonical(body):
                    return "OPERATION_ID_CONFLICT"
                if floor == current:
                    return "ALREADY_APPLIED"
                if floor == prior:
                    return "LOCAL_COMMIT_PENDING_ANCHOR" if old[0] == current.generation else "ALREADY_APPLIED"
                return "ANCHOR_LEDGER_MISMATCH"
            if floor == prior:
                return "RECONCILE_PENDING_FIRST"
            if floor != current:
                return "ANCHOR_LEDGER_MISMATCH"
            if expected != current:
                return "VERSION_CONFLICT"
            candidates = db.execute("SELECT receipt FROM events WHERE evidence_id=?", (receipt.evidence_id,))
            for (existing,) in candidates:
                data = Receipt(**json.loads(existing))
                if data.content_sha256 != receipt.content_sha256:
                    return "EVIDENCE_ID_CONFLICT"
                if (data.repository, data.run, data.attempt, data.job) == (
                    receipt.repository, receipt.run, receipt.attempt, receipt.job
                ):
                    return "DUPLICATE_PROVENANCE"
            version = event_version(current, body)
            db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                       (version.generation, version.sha256, current.sha256, receipt.operation_id,
                        receipt.evidence_id, receipt.repository, receipt.run, receipt.attempt,
                        receipt.job, canonical(body)))
            db.execute("COMMIT")
            return "LOCAL_COMMIT_PENDING_ANCHOR"
    except sqlite3.Error:
        return "STORE_UNAVAILABLE"
    except CheckpointConflict:
        return "CHECKPOINT_NOT_IN_LEDGER_HISTORY"
    except ValueError:
        return "LEDGER_INVALID"


def compare_live(path, minimum, snapshot):
    try:
        return "OK" if readback(path, minimum) == snapshot else "LEDGER_CHANGED_DURING_RECONCILE"
    except sqlite3.Error:
        return "STORE_UNAVAILABLE"
    except CheckpointConflict:
        return "CHECKPOINT_NOT_IN_LEDGER_HISTORY"
    except ValueError:
        return "LEDGER_INVALID"


def reconcile(path, approved, provider, publish, key, minimum, now):
    """Complete an already committed tail through an external compare-and-swap."""
    try:
        snapshot = readback(path)
        current, prior, tail = snapshot
    except sqlite3.Error:
        return "STORE_UNAVAILABLE"
    except ValueError:
        return "LEDGER_INVALID"
    if tail is None or tail.operation_id != approved.operation_id:
        return "OPERATION_NOT_TAIL"
    if tail != approved:
        return "APPROVED_RECEIPT_MISMATCH"
    result, floor = observe(provider, key, minimum, now)
    if result != "OK":
        return result
    result = compare_live(path, minimum, snapshot)
    if result != "OK":
        return result
    if floor == current:
        return "ALREADY_ANCHORED"
    if floor != prior:
        return "ANCHOR_LEDGER_MISMATCH"
    try:
        publish(prior, current)
    except (OSError, sqlite3.Error):
        return "ANCHOR_OUTCOME_UNKNOWN"
    result, floor = observe(provider, key, minimum, now)
    if result != "OK":
        return result
    if compare_live(path, minimum, snapshot) != "OK":
        return "POST_PUBLISH_LEDGER_UNCONFIRMED"
    return "ANCHORED" if floor == current else "ANCHOR_WRITE_CONFLICT"


class SyntheticWitness:
    """A separate SQLite file for testing protocol behavior on a single host."""

    def __init__(self, path, key, now=lambda: int(time.time())):
        self.path = path
        self.key = key
        self.now = now

    def create(self):
        with Path(self.path).open("xb"), closing(open_ledger(self.path)) as db:
            db.execute("BEGIN")
            db.execute("CREATE TABLE floor(id INTEGER PRIMARY KEY CHECK(id=1), gen INTEGER, digest TEXT)")
            db.execute("INSERT INTO floor VALUES(1, ?, ?)", (GENESIS.generation, GENESIS.sha256))
            db.execute("COMMIT")

    def fetch(self, challenge):
        with closing(open_ledger(self.path, "ro")) as db:
            row = db.execute("SELECT gen,digest FROM floor WHERE id=1").fetchone()
            if row is None:
                raise sqlite3.DatabaseError("Missing independent checkpoint")
            version = Version(*row)
        at = self.now()
        return Observation(version, DOMAIN, challenge, at, signature(self.key, version, DOMAIN, challenge, at))

    def update(self, expected, new):
        if new.generation != expected.generation + 1:
            return False
        with closing(open_ledger(self.path)) as db:
            db.execute("BEGIN IMMEDIATE")
            updated = db.execute("UPDATE floor SET gen=?, digest=? WHERE id=1 AND gen=? AND digest=?",
                                 (new.generation, new.sha256, expected.generation, expected.sha256))
            db.execute("COMMIT")
        return updated.rowcount == 1
