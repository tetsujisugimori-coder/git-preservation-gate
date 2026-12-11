import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import catalog
import journal


class JournalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = self.root / "journal.sqlite"
        self.source = self.root / "source"
        self.retrieved = self.root / "download"
        for path in (self.source, self.retrieved):
            path.write_bytes(b"fixture")
        self.receipt = dict(schema="eam-receipt-1", copy_id="a", evidence_id="E-001",
                            repository="example/project", contract="fixture-v1", store_id="space",
                            object_id="fixture-a", route="synthetic save", name="test.zip",
                            policy_version="0.5.0", recorded_by="fixture saver", head="a" * 40,
                            tree="b" * 40, size=7, sha256=journal.digest(b"fixture"))
        self.raw = journal.encode(self.receipt)
        self.pin = journal.digest(self.raw)
        journal.register(self.db, self.raw, self.pin)

    def append(self, operation_id="op", generation=0, **overrides):
        args = dict(copy_id="a", operation_id=operation_id, generation=generation, pin=self.pin,
                    actor="fixture verifier", session="fixture session", store_id="space",
                    object_id="fixture-a", route="synthetic direct")
        return journal.append(self.db, **(args | overrides))

    def test_concurrent_writes_record_stale_attempt_and_retry(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            calls = [pool.submit(self.append, f"op{i}", source=self.source, retrieved=self.retrieved)
                     for i in range(2)]
            results = [future.result() for future in calls]
        self.assertCountEqual([r["status"] for r in results], ["PASS", "CONFLICT"])
        self.assertEqual(self.append("op0", source=self.source, retrieved=self.retrieved), results[0])
        self.assertEqual(journal.inspect(self.db, "a")["generation"], 1)
        self.assertEqual(self.append("retry", 1, source=self.source, retrieved=self.retrieved)["status"], "PASS")
        self.assertEqual(len(journal.inspect(self.db, "a")["events"]), 3)

    def test_same_operation_changed_intent_and_wrong_target(self):
        self.append(observation="BLOCKED")
        with self.assertRaisesRegex(ValueError, "different request"):
            self.append(observation="AUTH_FAILURE")
        with self.assertRaisesRegex(ValueError, "does not match"):
            self.append("wrong", 1, observation="BLOCKED", object_id="other")
        self.assertEqual(len(journal.inspect(self.db, "a")["events"]), 1)

    def test_collision_pin_and_inconsistent_json(self):
        self.assertEqual(journal.register(self.db, self.raw, self.pin), "a")
        with self.assertRaisesRegex(ValueError, "externally held"):
            journal.register(self.db, self.raw, "c" * 64)
        updated = journal.encode(self.receipt | {"tree": "d" * 40})
        with self.assertRaisesRegex(ValueError, "different receipt"):
            journal.register(self.db, updated, journal.digest(updated))
        repeated = b'{"schema":0,' + self.raw[1:]
        with self.assertRaisesRegex(ValueError, "duplicate keys"):
            journal.register(self.db, repeated, journal.digest(repeated))
        self.assertEqual(journal.inspect(self.db, "a")["pin"], self.pin)

    def test_partial_same_file_and_unavailable_never_pass(self):
        self.retrieved.write_bytes(b"fixtur")
        self.assertEqual(self.append(source=self.source, retrieved=self.retrieved)["status"], "FAIL")
        self.assertEqual(self.append("same", 1, source=self.source, retrieved=self.source)["status"], "NOT_TESTED")
        self.assertEqual(self.append("missing", 2, source=self.source, retrieved=self.root/"no")["status"], "UNKNOWN")
        self.assertEqual(self.append("auth", 3, observation="AUTH_FAILURE")["status"], "AUTH_FAILURE")

    def test_transaction_rollback_and_reattempt(self):
        connection = journal.connect(self.db)
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("UPDATE receipts SET raw = ? WHERE copy_id = 'a'", (b"",))
        connection.close()
        self.assertEqual(self.append(observation="OFFLINE")["status"], "OFFLINE")
        # When the parent actually disappears, refuse further attempts.
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("UPDATE receipts SET raw = ? WHERE copy_id = 'a'", (b"",))
        with self.assertRaisesRegex(ValueError, "externally held"):
            self.append("new", 1, observation="BLOCKED")

    def test_partial_event_loss_is_detected(self):
        self.append("op", 0, observation="OFFLINE")
        self.append("next", 1, observation="BLOCKED")
        with closing(sqlite3.connect(self.db)) as connection, connection:
            connection.execute("DELETE FROM events WHERE operation_id = 'next'")
        with self.assertRaisesRegex(ValueError, "head is inconsistent"):
            journal.inspect(self.db, "a")
        with self.assertRaisesRegex(ValueError, "head is inconsistent"):
            self.append("third", 2, observation="UNKNOWN")

    def test_backup_and_restore_detects_earlier_generation_against_external_checkpoint(self):
        self.append("first", 0, observation="OFFLINE")
        snapshot = self.root / "earlier.sqlite"
        with closing(sqlite3.connect(self.db)) as live, closing(sqlite3.connect(snapshot)) as saved:
            live.backup(saved)
        self.append("second", 1, observation="BLOCKED")
        current = journal.inspect(self.db, "a")
        earlier = journal.inspect(snapshot, "a")
        self.assertEqual(earlier["generation"], 1)
        self.assertEqual(earlier["events"], current["events"][:1])
        self.assertLess(earlier["generation"], current["generation"])
        # Without the separately held current value, this valid backup is indistinguishable from a live old database.

    def test_dashboard_renders_only_matching_journal(self):
        self.append(source=self.source, retrieved=self.retrieved)
        fixture = json.loads(Path(__file__).with_name("example.catalog.json").read_text(encoding="utf-8"))
        self.assertIn("台帳と受領票が不一致", catalog.render(fixture, journal_path=self.db))
        fixture["copies"] = [fixture["copies"][0]]
        fixture["migrations"] = []
        copy = fixture["copies"][0]
        copy.update(size=7, sha256=self.receipt["sha256"], head="a" * 40, tree="b" * 40)
        self.assertNotIn("fixture verifier", catalog.render(fixture, journal_path=self.db))
        copy.update(repository=self.receipt["repository"], contract=self.receipt["contract"])
        self.assertIn("fixture verifier", catalog.render(fixture, journal_path=self.db))
        copy["retrieval"] = "UNKNOWN"
        page = catalog.render(fixture, journal_path=self.db)
        self.assertIn("バイト照合PASS・直接取得未確認", page)
        self.assertNotIn('data-verified="yes"', page)
        copy["retrieval"] = "MISSING"
        page = catalog.render(fixture, journal_path=self.db)
        self.assertIn("欠損の報告あり", page)
        self.assertNotIn('data-verified="yes"', page)
        copy["retrieval"] = "RETRIEVED"
        self.append("later-failure", 1, observation="FAIL")
        failed_page = catalog.render(fixture, journal_path=self.db)
        self.assertIn("最終照合 FAIL", failed_page)
        self.assertIn('data-verified="no"', failed_page)
        self.assertNotIn('data-verified="yes"', failed_page)
        for key in ("repository", "contract"):
            with self.subTest(key=key):
                copy[key] = "another case"
                rendered = catalog.render(fixture, journal_path=self.db)
                self.assertIn("台帳と受領票が不一致", rendered)
                self.assertNotIn("fixture verifier", rendered)
                copy[key] = self.receipt[key]


if __name__ == "__main__":
    unittest.main()
