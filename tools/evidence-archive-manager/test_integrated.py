import concurrent.futures
import copy
import hashlib
import hmac
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import integrated as x
import journal

T0 = datetime(2026, 12, 14, tzinfo=timezone.utc)
HA, HB, HC = "a"*64, "b"*64, "c"*64
FIXTURE = json.loads(Path(__file__).with_name("ops-example.json").read_bytes())


class Clock:
    def __init__(self):
        self.now = T0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


class Contract(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name) / "local"
        self.root.mkdir()
        self.clock = Clock()
        self.local = x.Trial(self.root, clock=self.clock)
        self.base = self.raw(1)
        self.a = self.local.initialize(self.base, "SYNTH")
        self.witness_ticket = self.a
        self.floor = 1
        self.names = ["domain-a", "domain-b"]
        self.secrets = {s: ("fixture-only:"+s).encode() for s in self.names}
        self.reader = lambda: [{"id": "source-A", "sha256": HA}]

    def raw(self, n):
        return journal.encode({**FIXTURE, "fixtureStep": n})

    def witnesses(self, *, change=None, independent=True):
        def sign(source, data):
            return hmac.new(self.secrets[source], data, hashlib.sha256).hexdigest()

        def fetch(source, request):
            payload = {"source": source, "request": request,
                       "observedAt": x.tstamp(self.clock()), "floor": self.floor,
                       "ticketSha": x.digest(self.witness_ticket)}
            signature = sign(source, journal.encode(payload))
            if change:
                payload, signature = change(source, payload, signature)
            return {"payload": payload, "signature": signature}

        return x.Witnesses(self.names, fetch, lambda source, raw, signature:
                           hmac.compare_digest(sign(source, raw), signature),
                           independent_domain=lambda names: independent)

    def prepared(self, raw=None, witnesses=None):
        return self.local.prepare(raw or self.raw(2), self.reader(), witnesses or self.witnesses(), self.reader)

    def commit(self, c, raw=None, witnesses=None, *, reader=None, fault=None):
        return self.local.commit(c["id"], c["sha256"], witnesses or self.witnesses(),
                                 reader or (lambda: raw or self.raw(2)), self.reader, fault=fault)

    def test_good_confirmation_and_exact_restore(self):
        out = self.commit(self.prepared())
        self.assertEqual(out["status"], "CONDITIONAL_MATCH")
        self.assertFalse(out["formalAcceptance"])
        self.assertEqual(out["ticket"]["parentTicketSha"], x.digest(self.a))
        restored = self.root/"recovered.json"
        result = self.local.export_generation(restored, 2)
        self.assertEqual(restored.read_bytes(), self.raw(2))
        self.assertEqual(result["latestness"], "UNKNOWN")
        with self.assertRaises(FileExistsError):
            self.local.export_generation(restored, 2)
        with self.assertRaisesRegex(x.Stopped, "OUTSIDE_ISOLATION"):
            self.local.export_generation(self.root.parent/"outside.json", 2)

    def test_interruption_keeps_base_and_candidate(self):
        c = self.prepared()
        def io_failure():
            raise OSError("fault before SQLite COMMIT")
        with self.assertRaises(OSError):
            self.commit(c, fault=io_failure)
        self.assertEqual(self.local.head(), self.a)
        self.assertEqual(self.commit(c)["ticket"]["seq"], 2)

    def test_two_same_base_commits_one_wins(self):
        c1 = self.prepared()
        c2 = self.prepared(self.raw(3))
        def act(c, raw):
            try:
                return self.commit(c, raw)["status"]
            except x.Stopped as err:
                return str(err)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            a = pool.submit(act, c1, self.raw(2))
            b = pool.submit(act, c2, self.raw(3))
            self.assertEqual({a.result(), b.result()}, {"CONDITIONAL_MATCH", "COMPARE_AND_SWAP_CONFLICT"})

    def test_old_writer_cannot_reappend_equivalent_snapshot(self):
        self.witness_ticket = self.commit(self.prepared())["ticket"]
        old_fmt = json.dumps(json.loads(self.base), indent=2).encode()
        with self.assertRaisesRegex(x.Stopped, "OLD_CONTENT"):
            self.prepared(old_fmt)

    def test_missing_ledger_and_independent_endpoint(self):
        with self.assertRaisesRegex(x.Stopped, "WITNESS_OFFLINE_OR_DENIED"):
            def offline(*args):
                raise ConnectionError
            self.prepared(witnesses=x.Witnesses(self.names, offline, lambda *x: True,
                                                independent_domain=lambda *x: True))
        self.local.path.unlink()
        with self.assertRaisesRegex(x.Stopped, "MISSING"):
            self.local.head()

    def test_invalid_signature_rejected(self):
        with self.assertRaisesRegex(x.Stopped, "AUTHENTICATION_FAILED"):
            self.prepared(witnesses=self.witnesses(change=lambda s,p,m: ({**p,"floor":2},m)))
        with self.assertRaisesRegex(x.Stopped, "DOMAINS_NOT_VERIFIED"):
            self.prepared(witnesses=self.witnesses(independent=False))

    def test_captured_old_bound_request_cannot_replay(self):
        good = self.witnesses()
        cached = {}
        good_fetch = good.fetch
        def recorded(source, req):
            cached.setdefault(source, good_fetch(source, req))
            return cached[source]
        good.fetch = recorded
        c = self.prepared(witnesses=good)
        with self.assertRaisesRegex(x.Stopped, "WRONG_REQUEST"):
            self.commit(c, witnesses=good)

    def test_candidate_bytes_and_sources_changed(self):
        c = self.prepared()
        with self.assertRaisesRegex(x.Stopped, "CANDIDATE_BYTES_CHANGED"):
            self.commit(c, self.raw(3))
        self.reader = lambda: [{"id": "source-B", "sha256": HB}]
        with self.assertRaisesRegex(x.Stopped, "SOURCE_SET_CHANGED"):
            self.commit(c)

    def test_liveness_must_cover_callbacks(self):
        c = self.prepared()
        def slow():
            self.clock.advance(20)
            return self.raw(2)
        with self.assertRaisesRegex(x.Stopped, "TOO_OLD"):
            self.commit(c, reader=slow)
        with self.assertRaisesRegex(x.Stopped, "PUBLICATION"):
            self.commit(c, fault=lambda: self.clock.advance(20))
        self.assertEqual(self.local.head(), self.a)

    def test_raw_rollback_detected_even_with_restored_local_ticket_or_checkpoint(self):
        old_db = self.root / "old.bak"
        shutil.copyfile(self.local.path, old_db)
        self.witness_ticket = self.commit(self.prepared())["ticket"]
        self.floor = 2
        with closing(sqlite3.connect(self.local.path)) as db, db:
            db.execute("UPDATE generations SET raw=? WHERE seq=2", (self.base,))
        with self.assertRaisesRegex(x.Stopped, "HASH_MISMATCH"):
            self.local.head()
        shutil.copyfile(old_db, self.local.path)  # all local records roll back
        with self.assertRaisesRegex(x.Stopped, "ROLLBACK_OR_CONFLICT"):
            self.prepared(self.raw(3))
        self.witness_ticket = self.a  # external checkpoint also rolls back; floor stays independent
        with self.assertRaisesRegex(x.Stopped, "ROLLBACK_OR_CONFLICT"):
            self.prepared(self.raw(3))
        self.floor = 1  # all independent inputs simultaneously roll back; impossible to prove latest
        conditional = self.commit(self.prepared(self.raw(3)), self.raw(3))
        self.assertFalse(conditional["allSourcesRollbackDetectable"])
        self.assertFalse(conditional["formalAcceptance"])

    def test_conflicting_witness_sources(self):
        w = self.witnesses()
        fetch = w.fetch
        def disputed(source, request):
            if source == "domain-a":
                return fetch(source, request)
            prior = self.witness_ticket
            self.witness_ticket = {**prior, "ledgerSha": HC}
            try:
                return fetch(source, request)
            finally:
                self.witness_ticket = prior
        w.fetch = disputed
        with self.assertRaisesRegex(x.Stopped, "ROLLBACK_OR_CONFLICT"):
            self.prepared(witnesses=w)

    def test_real_ledger_writes_never_allowed(self):
        owner_data = journal.encode({**FIXTURE, "mode": "owner"})
        with self.assertRaises(x.Stopped):
            self.prepared(owner_data)
        a = x.Trial(self.root.parent, clock=self.clock)
        with self.assertRaisesRegex(x.Stopped,"LIVE_LEDGER_WRITE"):
            a.initialize(owner_data, "OWNER")

    def caps(self, used=70, service="drive", account="a"):
        return {"source": "synthetic_PROVIDER", "basis": "PROVIDER", "service": service,
                "account": account, "observedAt": x.tstamp(self.clock()), "total": 100, "used": used}

    def request(self, id="r1", size=12, seconds=3600, store="drive1", object="copy1"):
        return {"id": id, "service": "drive", "account": "a", "store": store,
                "object": object, "project": "P1", "actor": "fixture",
                "size": size, "expiresAt": x.tstamp(self.clock()+timedelta(seconds=seconds))}

    def test_account_threshold_and_no_start_double_counting(self):
        self.local.observe_capacity(self.caps())
        admit = lambda *args: True
        r = self.request()
        self.local.reserve(r, admit=admit)
        self.assertEqual(self.local.account("drive", "a")["projectedLevel"], "WARN_80")
        with self.assertRaisesRegex(x.Stopped, "INDIVIDUAL_CONFIRMATION"):
            self.local.reserve(self.request("r2", 10, store="drive2", object="copy2"), admit=admit)
        self.local.start("r1", admit=admit)
        self.assertEqual(self.local.account("drive", "a")["projectedBytes"], 82)
        with self.assertRaisesRegex(x.Stopped, "OBJECT_ALREADY_RESERVED"):
            self.local.reserve(self.request("r3", 4), admit=admit)

    def test_upload_uncertainty_outlives_expiry_until_verified_reconciliation(self):
        self.local.observe_capacity(self.caps(80))
        yes = lambda *args: True
        r = self.local.reserve(self.request(seconds=2), admit=yes, confirm=yes)
        self.local.start("r1", admit=yes, confirm=yes)
        self.local.record_result("r1", {"outcome": "UNCERTAIN"})
        self.clock.advance(3)
        self.assertEqual(self.local.account("drive","a")["outstandingBytes"], 12)
        over = self.local.record_result("r1", {"outcome":"COMMITTED","receiptSha":HA,
                                                "actualSize":14,"requestSha":r["requestSha"]}, authenticate=yes)
        self.assertTrue(over["overrun"])
        self.clock.advance(1)
        with self.assertRaisesRegex(x.Stopped,"UNVERIFIED_ACCOUNT_SETTLEMENT"):
            self.local.observe_capacity(self.caps(94), reconciliation={"r1":HA})
        self.local.observe_capacity(self.caps(94), reconciliation={"r1":HA}, authenticate=yes)
        self.assertEqual(self.local.account("drive","a")["outstandingBytes"], 0)

    def test_stale_and_policy_revoked_on_start(self):
        self.local.observe_capacity(self.caps())
        yes = lambda *args: True
        self.local.reserve(self.request(seconds=9_000_000), admit=yes)
        with self.assertRaisesRegex(x.Stopped, "ADMISSION_NOT_VERIFIED"):
            self.local.start("r1", admit=lambda *args: False)
        self.clock.advance(32*86400)
        with self.assertRaisesRegex(x.Stopped,"STALE"):
            self.local.start("r1", admit=yes)

    def test_callback_crosses_expiry_and_reallocation_after_expiry_or_failed(self):
        self.local.observe_capacity(self.caps())
        yes = lambda *args: True
        self.local.reserve(self.request(seconds=2), admit=yes)
        def late(*args):
            self.clock.advance(3)
            return True
        with self.assertRaisesRegex(x.Stopped,"AUTHORIZATION_EXPIRED"):
            self.local.start("r1", admit=late)
        self.assertEqual(self.local.account("drive","a")["outstandingBytes"], 0)
        r = self.local.reserve(self.request("r2"), admit=yes)
        self.local.start("r2", admit=yes)
        self.local.record_result("r2", {"outcome":"CONFIRMED_ABSENT","requestSha":r["requestSha"]}, authenticate=yes)
        self.local.reserve(self.request("r3"), admit=yes)

    def test_account_reservation_race(self):
        self.local.observe_capacity(self.caps(80))
        def try_reserve(n):
            try:
                return self.local.reserve(self.request(f"r{n}", 15, object=f"o{n}"),
                                          admit=lambda *x: True, confirm=lambda *x: True)["state"]
            except x.Stopped as err:
                return str(err)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            self.assertEqual(set(pool.map(try_reserve, (1,2))), {"HELD", "CAPACITY_UNKNOWN_STALE_OR_INSUFFICIENT"})

    def audit_sample(self, role="legacy"):
        observed = {"observedAt": x.tstamp(T0), "recordedBy": "synthetic-agent", "observationSha": HA}
        row = {"identity": "repo/run/attempt/artifact/id", "store": "SYNTH-STORE", "copy": "object1",
               "sha256": HA, "size": 2, "classification": "C0", **observed,
               "retainUntil": "2027-12-31T14:59:59Z"}
        return {"generation": 10, "index": [{**row, "role": role,"generation":10}],
                "inventory": [{**row, "readback":"VERIFIED"}],
                "receipts": [{**row,"receiptSha":HB,"provenance":"VERIFIED"}], "receiptsComplete": True,
                "coverage":[{"store":row["store"],"state":"ONLINE","inventoryComplete":True,
                             "classes":["C0"],"recognition":"VERIFIED",**observed}]}

    def test_audit_both_directions_and_coverage(self):
        s = self.audit_sample()
        self.assertEqual(x.audit(s, T0)["rows"][0]["status"], ["MISSING_LISTING"])
        self.assertEqual(len(x.audit(s,T0)["candidates"]), 1)
        s["index"][0]["role"] = "primary"
        self.assertEqual(x.audit(s,T0)["rows"][0]["status"], ["FIXTURE_MATCH"])
        s["inventory"] = []
        self.assertIn("MISSING_ORIGINAL", x.audit(s,T0)["rows"][0]["status"])
        s["coverage"][0]["state"] = "DENIED"
        self.assertNotIn("MISSING_ORIGINAL", x.audit(s,T0)["rows"][0]["status"])
        s["coverage"][0]["state"] = "ONLINE"
        s["coverage"][0]["inventoryComplete"] = False
        self.assertIn("UNKNOWN", x.audit(s,T0)["rows"][0]["status"])

    def test_reconstruction_packet_stays_hold(self):
        data = {**FIXTURE, "integration":{"schema":x.SCHEMA, "audit":self.audit_sample()}}
        out = self.root/"isolated-candidate.json"
        r = x.isolate_reconstruction(data, self.reader(), source_readback=self.reader, output=out, as_of=T0)
        self.assertEqual(r["envelope"]["status"], "HOLD")
        self.assertEqual(len(r["envelope"]["candidates"]), 1)
        self.assertEqual(journal.digest(out.read_bytes()), r["sha256"])
        with self.assertRaises(x.Stopped):
            x.isolate_reconstruction(data, [{"id":"source-A", "sha256":HC}],
                                     source_readback=self.reader, output=out, as_of=T0)


if __name__ == "__main__":
    unittest.main()
