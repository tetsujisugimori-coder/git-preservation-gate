import json
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import journal
import ledger


def snapshot(label, mode="synthetic"):
    return journal.encode({
        "schema": "eam-operations-1",
        "mode": mode,
        "cases": [{"id": "sample", "project": "synthetic", "title": label}],
    })


class LedgerTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "ledger.sqlite"
        self.first = snapshot("初回")
        self.base = ledger.initialize(self.db, self.first)

    def candidate(self, name, raw):
        path = self.root / name
        ledger.checkout(self.db, path)
        envelope = json.loads(path.read_bytes())
        envelope["catalog"] = json.loads(raw)
        path.write_bytes(journal.encode(envelope))
        return path

    def test_reopen_restore_with_exact_bytes_and_no_replacement(self):
        candidate = self.candidate("new.json", snapshot("追記"))
        new = ledger.commit(self.db, candidate)
        self.assertEqual(ledger.inspect(self.db), new)
        self.assertEqual(ledger.commit(self.db, candidate), new)
        self.assertEqual(new[0], 2)
        target = self.root / "restored.json"
        self.assertEqual(ledger.export_snapshot(self.db, target, 1), self.base)
        self.assertEqual(target.read_bytes(), self.first)
        with self.assertRaises(FileExistsError):
            ledger.export_snapshot(self.db, target)
        self.assertEqual(target.read_bytes(), self.first)

    def test_rollback_duplicate_keys_and_mode_mismatch_are_rejected(self):
        ledger.commit(self.db, self.candidate("next.json", snapshot("次")))
        current = ledger.inspect(self.db)
        with self.assertRaises(ledger.Conflict):
            ledger.commit(self.db, self.candidate("past.json", b" \n" + self.first))
        with self.assertRaises(ledger.Conflict):
            ledger.commit(self.db, self.candidate("owner.json", snapshot("本人用", "owner")))
        invalid = self.root / "invalid.json"
        invalid.write_bytes(b'{"schema":1,"schema":2}')
        with self.assertRaises(ValueError):
            ledger.commit(self.db, invalid)
        invalid.write_bytes(snapshot("外部旧台帳"))
        with self.assertRaisesRegex(ValueError, "checkout"):
            ledger.commit(self.db, invalid)
        self.assertEqual(ledger.inspect(self.db), current)

    def test_parallel_candidates_preserve_the_conflicting_raw_bytes(self):
        sources = [self.candidate(f"{index}.json", snapshot(str(index))) for index in (1, 2)]

        def try_commit(source):
            try:
                return ledger.commit(self.db, source)
            except ledger.Conflict:
                return None

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(try_commit, sources))
        self.assertEqual(sum(result is not None for result in results), 1)
        self.assertEqual(ledger.inspect(self.db)[0], 2)
        self.assertEqual([json.loads(source.read_bytes())["catalog"]["cases"][0]["title"] for source in sources], ["1", "2"])

    def test_interrupted_transaction_keeps_the_latest_generation(self):
        raw = snapshot("中断")
        with ledger.database(self.db) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("INSERT INTO snapshots VALUES (2, ?, ?, ?)", (journal.digest(raw), journal.digest(raw), raw))
        self.assertEqual(ledger.inspect(self.db), self.base)

    def test_detects_corruption_and_missing_database(self):
        with ledger.database(self.db) as connection:
            connection.execute("UPDATE snapshots SET raw = ?", (b"corrupt",))
        with self.assertRaises(ValueError):
            ledger.inspect(self.db)
        missing = self.root / "missing.sqlite"
        with self.assertRaises(sqlite3.OperationalError):
            ledger.inspect(missing)
        self.assertFalse(missing.exists())
