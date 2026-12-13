import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from eam16 import Stamp, Store, compare_freshness, reconstruct, sha, digest, snapshot, export_history, inspect_backup

class EAMTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / ".synthetic-eam16").touch()
        self.s = Store(self.root)

    def token(self, store=None, eid="E1", value=b"first", meta=None):
        store = store or self.s
        m = meta if meta is not None else {"source":"synthetic"}
        check = store.verified(store.begin(eid), m, value)
        return check, lambda: (eid, m, value)

    def commit(self):
        t, read = self.token()
        self.assertEqual(self.s.commit(t, read), "COMMITTED")
        return self.s.current()[0]

    def test_normal_immutable_generations(self):
        old = self.s.current()[0]
        new = self.commit()
        self.assertEqual(new.generation, 1)
        self.assertEqual(new.parent, old.revision)
        self.assertEqual(self.s.history()[0], (vars(old), {}))

    def test_two_store_race_yields_one_commit_and_one_quarantine(self):
        other = Store(self.root)
        a, b = self.token(self.s), self.token(other, "E2", b"second")
        barrier = Barrier(2)
        def send(store, pair):
            barrier.wait(timeout=3)
            return store.commit(*pair)
        with ThreadPoolExecutor(max_workers=2) as pool:
            x, y = pool.submit(send, self.s, a), pool.submit(send, other, b)
            self.assertEqual(sorted((x.result(), y.result())), ["COMMITTED","STALE_GENERATION"])
        self.assertEqual(self.s.current()[0].generation, 1)
        self.assertEqual(len(self.s.quarantine()), 1)

    def test_stale_async_selection_and_cancellation(self):
        a = self.s.begin("A")
        b = self.s.begin("B")
        self.assertIsNone(self.s.verified(a, {}, b"a"))
        check = self.s.verified(b, {}, b"b")
        self.s.cancel()
        self.assertEqual(self.s.commit(check, lambda: self.fail("stale callback called")), "STALE_REQUEST")
        self.assertEqual(self.s.current()[0].generation, 0)

    def test_same_filename_source_changed_and_both_retained(self):
        t, _ = self.token()
        self.assertEqual(self.s.commit(t, lambda: ("E1", {"source":"synthetic"}, b"second")), "SOURCE_CHANGED")
        self.assertEqual(self.s.quarantine(), [("SOURCE_CHANGED","E1",b"first",b"second")])
        self.assertEqual(self.s.current()[1], {})

    def test_metadata_change_rejects_even_with_matching_bytes(self):
        t, _ = self.token()
        self.assertEqual(self.s.commit(t, lambda: ("E1", {"source":"changed"}, b"first")), "SOURCE_CHANGED")

    def test_duplicate_vs_id_conflict(self):
        self.commit()
        self.assertEqual(self.s.commit(*self.token()), "DUPLICATE")
        self.assertEqual(self.s.commit(*self.token(value=b"other")), "ID_CONFLICT")
        self.assertEqual(self.s.current()[0].generation, 1)

    def test_precommit_fault_rolls_back_database(self):
        t, read = self.token()
        with self.assertRaises(RuntimeError):
            self.s.commit(t, read, fail_before_commit=True)
        self.assertEqual(Store(self.root).current()[0].generation, 0)
        self.assertEqual(len(self.s.history()), 1)

    def test_backup_readback_older_remains_a_candidate(self):
        backup = self.root / "backup"
        backup.mkdir()
        (backup / ".synthetic-eam16-backup").touch()
        old = self.s.current()[0]
        p, d = export_history(self.s, backup)
        with self.assertRaises(FileExistsError):
            export_history(self.s, backup)
        new = self.commit()
        self.assertEqual(inspect_backup(self.s, p, d), old)
        self.assertEqual(compare_freshness(old, old, old, new), "ROLLBACK_STOP")
        self.assertEqual(self.s.current()[0], new)
        # Independent scratch simulates active database unavailable.
        restored_scratch = self.root / "recovered"
        restored_scratch.mkdir()
        (restored_scratch / ".synthetic-eam16").touch()
        self.assertEqual(inspect_backup(Store(restored_scratch), p, d), old)
        self.assertIsNone(inspect_backup(self.s, p, "0"*64))

    def test_history_detects_modified_row(self):
        self.commit()
        hist = self.s.history()
        hist[-1][1]["E1"]["size"] = 0
        self.assertIsNone(self.s.recovered_from_history(hist))

    def test_freshness_cases(self):
        a = self.s.current()[0]
        b = self.commit()
        fork = snapshot(a.ledger, b.generation, a.revision, {"other":True})
        other_ledger = snapshot("synthetic-separate", 1, a.revision, {})
        for mode, inp, expected in (
            ("current", (b,b,b,b), "MATCH_REVIEW_ONLY"),
            ("ledger only", (a,b,b,b), "INTERNAL_DIVERGENCE_STOP"),
            ("review only", (b,a,b,b), "INTERNAL_DIVERGENCE_STOP"),
            ("ledger+review", (a,a,b,b), "INTERNAL_DIVERGENCE_STOP"),
            ("receipt too", (a,a,a,b), "ROLLBACK_STOP"),
            ("offline checkpoint", (a,a,a,None), "UNKNOWN_STOP"),
            ("unattested newer", (b,b,b,a), "UNATTESTED_NEWER_STOP"),
            ("same generation fork", (fork,fork,fork,b), "FORK_STOP"),
            ("wrong ledger", (other_ledger,b,b,b), "WRONG_LEDGER_STOP")):
            with self.subTest(mode=mode):
                self.assertEqual(compare_freshness(*inp), expected)

    def data(self):
        (self.root / "E1.bin").write_bytes(b"evidence")
        receipt=dict(id="E1", size=8, sha256=sha(b"evidence"), receipt_id="R1",
                     location="synthetic-one", origin="synthetic/git/run-1/attempt-1", 
                     category="GENERAL_CI", retain_until="2027-12-31")
        ver=dict(E1=dict(sha256=receipt["sha256"], location=receipt["location"], independent=True,
                         date="2026-12-13", receipt_sha256=digest(receipt)))
        cert={"synthetic-one":dict(category="GENERAL_CI", active=True, valid_from="2026-12-12")}
        prov=dict(E1=dict(origin=receipt["origin"]))
        return receipt, ver, cert, prov

    def test_reconstruct_full_without_promotion_or_active_db(self):
        r,v,c,p = self.data()
        ret = reconstruct(self.root, [r],v,c,p,["E1"],as_of="2026-12-13")
        self.assertEqual(ret["records"][0]["state"], "完全復元")
        self.assertEqual(ret["records"][0]["preservation"], "HOLD")
        self.assertEqual(self.s.current()[1], {})

    def test_reconstruct_missing_unregistered_duplicates_retention_cert(self):
        r,v,c,p = self.data()
        (self.root / "unregistered.bin").write_bytes(b"unregistered")
        r["retain_until"] = "invalid"
        ret = reconstruct(self.root,[r,r], v,{}, {},["E1","missing"],as_of="2026-12-13")
        e1, missing, unregistered = ret["records"]
        self.assertIn("来歴不明", e1["findings"])
        self.assertIn("保持期限不明", e1["findings"])
        self.assertIn("保存先適格性未確認", e1["findings"])
        self.assertIn("競合あり", e1["findings"])
        self.assertIn("原物取得不能", missing["findings"])
        self.assertIn("受領票未確認", unregistered["findings"])
        self.assertEqual(ret["unregistered"], ["unregistered"])

    def test_reconstruct_tamper_and_symlink(self):
        r,v,c,p = self.data()
        (self.root / "E1.bin").write_bytes(b"evidencE")
        (self.root / "alias.bin").symlink_to("E1.bin")
        ret = reconstruct(self.root,[r],v,c,p,["E1","alias"],as_of="2026-12-13")
        self.assertIn("同一性未確認", ret["records"][0]["findings"])
        self.assertIn("原物取得不能", ret["records"][1]["findings"])

    def test_duplicate_receipt_fields_are_unresolved_order_independent(self):
        r,v,c,p = self.data()
        second = {**r, "retain_until": "2028-01-01", "receipt_id": "R2"}
        def obtain(receipts):
            return reconstruct(self.root,receipts,v,c,p,["E1"],as_of="2026-12-13")["records"][0]
        out = obtain([r,second])
        self.assertEqual(out, obtain([second,r]))
        self.assertIsNone(out["recorded_retention"])
        self.assertEqual(out["preservation"], "HOLD")
        self.assertEqual({x["record"]["receipt_id"] for x in out["receipt_candidates"]}, {"R1","R2"})

    def test_malformed_matching_stamps_are_not_fresh(self):
        valid = self.s.current()[0]
        broken = Stamp(valid.ledger, -1, None, "fake", "fake")
        self.assertEqual(compare_freshness(broken,broken,broken,broken), "INVALID_STAMP_STOP")
        altered = Stamp(valid.ledger, 0, None, "0" * 64, valid.contents)
        self.assertEqual(compare_freshness(altered,altered,altered,altered), "INVALID_STAMP_STOP")

    def test_backup_name_must_be_recovered_revision(self):
        backup = self.root / "backup"
        backup.mkdir()
        (backup / ".synthetic-eam16-backup").touch()
        p, d = export_history(self.s, backup)
        different_name = backup / ("0" * 64 + ".json")
        different_name.write_bytes(p.read_bytes())
        self.assertIsNone(inspect_backup(self.s, different_name, d))

    def test_reconstruct_offline_not_missing(self):
        ret = reconstruct(None, [], {}, {}, {}, ["E1"], as_of="2026-12-13")
        self.assertEqual(ret["records"], [])
        self.assertEqual(ret["storage"], "OFFLINE_OR_UNAVAILABLE")

if __name__ == "__main__":
    unittest.main()
