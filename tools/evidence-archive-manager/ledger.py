"""Keep immutable generations of an EAM operations ledger in a local SQLite file."""
import argparse
import contextlib
import json
import os
import sqlite3
from datetime import date
from pathlib import Path

import journal
import operations


class Conflict(ValueError):
    """A candidate was checked against a different active snapshot."""


def load_snapshot(raw):
    data = json.loads(raw, object_pairs_hook=journal.unique_object)
    if not isinstance(data, dict):
        raise ValueError("台帳JSONはオブジェクトである必要があります")
    view = operations.make_view(data, date.today())
    if view["mode"] == "synthetic":
        operations.verify_public_view(data)
    return data


@contextlib.contextmanager
def database(path, create=False):
    if create:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    connect_uri = Path(path).resolve().as_uri()
    with contextlib.closing(sqlite3.connect(connect_uri + "?mode=rw", uri=True, isolation_level=None)) as db:
        db.execute("PRAGMA synchronous = FULL")
        if create:
            db.execute("""
                CREATE TABLE snapshots (
                    generation INTEGER PRIMARY KEY,
                    sha256 TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL UNIQUE,
                    raw BLOB NOT NULL
                )
            """)
        yield db


def latest(db):
    row = db.execute("SELECT generation, sha256, raw FROM snapshots ORDER BY generation DESC LIMIT 1").fetchone()
    if not row or journal.digest(row[2]) != row[1]:
        raise ValueError("最新世代の検査に失敗しました")
    return row


def initialize(path, raw):
    canonical = journal.digest(journal.encode(load_snapshot(raw)))
    with database(path, create=True) as db:
        db.execute("INSERT INTO snapshots VALUES (1, ?, ?, ?)", (journal.digest(raw), canonical, raw))
        return latest(db)[:2]


def inspect(path):
    with database(path) as db:
        return latest(db)[:2]


def checkout(path, target):
    """Write the current catalog as a candidate explicitly anchored to its base."""
    with database(path) as db:
        generation, sha256, raw = latest(db)
    candidate = {
        "schema": "eam-ledger-candidate-1",
        "base_generation": generation,
        "base_sha256": sha256,
        "catalog": load_snapshot(raw),
    }
    with target.open("xb") as output:
        output.write(journal.encode(candidate))
    return generation, sha256


def commit(path, source):
    """Append an anchored candidate atomically and preserve its file on conflict."""
    candidate_bytes = source.read_bytes()
    envelope = json.loads(candidate_bytes, object_pairs_hook=journal.unique_object)
    if not isinstance(envelope, dict) or envelope.get("schema") != "eam-ledger-candidate-1":
        raise ValueError("作業候補はcheckoutで作成してください。旧台帳は別DBに復元できます")
    raw = journal.encode(envelope.get("catalog"))
    candidate = load_snapshot(raw)
    digest = journal.digest(raw)
    expected = envelope.get("base_generation"), envelope.get("base_sha256")
    with database(path) as db:
        db.execute("BEGIN IMMEDIATE")
        generation, current_sha256, current_raw = latest(db)
        current = load_snapshot(current_raw)
        if expected != (generation, current_sha256):
            if expected == (generation - 1, base_pin(db, generation - 1)) and candidate == current:
                return generation, current_sha256
            raise Conflict("確認後に台帳が変更されました。候補ファイルを保持しています")
        if candidate == current:
            return generation, current_sha256
        if db.execute("SELECT 1 FROM snapshots WHERE content_sha256 = ?", (digest,)).fetchone():
            raise Conflict("過去世代と同じ候補です。別台帳へ復元してください")
        if current["mode"] != candidate["mode"]:
            raise Conflict("本人用と合成データを異なる台帳として扱ってください")
        if source.read_bytes() != candidate_bytes:
            raise Conflict("照合後に候補ファイルが変更されました")
        db.execute("INSERT INTO snapshots VALUES (?, ?, ?, ?)", (generation + 1, digest, digest, raw))
        db.execute("COMMIT")
    return generation + 1, digest


def base_pin(db, generation):
    row = db.execute("SELECT sha256 FROM snapshots WHERE generation = ?", (generation,)).fetchone()
    return row[0] if row else None


def export_snapshot(path, target, generation=None):
    """Recover to a new file and verify a read back of the resulting bytes."""
    with database(path) as db:
        if generation is None:
            generation, digest, raw = latest(db)
        else:
            row = db.execute("SELECT sha256, raw FROM snapshots WHERE generation = ?", (generation,)).fetchone()
            if not row:
                raise ValueError("指定の世代が存在しません")
            digest, raw = row
    if journal.digest(raw) != digest:
        raise ValueError("復元元のSHA-256が一致しません")
    with target.open("xb") as output:
        output.write(raw)
        output.flush()
        os.fsync(output.fileno())
    if target.read_bytes() != raw:
        raise OSError("復元ファイルを元のバイト列に照合できません")
    return generation, digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    initialize_parser = commands.add_parser("initialize")
    initialize_parser.add_argument("source", type=Path)
    commands.add_parser("inspect")
    checkout_parser = commands.add_parser("checkout")
    checkout_parser.add_argument("target", type=Path)
    commit_parser = commands.add_parser("commit")
    commit_parser.add_argument("candidate", type=Path)
    export_parser = commands.add_parser("export")
    export_parser.add_argument("target", type=Path)
    export_parser.add_argument("--generation", type=int)
    args = parser.parse_args()
    try:
        if args.action == "initialize":
            result = initialize(args.db, args.source.read_bytes())
        elif args.action == "inspect":
            result = inspect(args.db)
        elif args.action == "checkout":
            result = checkout(args.db, args.target)
        elif args.action == "commit":
            result = commit(args.db, args.candidate)
        else:
            result = export_snapshot(args.db, args.target, args.generation)
        print(json.dumps({"generation": result[0], "sha256": result[1]}))
    except (ValueError, OSError, sqlite3.Error) as error:
        parser.exit(2, f"{type(error).__name__}: {error}\n")


if __name__ == "__main__":
    main()
