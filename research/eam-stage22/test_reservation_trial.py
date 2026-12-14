from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from multiprocessing import get_context
from pathlib import Path
import os
import shutil
from threading import Barrier
import tempfile
import unittest
from unittest.mock import patch

import integrated
import journal
from reservation_trial import ReservationWitness, WitnessedTrial
from test_ledger import snapshot


def approved(*_):
    return True


def interrupt_reservation(local, external, now, request, stage):
    witness = ReservationWitness(external)
    trial = WitnessedTrial(local, witness, clock=lambda: now)
    prepare = witness.prepare

    def end_after_prepare(token, pin):
        prepare(token, pin)
        os._exit(73)

    if stage == "prepare":
        hook = end_after_prepare
    else:
        def hook(*_):
            os._exit(74)
    with patch.object(witness, stage, hook):
        trial.reserve(request, admit=approved, confirm=approved)


class ReservationCases(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.local = self.root / "trial"
        self.external = self.root / "witness"
        self.local.mkdir()
        self.external.mkdir()
        self.now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        self.witness = ReservationWitness(self.external)
        self.trial = WitnessedTrial(self.local, self.witness, clock=lambda: self.now)
        self.trial.initialize(snapshot("初期"), "synthetic-study")
        self.trial.observe_capacity(self.sample())

    def sample(self, *, used=75, account="synthetic-account"):
        return dict(service="drive", account=account, source="synthetic-provider",
                    observedAt=integrated.tstamp(self.now), basis="PROVIDER", total=100, used=used)

    def request(self, rid="first", *, object_key="same.zip", size=8):
        return dict(id=rid, service="drive", account="synthetic-account", store="trial",
                    object=object_key, project="synthetic", actor="trial", size=size,
                    expiresAt=integrated.tstamp(self.now + timedelta(hours=1)))

    def reserve(self, rid="first", **kwargs):
        return self.trial.reserve(self.request(rid, **kwargs), admit=approved, confirm=approved)

    def account(self):
        return self.trial.account("drive", "synthetic-account")

    def unguarded(self):
        return integrated.Trial(self.local, clock=lambda: self.now)

    def checkpoint(self, path):
        saved = self.root / (path.name + ".old")
        shutil.copyfile(path, saved)

        def restore():
            shutil.copyfile(saved, path)
        return restore

    def test_baseline_reproduces_duplicate_after_reservation_database_rollback(self):
        legacy = self.unguarded()
        restore = self.checkpoint(legacy.path)
        legacy.reserve(self.request(), admit=approved)
        legacy.start("first", admit=approved)
        self.assertEqual(legacy.account("drive", "synthetic-account")["outstandingBytes"], 8)
        restore()
        self.assertEqual(legacy.account("drive", "synthetic-account")["outstandingBytes"], 0)
        self.assertEqual(legacy.reserve(self.request("second"), admit=approved)["state"], "HELD")

    def test_ledger_only_rollback(self):
        legacy = self.unguarded()
        raw = snapshot("新しい台帳")
        with self.trial.db(write=True) as db:
            initial = self.trial._history(db)
            next_ticket = integrated.ticket("synthetic-study", 2, raw, initial, [])
            db.execute("INSERT INTO generations VALUES (2, ?, ?, ?)",
                       (journal.encode(next_ticket), raw, journal.encode([])))
        self.assertEqual(self.trial.head()["seq"], 2)
        with legacy.db(write=True) as db:
            db.execute("DELETE FROM generations WHERE seq=2")
        self.assertEqual(legacy.head()["seq"], 1)
        with self.assertRaisesRegex(integrated.Stopped, "RESERVATION_ROLLBACK_OR_CONFLICT"):
            self.reserve()

    def test_reservation_database_rollback(self):
        restore = self.checkpoint(self.trial.path)
        self.reserve()
        self.trial.start("first", admit=approved)
        restore()
        with self.assertRaisesRegex(integrated.Stopped, "RESERVATION_ROLLBACK_OR_CONFLICT"):
            self.reserve("second")

    def test_simultaneous_reservations_share_one_account_capacity(self):
        barrier = Barrier(2)

        def reserve(rid):
            barrier.wait(timeout=5)
            try:
                self.reserve(rid, object_key=rid + ".zip", size=20)
            except integrated.Stopped as exc:
                return str(exc)
            return "HELD"

        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(reserve, ("one", "two")))
        self.assertEqual(results.count("HELD"), 1)
        self.assertIn(next(result for result in results if result != "HELD"),
                      {"CAPACITY_UNKNOWN_STALE_OR_INSUFFICIENT", "RESERVATION_RECOVERY_REQUIRED"})
        self.assertEqual(self.account()["outstandingBytes"], 20)
        with self.assertRaisesRegex(integrated.Stopped, "CAPACITY_UNKNOWN_STALE_OR_INSUFFICIENT"):
            self.reserve("retry", object_key="another.zip", size=20)

    def test_duplicate_distinct_identifier_vs_idempotent_retry(self):
        held = self.reserve()
        self.assertEqual(self.reserve(), held)
        with self.assertRaisesRegex(integrated.Stopped, "OBJECT_ALREADY_RESERVED"):
            self.reserve("second")
        self.assertEqual(self.account()["outstandingBytes"], 8)

    def test_unsettled_completed_save_is_counted_until_verified_settlement(self):
        self.reserve()
        pending = self.trial.start("first", admit=approved)
        receipt = "a" * 64
        committed = self.trial.record_result(
            "first", dict(outcome="COMMITTED", actualSize=10, receiptSha=receipt,
                          requestSha=pending["requestSha"]), authenticate=approved)
        self.assertEqual(committed["state"], "UNRECONCILED")
        self.now += timedelta(minutes=1)
        with self.assertRaisesRegex(integrated.Stopped, "UNVERIFIED_ACCOUNT_SETTLEMENT"):
            self.trial.observe_capacity(self.sample(used=85), reconciliation={"first": receipt})
        self.assertEqual(self.account()["outstandingBytes"], 10)
        self.trial.observe_capacity(self.sample(used=85), reconciliation={"first": receipt},
                                    authenticate=approved)
        self.assertEqual(self.account()["outstandingBytes"], 0)
        self.assertEqual(self.account()["used"], 85)

    def test_old_pending_state_after_confirmed_release_is_rejected(self):
        self.reserve()
        pending = self.trial.start("first", admit=approved)
        restore = self.checkpoint(self.trial.path)
        released = self.trial.record_result(
            "first", dict(outcome="CONFIRMED_ABSENT", requestSha=pending["requestSha"]),
            authenticate=approved)
        self.assertEqual(released["state"], "FAILED")
        self.assertEqual(self.account()["outstandingBytes"], 0)
        restore()
        with self.assertRaisesRegex(integrated.Stopped, "RESERVATION_ROLLBACK_OR_CONFLICT"):
            self.account()

    def run_interrupted_reservation(self, stage, expected_exit):
        process = get_context("spawn").Process(
            target=interrupt_reservation,
            args=(self.local, self.external, self.now, self.request(), stage),
        )
        process.start()
        self.addCleanup(process.close)
        process.join(timeout=8)
        if process.is_alive():
            process.kill()
            process.join()
            self.fail("worker timed out")
        self.assertEqual(process.exitcode, expected_exit)

    def test_process_interruption_between_witness_prepare_and_local_commit(self):
        self.run_interrupted_reservation("prepare", 73)
        self.assertEqual(self.unguarded().account("drive", "synthetic-account")["outstandingBytes"], 0)
        with self.assertRaisesRegex(integrated.Stopped, "RESERVATION_RECOVERY_REQUIRED"):
            self.reserve("second")

    def test_process_interruption_after_local_commit_still_requires_recovery(self):
        self.run_interrupted_reservation("publish", 74)
        self.assertEqual(self.unguarded().account("drive", "synthetic-account")["outstandingBytes"], 8)
        with self.assertRaisesRegex(integrated.Stopped, "RESERVATION_RECOVERY_REQUIRED"):
            self.reserve("second")

    def test_unavailable_witness_stops_without_creating_a_fallback(self):
        self.witness.path.rename(self.witness.path.with_suffix(".offline"))
        with self.assertRaisesRegex(integrated.Stopped, "RESERVATION_WITNESS_UNAVAILABLE"):
            self.reserve()
        self.assertFalse(self.witness.path.exists())
        self.assertEqual(self.unguarded().account("drive", "synthetic-account")["outstandingBytes"], 0)

    def test_stale_capacity_stops_even_with_current_witness(self):
        self.now += timedelta(days=32)
        self.assertEqual(self.account()["status"], "STALE_OR_UNVERIFIED")
        with self.assertRaisesRegex(integrated.Stopped, "CAPACITY_UNKNOWN_STALE_OR_INSUFFICIENT"):
            self.reserve()
        self.trial.observe_capacity(self.sample())
        self.assertEqual(self.reserve()["state"], "HELD")

    def test_capacity_80_and_90_thresholds_with_same_account(self):
        self.reserve("five", size=5)
        self.assertEqual(self.account()["projectedLevel"], "WARN_80")
        request = self.request("ten", object_key="ten.zip", size=10)
        with self.assertRaisesRegex(integrated.Stopped, "INDIVIDUAL_CONFIRMATION_REQUIRED"):
            self.trial.reserve(request, admit=approved)
        self.trial.reserve(request, admit=approved, confirm=approved)
        self.assertEqual(self.account()["projectedLevel"], "CONFIRM_90")

    def test_unstarted_expiry_releases_capacity_pending_expiry_does_not(self):
        self.reserve()
        self.now += timedelta(hours=2)
        self.assertEqual(self.account()["outstandingBytes"], 0)
        self.reserve("second")
        self.trial.start("second", admit=approved)
        self.now += timedelta(hours=2)
        self.assertEqual(self.account()["outstandingBytes"], 8)
        with self.assertRaisesRegex(integrated.Stopped, "OBJECT_ALREADY_RESERVED"):
            self.reserve("third")

    def test_same_domain_joint_rollback_demonstrates_remaining_limitation(self):
        restore_local = self.checkpoint(self.trial.path)
        restore_external = self.checkpoint(self.witness.path)
        self.reserve()
        self.trial.start("first", admit=approved)
        restore_local()
        restore_external()
        self.assertEqual(self.account()["outstandingBytes"], 0)
        self.assertEqual(self.reserve("second")["state"], "HELD")


if __name__ == "__main__":
    unittest.main(verbosity=2)
