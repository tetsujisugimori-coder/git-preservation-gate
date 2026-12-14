from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import tempfile
from threading import Barrier
import unittest

from generation import Anchor, Version, evaluate
from ledger import Candidate, Ledger, LedgerState, digest
from reservations import ReservationBook


class GenerationTests(unittest.TestCase):
    def setUp(self):
        self.old = Version(5, digest(b"ledger 5"))
        self.latest = Version(6, digest(b"ledger 6"))
        self.cloud = Anchor(self.latest, "cloud", True)
        self.offline = Anchor(self.latest, "offline-disk", True)

    def test_01_agreement(self):
        self.assertEqual(evaluate(self.latest, self.latest, [self.cloud], "pc")[0], "PASS")

    def test_02_lost_ledger_with_anchored_copy(self):
        self.assertEqual(
            evaluate(None, self.latest, [self.cloud], "pc", backup=self.latest),
            ("HOLD", "RESTORE_CANDIDATE_MATCHES_ANCHOR"),
        )

    def test_03_lost_certificate(self):
        self.assertEqual(
            evaluate(self.latest, None, [self.cloud], "pc"),
            ("HOLD", "CERTIFICATE_MISSING_OR_MISMATCHED"),
        )

    def test_04_ledger_and_certificate_rollback(self):
        self.assertEqual(
            evaluate(self.old, self.old, [self.cloud], "pc"),
            ("HOLD", "ROLLBACK_DETECTED"),
        )

    def test_05_cloud_rollback_with_offline_witness(self):
        old_cloud = Anchor(self.old, "cloud", True)
        self.assertEqual(
            evaluate(self.old, self.old, [old_cloud, self.offline], "pc"),
            ("HOLD", "ROLLBACK_DETECTED"),
        )

    def test_06_physical_storage_lost_but_cloud_survives(self):
        self.assertEqual(
            evaluate(None, None, [self.cloud], "pc", backup=self.latest),
            ("HOLD", "RESTORE_CANDIDATE_MATCHES_ANCHOR"),
        )

    def test_07_same_domain_anchors_do_not_count(self):
        archive = Anchor(self.latest, "galleria", True)
        vault = Anchor(self.latest, "galleria", True)
        self.assertEqual(
            evaluate(self.latest, self.latest, [archive, vault], "galleria"),
            ("UNKNOWN", "NO_TRUSTED_INDEPENDENT_ANCHOR"),
        )

    def test_08_different_generation_anchors_pick_highest(self):
        old_cloud = Anchor(self.old, "cloud", True)
        self.assertEqual(
            evaluate(self.latest, self.latest, [old_cloud, self.offline], "pc")[0], "PASS"
        )

    def test_09_same_generation_different_anchor_digest(self):
        different = Anchor(Version(6, digest(b"conflict")), "drive", True)
        self.assertEqual(
            evaluate(self.latest, self.latest, [self.offline, different], "pc"),
            ("HOLD", "ANCHOR_DIGEST_CONFLICT"),
        )

    def test_10_broken_anchor_authentication(self):
        self.assertEqual(
            evaluate(self.latest, self.latest, [replace(self.cloud, trust_verified=False)], "pc"),
            ("UNKNOWN", "NO_TRUSTED_INDEPENDENT_ANCHOR"),
        )

    def test_11_all_sources_rolled_back_without_trusted_external_anchor(self):
        rolled_back = Anchor(self.old, "cloud", False)
        self.assertEqual(
            evaluate(self.old, self.old, [rolled_back], "pc"),
            ("UNKNOWN", "NO_TRUSTED_INDEPENDENT_ANCHOR"),
        )

    def test_12_cannot_prove_latest_recovery_candidate(self):
        self.assertEqual(
            evaluate(None, None, [], "pc", backup=self.latest),
            ("UNKNOWN", "NO_TRUSTED_INDEPENDENT_ANCHOR"),
        )

    def test_13_same_generation_ledger_digest_mismatch(self):
        altered = Version(6, digest(b"altered"))
        self.assertEqual(
            evaluate(altered, altered, [self.cloud], "pc"),
            ("FAIL", "LEDGER_DIGEST_MISMATCH"),
        )

    def test_14_newer_ledger_requires_new_anchor(self):
        old_cloud = Anchor(self.old, "cloud", True)
        self.assertEqual(
            evaluate(self.latest, self.latest, [old_cloud], "pc"),
            ("UNKNOWN", "CURRENT_AHEAD_OF_INDEPENDENT_ANCHOR"),
        )

    def test_15_backup_digest_or_generation_does_not_match(self):
        self.assertEqual(
            evaluate(None, None, [self.cloud], "pc", backup=self.old),
            ("HOLD", "NO_VERIFIED_RESTORE_COPY"),
        )


class ReservationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.book = ReservationBook(Path(self.temporary.name) / "isolated.sqlite")
        self.book.initialize()
        with self.book.transaction() as db:
            db.execute("INSERT INTO account VALUES ('drive',1000,300,50,0)")
            db.execute("INSERT INTO account VALUES ('other',500,0,50,0)")
            db.execute("INSERT INTO destination VALUES ('folder-a','drive',100)")
            db.execute("INSERT INTO destination VALUES ('folder-b','drive',100)")
            db.execute("INSERT INTO destination VALUES ('folder-c','other',100)")

    def test_01_reserve_confirm_and_readback(self):
        self.assertEqual(self.book.reserve("a", "folder-a", 100, 25, 10), "RESERVED")
        self.assertEqual(self.book.finalize("a", 11, actual=88), "CONFIRMED")
        with self.book.transaction() as db:
            self.assertEqual(db.execute("SELECT saved FROM account WHERE id='drive'").fetchone(), (88,))
            self.assertEqual(
                db.execute("SELECT state, actual FROM reservation WHERE request_id='a'").fetchone(),
                ("confirmed", 88),
            )

    def test_02_same_request_cannot_double_reserve_through_another_folder(self):
        self.assertEqual(self.book.reserve("a", "folder-a", 100, 25, 10), "RESERVED")
        self.assertEqual(self.book.reserve("a", "folder-b", 100, 25, 10), "DUPLICATE_REQUEST")

    def test_03_expired_reservation_releases_bytes(self):
        self.assertEqual(self.book.reserve("a", "folder-a", 500, 15, 10), "RESERVED_WITH_WARNING")
        self.assertEqual(self.book.reserve("b", "folder-b", 550, 25, 15), "RESERVED_WITH_WARNING")
        self.assertEqual(self.book.finalize("a", 15, actual=350), "EXPIRED")

    def test_04_concurrent_reservations_share_atomic_account_budget(self):
        barrier = Barrier(2)

        def reserve(request_id, destination):
            barrier.wait(timeout=5)
            return self.book.reserve(request_id, destination, 450, 25, 10, checked=True)

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(reserve, "a", "folder-a")
            second = pool.submit(reserve, "b", "folder-b")
            results = [first.result(), second.result()]
        self.assertCountEqual(results, ["RESERVED", "INSUFFICIENT_SPACE"])

    def test_05_larger_actual_size_cannot_confirm(self):
        self.book.reserve("a", "folder-a", 100, 25, 10)
        self.assertEqual(self.book.finalize("a", 11, actual=101), "ACTUAL_EXCEEDS_RESERVATION")
        with self.book.transaction() as db:
            self.assertEqual(
                db.execute("SELECT state, actual FROM reservation WHERE request_id='a'").fetchone(),
                ("reserved", None),
            )

    def test_06_failure_releases_bytes_and_preserves_history(self):
        self.book.reserve("a", "folder-a", 600, 25, 10, checked=True)
        self.assertEqual(self.book.finalize("a", 11, disposition="failed"), "FAILED")
        self.assertEqual(self.book.reserve("b", "folder-a", 600, 25, 11, checked=True), "RESERVED_WITH_WARNING")
        self.assertEqual(self.book.finalize("a", 12, actual=500), "FAILED")

    def test_07_stale_capacity_blocks_reserve_and_confirm(self):
        self.book.reserve("a", "folder-a", 100, 80, 10)
        self.assertEqual(self.book.reserve("b", "folder-b", 100, 80, 50), "CAPACITY_STALE")
        self.assertEqual(self.book.finalize("a", 50, actual=50), "CAPACITY_STALE")

    def test_08_qualification_expiry_blocks_reserve_and_confirm(self):
        with self.book.transaction() as db:
            db.execute("UPDATE destination SET qualified_until=15 WHERE id='folder-a'")
        self.book.reserve("a", "folder-a", 100, 80, 10)
        self.assertEqual(
            self.book.reserve("b", "folder-a", 100, 80, 15), "DESTINATION_QUALIFICATION_EXPIRED"
        )
        self.assertEqual(self.book.finalize("a", 15, actual=50), "DESTINATION_QUALIFICATION_EXPIRED")

    def test_09_unknown_capacity_blocks_reservation(self):
        self.assertEqual(self.book.reserve("a", "unconfigured", 100, 25, 10), "CAPACITY_UNKNOWN")

    def test_10_warning_boundary_is_inclusive_at_80_percent(self):
        self.assertEqual(self.book.reserve("a", "folder-a", 499, 25, 10), "RESERVED")
        self.assertEqual(self.book.reserve("b", "folder-b", 1, 25, 10), "RESERVED_WITH_WARNING")

    def test_11_individual_check_boundary_is_inclusive_at_90_percent(self):
        self.assertEqual(
            self.book.reserve("a", "folder-a", 600, 25, 10), "INDIVIDUAL_CHECK_REQUIRED"
        )
        self.assertEqual(
            self.book.reserve("a", "folder-a", 600, 25, 10, checked=True), "RESERVED_WITH_WARNING"
        )
        self.assertEqual(self.book.finalize("a", 11, actual=600), "INDIVIDUAL_CHECK_REQUIRED")
        self.assertEqual(self.book.finalize("a", 11, actual=600, checked=True), "CONFIRMED")

    def test_12_distinct_account_budgets_stay_distinct(self):
        self.assertEqual(
            self.book.reserve("a", "folder-a", 700, 25, 10, checked=True), "RESERVED_WITH_WARNING"
        )
        self.assertEqual(self.book.reserve("b", "folder-c", 150, 25, 10), "RESERVED")

    def test_13_cancel_releases_and_preserves_history(self):
        self.book.reserve("a", "folder-a", 700, 25, 10, checked=True)
        self.assertEqual(self.book.finalize("a", 11, disposition="cancelled"), "CANCELLED")
        self.assertEqual(self.book.reserve("b", "folder-b", 550, 25, 11), "RESERVED_WITH_WARNING")
        self.assertEqual(self.book.finalize("a", 12, actual=50), "CANCELLED")

    def test_14_retry_confirmation_never_increments_saved_twice(self):
        self.book.reserve("a", "folder-a", 100, 25, 10)
        self.assertEqual(self.book.finalize("a", 11, actual=55), "CONFIRMED")
        self.assertEqual(self.book.finalize("a", 12, actual=55), "CONFIRMED")
        with self.book.transaction() as db:
            self.assertEqual(db.execute("SELECT saved FROM account WHERE id='drive'").fetchone(), (55,))

    def test_15_confirmed_bytes_reduce_future_headroom(self):
        self.book.reserve("a", "folder-a", 600, 25, 10, checked=True)
        self.book.finalize("a", 11, actual=550)
        self.assertEqual(self.book.reserve("b", "folder-b", 151, 25, 12, checked=True), "INSUFFICIENT_SPACE")

    def test_16_changed_quota_conditions_are_confirmed_again(self):
        self.book.reserve("a", "folder-a", 100, 25, 10)
        with self.book.transaction() as db:
            db.execute("UPDATE account SET used=950 WHERE id='drive'")
        self.assertEqual(self.book.finalize("a", 11, actual=80, checked=True), "INSUFFICIENT_SPACE")

    def test_17_non_integer_or_past_reservations_are_rejected(self):
        self.assertEqual(self.book.reserve("a", "folder-a", 1.5, 25, 10), "INVALID_RESERVATION")
        self.assertEqual(self.book.reserve("a", "folder-a", 10, 10, 10), "INVALID_RESERVATION")


class ConcurrencyTests(unittest.TestCase):
    def setUp(self):
        self.evidence = b"source evidence"
        self.qualification = b"destination certification"
        self.base = LedgerState(4, b"fixed ledger")
        self.ledger = Ledger(self.base)
        self.candidate = self.make_candidate(self.base, "E1", b"register E1")
        self.receipt = self.ledger.record_review(
            self.candidate, "synthetic-reviewer", self.evidence, self.qualification
        )

    def make_candidate(self, base, evidence_id, content):
        return Candidate(
            evidence_id, digest(self.evidence), digest(self.qualification),
            base.generation, base.sha256, content
        )

    def commit(self, candidate=None, receipt=None, evidence=None, qualification=None, known=True):
        return self.ledger.commit(
            candidate if candidate is not None else self.candidate,
            receipt if receipt is not None else self.receipt,
            evidence if evidence is not None else self.evidence,
            qualification if qualification is not None else self.qualification,
            latest_known=known,
        )

    def test_01_fixed_candidate_commits_and_reads_back(self):
        self.assertEqual(self.commit(), "COMMITTED")
        self.assertEqual(self.ledger.state, LedgerState(5, b"register E1"))

    def test_02_ledger_changes_after_review(self):
        self.assertEqual(self.commit(), "COMMITTED")
        self.assertEqual(self.commit(), "GENERATION_CONFLICT")
        self.assertEqual(len(self.ledger.attempts), 2)
        self.assertIn(self.receipt, self.ledger.receipts)

    def test_03_same_id_evidence_replacement(self):
        self.assertEqual(self.commit(evidence=b"replacement"), "EVIDENCE_CHANGED")
        self.assertEqual(self.ledger.state, self.base)

    def test_04_receipt_reuse_for_another_candidate(self):
        other = self.make_candidate(self.base, "E2", b"register E2")
        self.assertEqual(self.commit(candidate=other), "RECEIPT_CANDIDATE_MISMATCH")
        self.assertEqual(self.ledger.state, self.base)

    def test_05_candidate_changes_immediately_before_commit(self):
        altered = replace(self.candidate, proposed_content=b"altered")
        self.assertEqual(self.commit(candidate=altered), "RECEIPT_CANDIDATE_MISMATCH")
        self.assertEqual(self.ledger.state, self.base)
        self.assertEqual(self.ledger.attempts[-1][0], altered)

    def test_06_qualification_changes(self):
        self.assertEqual(self.commit(qualification=b"newer scope"), "QUALIFICATION_CHANGED")
        self.assertEqual(self.ledger.state, self.base)

    def test_07_unknown_latest_never_commits(self):
        self.assertEqual(self.commit(known=False), "LATEST_UNKNOWN")
        self.assertEqual(self.ledger.state, self.base)

    def test_08_base_hash_changed_without_generation_change(self):
        self.ledger.state = LedgerState(self.base.generation, b"unexpected rewrite")
        self.assertEqual(self.commit(), "BASE_CONTENT_CHANGED")

    def test_09_regeneration_uses_new_base_and_new_receipt(self):
        self.assertEqual(self.commit(), "COMMITTED")
        new_candidate = self.make_candidate(self.ledger.state, "E2", b"register E1 and E2")
        self.assertEqual(self.commit(candidate=new_candidate), "RECEIPT_CANDIDATE_MISMATCH")
        new_receipt = self.ledger.record_review(
            new_candidate, "synthetic-reviewer", self.evidence, self.qualification
        )
        self.assertEqual(self.commit(candidate=new_candidate, receipt=new_receipt), "COMMITTED")
        self.assertEqual(self.ledger.state.generation, 6)
        self.assertIn(self.receipt, self.ledger.receipts)

    def test_10_two_reviewed_writers_only_one_commits(self):
        other = self.make_candidate(self.base, "E2", b"register E2")
        other_receipt = self.ledger.record_review(
            other, "synthetic-reviewer", self.evidence, self.qualification
        )
        barrier = Barrier(2)

        def commit(candidate, receipt):
            barrier.wait(timeout=5)
            return self.commit(candidate=candidate, receipt=receipt)

        with ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(commit, self.candidate, self.receipt)
            second = pool.submit(commit, other, other_receipt)
            results = [first.result(), second.result()]
        self.assertCountEqual(results, ["COMMITTED", "GENERATION_CONFLICT"])
        self.assertEqual(self.ledger.state.generation, 5)

    def test_11_unrecorded_receipt_cannot_finalize(self):
        self.assertEqual(self.commit(receipt=replace(self.receipt, reviewer="unrecorded")), "RECEIPT_CANDIDATE_MISMATCH")


if __name__ == "__main__":
    unittest.main()
