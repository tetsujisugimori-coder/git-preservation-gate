"""Isolated Stage 29 regression and failure contrasts."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from durable_ledger import (
    GENESIS, Receipt, SyntheticWitness, Version, append, canonical, create_ledger,
    digest, event_version, observe, readback, reconcile,
)


KEY = b"stage29 synthetic test secret"
FIXED_TIME = 1765886400


def clock():
    return FIXED_TIME


def make_record(index, content=None, evidence_id=None):
    content = content if content is not None else f"synthetic payload {index}".encode()
    return Receipt(f"operation-{index}", evidence_id or f"evidence-{index}",
                   digest(content), "sample/repo", 1000 + index, 1, 1, "synthetic reviewer"), content


def child(root):
    fixture = SyntheticWitness(root / "witness.db", KEY, clock)
    receipt, content = make_record(1)
    outcome = append(root / "ledger.db", GENESIS, receipt, content, fixture.fetch, KEY, GENESIS, clock)
    os._exit(91 if outcome == "LOCAL_COMMIT_PENDING_ANCHOR" else 92)


class DurableTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="eam29-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "ledger.db"
        self.witness = SyntheticWitness(self.root / "witness.db", KEY, clock)
        self.witness.create()
        create_ledger(self.db)

    def add(self, receipt, content, expected=GENESIS, minimum=GENESIS):
        return append(self.db, expected, receipt, content, self.witness.fetch, KEY, minimum, clock)

    def finish(self, approved, minimum=GENESIS, publish=None):
        return reconcile(self.db, approved, self.witness.fetch, publish or self.witness.update, KEY, minimum, clock)

    def append_and_finish(self, index, parent=GENESIS):
        r, body = make_record(index)
        self.assertEqual(self.add(r, body, parent, parent), "LOCAL_COMMIT_PENDING_ANCHOR")
        self.assertEqual(self.finish(r, parent), "ANCHORED")
        return readback(self.db)[0]

    def test_01_process_exit_after_db_before_witness_and_retry(self):
        run = subprocess.run([sys.executable, "-B", __file__, "--child", str(self.root)], timeout=20)
        self.assertEqual(run.returncode, 91)
        r, body = make_record(1)
        self.assertEqual(self.witness.fetch("before").version, GENESIS)
        self.assertEqual(readback(self.db)[0].generation, 1)
        self.assertEqual(self.add(r, body), "LOCAL_COMMIT_PENDING_ANCHOR")
        r2, body2 = make_record(2)
        self.assertEqual(self.add(r2, body2), "RECONCILE_PENDING_FIRST")
        self.assertEqual(self.finish(r), "ANCHORED")
        self.assertEqual(self.finish(r), "ALREADY_ANCHORED")
        self.assertEqual(self.add(r, body), "ALREADY_APPLIED")
        self.assertEqual(readback(self.db)[0].generation, 1)

    def test_02_witness_write_commits_then_response_lost(self):
        r, body = make_record(1)
        self.assertEqual(self.add(r, body), "LOCAL_COMMIT_PENDING_ANCHOR")

        def lose_response(old, new):
            self.witness.update(old, new)
            raise OSError("simulated lost response")

        self.assertEqual(self.finish(r, publish=lose_response), "ANCHOR_OUTCOME_UNKNOWN")
        self.assertEqual(self.finish(r), "ALREADY_ANCHORED")
        self.assertEqual(readback(self.db)[0].generation, 1)

    def test_03_challenge_key_and_expiry(self):
        replay = self.witness.fetch("old-query")
        self.assertEqual(observe(lambda _: replay, KEY, GENESIS, clock)[0], "ANCHOR_STALE_OR_INVALID")
        self.assertEqual(observe(self.witness.fetch, b"bad key", GENESIS, clock)[0], "ANCHOR_INVALID")
        self.assertEqual(observe(self.witness.fetch, KEY, GENESIS, lambda: FIXED_TIME+31)[0],
                         "ANCHOR_STALE_OR_INVALID")
        self.assertEqual(observe(lambda _: None, KEY, GENESIS, clock)[0], "ANCHOR_INVALID")
        self.assertEqual(readback(self.db)[0], GENESIS)

    def test_04_offline_held(self):
        self.witness.path.rename(self.root / "away.db")
        r, body = make_record(1)
        self.assertEqual(self.add(r, body), "ANCHOR_UNAVAILABLE")
        self.assertEqual(readback(self.db)[0], GENESIS)
        self.assertFalse(self.witness.path.exists())

    def test_05_both_rolled_back_and_retained_checkpoint(self):
        for p in (self.witness.path, self.db):
            shutil.copyfile(p, p.with_suffix(".backup"))
        retained = self.append_and_finish(1)
        for p in (self.witness.path, self.db):
            shutil.copyfile(p.with_suffix(".backup"), p)
        r, body = make_record(3)
        self.assertEqual(self.add(r, body, minimum=retained), "ANCHOR_ROLLBACK")
        self.assertEqual(self.add(r, body, minimum=None), "NO_RETAINED_CHECKPOINT")
        self.assertEqual(readback(self.db)[0], GENESIS)

    def test_06_ledger_rollback_only(self):
        backup = self.root / "old.db"
        shutil.copyfile(self.db, backup)
        self.append_and_finish(1)
        shutil.copyfile(backup, self.db)
        r, body = make_record(2)
        self.assertEqual(self.add(r, body), "ANCHOR_LEDGER_MISMATCH")
        self.assertEqual(readback(self.db)[0], GENESIS)

    def test_07_forged_old_certificate_with_recomputed_tail(self):
        g1 = self.append_and_finish(1)
        self.append_and_finish(2, g1)
        forged = "d" * 64
        with closing(sqlite3.connect(self.db, isolation_level=None)) as db:
            r2, _ = make_record(2)
            tail = event_version(Version(1, forged), vars(r2))
            db.execute("UPDATE events SET digest=? WHERE generation=1", (forged,))
            db.execute("UPDATE events SET parent=?, digest=? WHERE generation=2", (forged, tail.sha256))
        with self.assertRaisesRegex(ValueError, "BROKEN_HISTORY"):
            readback(self.db)

    def test_08_run_provenance_separate_from_bytes(self):
        r1, body = make_record(1)
        g1 = self.append_and_finish(1)
        r2, same = make_record(2, body, evidence_id=r1.evidence_id)
        self.assertEqual(self.add(r2, same, g1, g1), "LOCAL_COMMIT_PENDING_ANCHOR")
        self.assertEqual(self.finish(r2, g1), "ANCHORED")
        g2, _, last = readback(self.db)
        self.assertEqual((g2.generation, last.run, last.content_sha256), (2, 1002, r1.content_sha256))
        bad, changed = make_record(3, evidence_id=r1.evidence_id)
        self.assertEqual(self.add(bad, changed, g2, g2), "EVIDENCE_ID_CONFLICT")
        again = replace(r2, operation_id="fresh")
        self.assertEqual(self.add(again, same, g2, g2), "DUPLICATE_PROVENANCE")

    def test_09_operation_conflict_and_old_retry_while_another_pending(self):
        r, body = make_record(1)
        g1 = self.append_and_finish(1)
        self.assertEqual(self.add(replace(r, reviewer="other"), body, g1, g1), "OPERATION_ID_CONFLICT")
        r2, body2 = make_record(2)
        self.assertEqual(self.add(r2, body2, g1, g1), "LOCAL_COMMIT_PENDING_ANCHOR")
        self.assertEqual(self.add(r, body, g1, g1), "ALREADY_APPLIED")
        self.assertEqual(self.finish(r, g1), "OPERATION_NOT_TAIL")

    def test_10_same_generation_conflict_at_witness(self):
        other = Version(0, "a" * 64)
        self.assertEqual(observe(self.witness.fetch, KEY, other, clock)[0], "ANCHOR_CONFLICT")
        self.assertEqual(readback(self.db)[0], GENESIS)

    def test_11_modified_mac_and_concurrent_publisher_reply(self):
        def forged(challenge):
            genuine = self.witness.fetch(challenge)
            return replace(genuine, tag="0" * 64)

        self.assertEqual(observe(forged, KEY, GENESIS, clock)[0], "ANCHOR_INVALID")
        r, body = make_record(1)
        self.add(r, body)
        self.assertEqual(self.finish(r, publish=lambda *_: False), "ANCHOR_WRITE_CONFLICT")

    def test_12_resume_requires_exact_approved_receipt(self):
        r, body = make_record(1)
        self.assertEqual(self.add(r, body), "LOCAL_COMMIT_PENDING_ANCHOR")
        forged = replace(r, reviewer="other")
        forged_version = event_version(GENESIS, vars(forged))
        with closing(sqlite3.connect(self.db, isolation_level=None)) as db:
            db.execute("UPDATE events SET digest=?, receipt=? WHERE generation=1",
                       (forged_version.sha256, canonical(vars(forged))))
        self.assertEqual(self.finish(r), "APPROVED_RECEIPT_MISMATCH")
        self.assertEqual(self.witness.fetch("check").version, GENESIS)


    def test_13_authentic_competing_history_extends_past_retained_checkpoint(self):
        branch_a_1 = self.append_and_finish(1)
        self.db = self.root / "branch-b.db"
        self.witness = SyntheticWitness(self.root / "branch-b-witness.db", KEY, clock)
        create_ledger(self.db)
        self.witness.create()
        branch_b_1 = self.append_and_finish(2)
        branch_b_2 = self.append_and_finish(3, branch_b_1)
        next_receipt, content = make_record(4)
        last_receipt, _ = make_record(3)
        self.assertEqual(self.add(next_receipt, content, branch_b_2, branch_a_1),
                         "CHECKPOINT_NOT_IN_LEDGER_HISTORY")
        self.assertEqual(self.finish(last_receipt, branch_a_1),
                         "CHECKPOINT_NOT_IN_LEDGER_HISTORY")
        self.assertEqual(readback(self.db)[0], branch_b_2)

    def test_14_restore_between_initial_readback_and_publish_stops(self):
        backup = self.root / "initial.db"
        shutil.copyfile(self.db, backup)
        receipt, content = make_record(1)
        self.assertEqual(self.add(receipt, content), "LOCAL_COMMIT_PENDING_ANCHOR")

        def fetch_after_restore(challenge):
            shutil.copyfile(backup, self.db)
            return self.witness.fetch(challenge)

        def must_not_publish(*_):
            self.fail("Stale local ledger was published")

        result = reconcile(self.db, receipt, fetch_after_restore, must_not_publish, KEY, GENESIS, clock)
        self.assertEqual(result, "LEDGER_CHANGED_DURING_RECONCILE")
        self.assertEqual(self.witness.fetch("check").version, GENESIS)

    def test_15_restore_after_publish_reports_unconfirmed_local_state(self):
        backup = self.root / "initial.db"
        shutil.copyfile(self.db, backup)
        receipt, content = make_record(1)
        self.assertEqual(self.add(receipt, content), "LOCAL_COMMIT_PENDING_ANCHOR")

        def publish_then_restore(old, new):
            self.assertTrue(self.witness.update(old, new))
            shutil.copyfile(backup, self.db)

        self.assertEqual(self.finish(receipt, publish=publish_then_restore), "POST_PUBLISH_LEDGER_UNCONFIRMED")
        self.assertEqual(self.witness.fetch("check").version.generation, 1)
        self.assertEqual(readback(self.db)[0], GENESIS)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--child":
        child(Path(sys.argv[2]))
    else:
        unittest.main()
