"""Synthetic EAM ledger, using the stage 26 verification model and SQLite."""

from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eam26/model"))
from generation import Anchor, Version, evaluate


def digest(data):
    return sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def ledger_version(generation, previous, records):
    content = {"generation": generation, "previous_sha256": previous, "records": records}
    return Version(generation, digest(canonical(content)))


@dataclass(frozen=True)
class Review:
    reviewer: str
    evidence_id: str
    evidence_sha256: str
    qualification_sha256: str
    base: Version


def open_ledger(path, mode="rw"):
    uri = Path(path).resolve().as_uri() + "?mode=" + mode
    connection = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=10)
    try:
        if mode != "ro":
            connection.execute("PRAGMA synchronous=FULL")
    except BaseException:
        connection.close()
        raise
    return connection


def create_synthetic(path):
    # Exclusive creation prevents remount failures from bootstrapping a new ledger.
    with Path(path).open("xb"):
        pass
    genesis = ledger_version(0, None, [])
    with closing(open_ledger(path)) as db:
        db.executescript("""
            BEGIN;
            CREATE TABLE certificates (
                generation INTEGER PRIMARY KEY,
                sha256 TEXT NOT NULL,
                previous_sha256 TEXT
            );
            CREATE TABLE records (
                id TEXT PRIMARY KEY,
                generation INTEGER NOT NULL UNIQUE,
                evidence_sha256 TEXT NOT NULL UNIQUE,
                qualification_sha256 TEXT NOT NULL,
                reviewer TEXT NOT NULL,
                base_generation INTEGER NOT NULL,
                base_sha256 TEXT NOT NULL
            );
        """)
        db.execute("INSERT INTO certificates VALUES (?, ?, NULL)", (0, genesis.sha256))
        db.execute("COMMIT")
    return genesis


def read_state(db):
    rows = db.execute("SELECT generation, sha256, previous_sha256 FROM certificates ORDER BY generation").fetchall()
    records = db.execute("SELECT * FROM records ORDER BY generation").fetchall()
    if not rows:
        raise ValueError("Missing genesis")
    prior = None
    for generation, sha, parent in rows:
        if parent != prior:
            raise ValueError("Broken certificate chain")
        prior = sha
    generation, sha, parent = rows[-1]
    if len(rows) != generation + 1 or len(records) != generation:
        raise ValueError("Missing ledger generation or record")
    for index, rec in enumerate(records, start=1):
        expected_parent = rows[index - 1]
        if (rows[index][0], rec[1], rec[5], rec[6]) != (index, index, index - 1, expected_parent[1]):
            raise ValueError("Ledger record does not match certificate chain")
    version = ledger_version(generation, parent, records)
    certificate = Version(generation, sha)
    if version != certificate:
        raise ValueError("Ledger bytes disagree with certificate")
    return version, certificate, records


def readback(path):
    with closing(open_ledger(path, "ro")) as db:
        db.execute("BEGIN")
        return read_state(db)


def valid_anchor(anchor):
    if not isinstance(anchor, Anchor) or not isinstance(anchor.version, Version):
        return False
    return (
        type(anchor.trust_verified) is bool
        and isinstance(anchor.domain, str) and bool(anchor.domain.strip())
        and type(anchor.version.generation) is int and anchor.version.generation >= 0
        and isinstance(anchor.version.sha256, str)
        and re.fullmatch(r"[0-9a-f]{64}", anchor.version.sha256) is not None
    )


def commit(path, review, evidence, qualification, observe_anchors, *, after_write=None):
    """Apply a reviewed synthetic record only when evidence, base and external freshness agree."""
    if not review.reviewer.strip() or not review.evidence_id.strip():
        return "INVALID_RECEIPT"
    if digest(evidence) != review.evidence_sha256 or digest(qualification) != review.qualification_sha256:
        return "REVIEW_INPUT_CHANGED"
    try:
        with closing(open_ledger(path)) as db:
            db.execute("BEGIN IMMEDIATE")
            current, certificate, records = read_state(db)
            try:
                anchors = list(observe_anchors())
            except (OSError, TypeError):
                return "NO_TRUSTED_INDEPENDENT_ANCHOR"
            if any(not valid_anchor(anchor) for anchor in anchors):
                return "NO_TRUSTED_INDEPENDENT_ANCHOR"
            disposition, reason = evaluate(current, certificate, anchors, "synthetic-ledger")
            if disposition != "PASS":
                return reason
            for record in records:
                if record[0] == review.evidence_id or record[2] == review.evidence_sha256:
                    return "DUPLICATE"
            if review.base != current:
                return "VERSION_CONFLICT"
            row = (review.evidence_id, current.generation + 1, review.evidence_sha256,
                   review.qualification_sha256, review.reviewer, current.generation, current.sha256)
            updated = ledger_version(row[1], current.sha256, [*records, row])
            db.execute("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?, ?)", row)
            db.execute("INSERT INTO certificates VALUES (?, ?, ?)", (updated.generation, updated.sha256, current.sha256))
            if after_write is not None:
                after_write()
            db.execute("COMMIT")
            return "COMMITTED"
    except sqlite3.Error:
        return "STORE_UNAVAILABLE"
    except ValueError:
        return "LEDGER_INVALID"
