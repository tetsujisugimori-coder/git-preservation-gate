"""Private evidence journal on a local SQLite volume. No remote write or acceptance decision."""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

# Share the anchored byte verifier with the central preservation gate.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "preservation"))
from readback import compare_copy, open_regular

TEXT = ("copy_id", "evidence_id", "repository", "contract", "store_id", "object_id",
        "route", "name", "policy_version", "recorded_by")
OIDS = ("head", "tree")
OBSERVATIONS = {"NOT_TESTED", "UNKNOWN", "BLOCKED", "FAIL", "OFFLINE",
                "NOT_CONNECTED", "AUTH_FAILURE", "ACCESS_DENIED"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False).encode("utf-8")


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate keys in receipt")
    return result


def decode_receipt(raw, pin):
    if digest(raw) != pin:
        raise ValueError("receipt does not match the externally held SHA-256")
    receipt = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(receipt, dict) or receipt.get("schema") != "eam-receipt-1":
        raise ValueError("expected eam-receipt-1")
    if any(not isinstance(receipt.get(key), str) or not receipt[key].strip() for key in TEXT):
        raise ValueError("receipt identity, source, and route are required")
    for key, length in [("sha256", 64), *((key, 40) for key in OIDS)]:
        value = receipt.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{%d}" % length, value):
            raise ValueError(f"invalid {key}")
    if type(receipt.get("size")) is not int or receipt["size"] < 0:
        raise ValueError("size must be a non-negative integer")
    return receipt


def connect(path, readonly=False):
    path = Path(path)
    if readonly:
        target = path.resolve().as_uri() + "?mode=ro"
        connection = sqlite3.connect(target, uri=True, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        return connection
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        pass
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA synchronous = FULL")
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS receipts (
            copy_id TEXT PRIMARY KEY, pin TEXT NOT NULL, raw BLOB NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
            seq INTEGER PRIMARY KEY, operation_id TEXT NOT NULL UNIQUE,
            copy_id TEXT NOT NULL REFERENCES receipts(copy_id), intent TEXT NOT NULL,
            outcome BLOB NOT NULL, applied INTEGER NOT NULL CHECK(applied IN (0, 1)),
            recorded_at TEXT NOT NULL, event_sha256 TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS heads (
            copy_id TEXT PRIMARY KEY REFERENCES receipts(copy_id), tail TEXT NOT NULL,
            generation INTEGER NOT NULL, event_count INTEGER NOT NULL
        );
        CREATE INDEX IF NOT EXISTS events_copy_order ON events(copy_id, seq);
    """)
    return connection


def register(db, raw, pin):
    receipt = decode_receipt(raw, pin)
    with closing(connect(db)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("INSERT OR IGNORE INTO receipts VALUES (?, ?, ?)",
                           (receipt["copy_id"], pin, raw))
        kept = connection.execute("SELECT raw FROM receipts WHERE copy_id = ?",
                                  (receipt["copy_id"],)).fetchone()
        if kept["raw"] != raw:
            raise ValueError("copy ID is already bound to a different receipt")
        connection.execute("INSERT OR IGNORE INTO heads VALUES (?, ?, 0, 0)",
                           (receipt["copy_id"], pin))
        connection.execute("COMMIT")
    return receipt["copy_id"]


def anchor(connection, copy_id):
    row = connection.execute("SELECT pin, raw FROM receipts WHERE copy_id = ?", (copy_id,)).fetchone()
    if row is None:
        raise KeyError(copy_id)
    receipt = decode_receipt(row["raw"], row["pin"])
    if receipt["copy_id"] != copy_id:
        raise ValueError("receipt identity disagrees with the journal")
    return receipt, row["pin"]


def inspect(db, copy_id):
    with closing(connect(db, readonly=True)) as connection:
        connection.execute("BEGIN")
        receipt, pin = anchor(connection, copy_id)
        head = head_record(connection, copy_id)
        rows = connection.execute("SELECT * FROM events WHERE copy_id = ? ORDER BY seq", (copy_id,))
        events = []
        tail, generation = pin, 0
        for row in rows:
            event = json.loads(row["outcome"])
            tail = fingerprint(tail, row["operation_id"], row["intent"], row["recorded_at"], event)
            generation += row["applied"]
            if tail != row["event_sha256"] or generation != event["generation"]:
                raise ValueError("verification journal chain is inconsistent")
            events.append(dict(event, operation_id=row["operation_id"], recorded_at=row["recorded_at"]))
        if (tail, generation, len(events)) != (head["tail"], head["generation"], head["event_count"]):
            raise ValueError("verification journal head is inconsistent")
    return {"receipt": receipt, "pin": pin, "events": events, "generation": generation}


def head_record(connection, copy_id):
    head = connection.execute("SELECT * FROM heads WHERE copy_id = ?", (copy_id,)).fetchone()
    if head is None:
        raise ValueError("verification journal head is missing")
    return head


def fingerprint(previous, operation_id, intent, recorded_at, event):
    return digest(encode([previous, operation_id, intent, recorded_at, event]))


def append(db, copy_id, operation_id, generation, pin, actor, session,
           store_id, object_id, route, source=None, retrieved=None, observation=None):
    fields = (copy_id, operation_id, pin, actor, session, store_id, object_id, route)
    if any(not isinstance(value, str) or not value.strip() for value in fields):
        raise ValueError("operation identity and provenance are required")
    if type(generation) is not int or generation < 0:
        raise ValueError("expected generation must be a non-negative integer")
    if observation is not None and (observation not in OBSERVATIONS or source is not None or retrieved is not None):
        raise ValueError("use a failure observation or file inputs")
    tracked = inspect(db, copy_id)
    receipt = tracked["receipt"]
    if pin != tracked["pin"]:
        raise ValueError("parent receipt fingerprint mismatch")
    if (store_id, object_id) != (receipt["store_id"], receipt["object_id"]):
        raise ValueError("retrieved target does not match the receipt")
    command = {"copy_id": copy_id, "pin": pin, "generation": generation, "actor": actor,
               "session": session, "store_id": store_id, "object_id": object_id,
               "route": route, "source": str(source), "retrieved": str(retrieved),
               "observation": observation}
    intent = digest(encode(command))
    with closing(connect(db)) as connection:
        existing = connection.execute("SELECT * FROM events WHERE operation_id = ?", (operation_id,)).fetchone()
        if existing is not None:
            return replay(existing, intent)
    result = ({"status": observation} if observation is not None else
              compare_copy(source, retrieved, receipt["size"], receipt["sha256"]))
    # IO happens outside the write transaction. The generation is checked again
    # in the same transaction that records the attempt.
    with closing(connect(db)) as connection:
        connection.execute("BEGIN IMMEDIATE")
        existing = connection.execute("SELECT * FROM events WHERE operation_id = ?", (operation_id,)).fetchone()
        if existing is not None:
            return replay(existing, intent)
        head = head_record(connection, copy_id)
        current = head["generation"]
        applied = current == generation
        outcome = {"status": result["status"] if applied else "CONFLICT",
                   "result": result, "expected_generation": generation,
                   "generation": current + int(applied), "parent_receipt_sha256": pin,
                   "actor": actor, "session": session, "route": route}
        recorded_at = datetime.now(timezone.utc).isoformat()
        tail = fingerprint(head["tail"], operation_id, intent, recorded_at, outcome)
        connection.execute("INSERT INTO events (operation_id, copy_id, intent, outcome, applied, recorded_at, event_sha256)"
                           " VALUES (?, ?, ?, ?, ?, ?, ?)",
                           (operation_id, copy_id, intent, encode(outcome), int(applied), recorded_at, tail))
        connection.execute("UPDATE heads SET tail = ?, generation = ?, event_count = ? WHERE copy_id = ?",
                           (tail, outcome["generation"], head["event_count"] + 1, copy_id))
        connection.execute("COMMIT")
    return outcome


def replay(row, intent):
    if row["intent"] != intent:
        raise ValueError("operation ID is already bound to a different request")
    return json.loads(row["outcome"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    register_parser = commands.add_parser("register")
    register_parser.add_argument("receipt", type=Path)
    register_parser.add_argument("--pin", required=True)
    show = commands.add_parser("inspect")
    show.add_argument("copy_id")
    verify = commands.add_parser("append")
    for key in ("copy_id", "operation_id", "pin", "actor", "session", "store_id", "object_id", "route"):
        verify.add_argument("--" + key.replace("_", "-"), required=True)
    verify.add_argument("--generation", type=int, required=True)
    verify.add_argument("--source", type=Path)
    verify.add_argument("--retrieved", type=Path)
    verify.add_argument("--observation", choices=sorted(OBSERVATIONS))
    args = vars(parser.parse_args())
    action, db = args.pop("action"), args.pop("db")
    try:
        if action == "register":
            with open_regular(args["receipt"]) as (stream, _):
                result = {"copy_id": register(db, stream.read(), args["pin"])}
        elif action == "inspect":
            result = inspect(db, **args)
        else:
            result = append(db, **args)
    except (KeyError, ValueError, OSError, sqlite3.Error) as error:
        parser.exit(1, f"BLOCKED: {error}\n")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result.get("status", "PASS") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
