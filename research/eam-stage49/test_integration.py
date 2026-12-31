"""Windows integration of the fixed SRL client and isolated Central N3 registry."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event
from time import time
import unittest

from authority import Authority, Hold, TransferRegistry
from preflight import ROLES, STATES
from runtime import initialize, reflect, set_hold
from srl_http import HttpAuthority
from transfer_contract import Hold as ClientHold, TransferClient, digest
from witness import Witness


UPSTREAM = Path(os.environ["STAGE49_UPSTREAM"])
HERE = Path(__file__).resolve().parent


@dataclass
class Clock:
    now: int

    def __call__(self):
        return self.now


class Harness:
    def __init__(self, root, *, promote=False):
        self.root = root
        self.clock = Clock(int(time()))
        (root / "independent").mkdir(parents=True)
        self.witness = root / "independent" / "checkpoint.sqlite"
        self.db, self.plan, self.tokens = initialize(
            root / "central", self.witness, UPSTREAM, promote=promote, clock=self.clock)
        self.api = Authority(self.db, self.witness, clock=self.clock)
        self.audit = self.tokens["auditor"]

    def command(self, state, previous=None, *, request=None):
        gen = previous["generation"] if previous else self.api.readback(self.audit)["checkpoint"]["generation"]
        return {"request": request or "req-" + state, "state": state, "plan": dict(self.plan),
                "expected_generation": gen, "previous_request": previous["request"] if previous else None,
                "previous_receipt": digest(previous) if previous else None}

    def advance(self, state, previous=None, *, anchor=True, client=None):
        command = self.command(state, previous)
        token = self.tokens[ROLES[state]]
        api = self.api if client is None else client
        reply = api.advance(command, token) if client is not None else api.execute(command, token)
        if anchor:
            reflect(self.api, self.audit)
        return command, reply["receipt"]

    def all_stages(self, count):
        previous = None
        result = []
        for state in STATES[:count]:
            command, previous = self.advance(state, previous)
            result.append((command, previous))
        return result

    def edit(self, sql, params=()):
        with closing(TransferRegistry(self.db)) as registry, registry.transaction(write=True) as db:
            db.execute(sql, params)

    @contextmanager
    def server(self):
        process = subprocess.Popen(
            [sys.executable, "-X", "utf8", "-B", str(HERE / "http_api.py"),
             "--registry", str(self.db), "--witness", str(self.witness)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8")
        try:
            line = process.stdout.readline()
            if not line:
                raise RuntimeError(process.stderr.read())
            port = json.loads(line)["port"]
            yield HttpAuthority(port)
        finally:
            process.terminate()
            process.communicate(timeout=10)


class Stage49(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="stage49-test-", dir=Path.cwd())
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.h = Harness(self.root)

    def test_old_active_stays_and_separate_profile_can_activate(self):
        _, last = self.h.all_stages(4)[-1]
        data = self.h.api.readback(self.h.audit)
        self.assertEqual((data["source_state"], data["destination_state"]), ("ACTIVE", "RESTORED"))
        with self.assertRaisesRegex(Hold, "SOURCE_MUST_STAY_ACTIVE"):
            self.h.advance("ACTIVATED", last)
        h = Harness(self.root / "promote", promote=True)
        h.all_stages(5)
        result = h.api.readback(h.audit)
        self.assertEqual((result["source_state"], result["destination_state"]), ("RETAINED", "ACTIVE"))

    def test_authenticated_replay_content_and_actor_conflicts(self):
        command, receipt = self.h.advance("REQUESTED")
        self.assertEqual(self.h.api.execute(command, self.h.tokens["custodian"])["receipt"], receipt)
        for operation in (lambda: self.h.api.execute(command, self.h.tokens["custodian"]),
                          lambda: self.h.api.lookup(command, self.h.audit)):
            command["expected_generation"] += 1
            with self.assertRaisesRegex(Hold, "REQUEST_CONTENT_CONFLICT"):
                operation()
            command["expected_generation"] -= 1
        token = "a" * 64
        self.h.edit("INSERT INTO eam49_grants VALUES (?,?,?,?,?,?,?,0)",
                    (hashlib.sha256(token.encode()).hexdigest(), "alternate-custodian", "custodian",
                     "alternate-grant", self.h.plan["trial"], self.h.clock.now, self.h.clock.now + 20))
        with self.assertRaisesRegex(Hold, "REQUEST_SUBJECT_CONFLICT"):
            self.h.api.execute(command, token)
        self.h.edit("UPDATE eam49_grants SET revoked=1 WHERE role='custodian'")
        with self.assertRaisesRegex(Hold, "QUALIFICATION_DENIED"):
            self.h.api.execute(command, self.h.tokens["custodian"])
        self.assertEqual(self.h.api.lookup(command, self.h.audit)["receipt"], receipt)

    def test_stale_delivery_and_same_number_wrong_digest(self):
        command = self.h.command("REQUESTED")
        for query in ("UPDATE eam49_control SET revision=revision+1",
                      "UPDATE eam49_control SET revision=revision-1,packet_sha='other'"):
            self.h.edit(query)
            with self.assertRaisesRegex(Hold, "DELIVERY_BINDING_MISMATCH"):
                self.h.api.execute(command, self.h.tokens["custodian"])
        self.assertEqual(self.h.api.lookup(command, self.h.audit), {"status": "UNKNOWN"})

    def test_first_held_or_revoked_transaction_blocks_mutation(self):
        for update, code in (("UPDATE eam49_control SET held=1", "CENTRAL_HOLD"),
                             ("UPDATE eam49_grants SET revoked=1 WHERE role='custodian'", "QUALIFICATION_DENIED")):
            started = Event()
            command = self.h.command("REQUESTED")
            def send():
                started.set()
                return self.h.api.execute(command, self.h.tokens["custodian"])
            with ThreadPoolExecutor(1) as pool:
                with closing(TransferRegistry(self.h.db)) as registry, registry.transaction(write=True) as db:
                    db.execute(update)
                    future = pool.submit(send)
                    self.assertTrue(started.wait(2))
                    self.assertFalse(future.done())
                with self.assertRaisesRegex(Hold, code):
                    future.result(timeout=5)
            self.assertEqual(self.h.api.lookup(command, self.h.audit), {"status": "UNKNOWN"})
            set_hold(self.h.db, False)

    def test_late_qualification_expiry_rolls_back_all_native_writes(self):
        command = self.h.command("REQUESTED")
        self.h.edit("UPDATE eam49_grants SET expires=? WHERE role='custodian'", (self.h.clock.now + 1,))
        class LateExpiry(Authority):
            def transition(api, *args):
                result = super().transition(*args)
                self.h.clock.now += 1
                return result
        authority = LateExpiry(self.h.db, self.h.witness, clock=self.h.clock)
        with self.assertRaisesRegex(Hold, "QUALIFICATION_DENIED"):
            authority.execute(command, self.h.tokens["custodian"])
        self.assertEqual(authority.lookup(command, self.h.audit), {"status": "UNKNOWN"})
        self.assertEqual(authority.readback(self.h.audit)["history"], [])

    def test_unknown_or_mismatched_predecessor_blocks_central(self):
        _, requested = self.h.advance("REQUESTED")
        command = self.h.command("COPIED", requested)
        command["previous_request"] = "unknown"
        with self.assertRaisesRegex(Hold, "PREDECESSOR_MISMATCH"):
            self.h.api.execute(command, self.h.tokens["copier"])
        self.assertEqual(self.h.api.lookup(command, self.h.audit), {"status": "UNKNOWN"})

    def test_srl_checks_unknown_earlier_predecessor_before_http_send(self):
        with self.h.server() as api:
            journal = self.root / "srl.sqlite"
            client = TransferClient(api, journal)
            first, req = self.h.advance("REQUESTED", client=client)
            _, copied = self.h.advance("COPIED", req, client=client)

            class UnknownEarlier:
                def lookup(self, command, credential):
                    return {"status": "UNKNOWN"} if command == first else api.lookup(command, credential)

                def execute(self, command, credential):
                    self_outer.fail("Unknown predecessor released SRL send")

            self_outer = self
            client = TransferClient(UnknownEarlier(), journal)
            with self.assertRaisesRegex(ClientHold, "PREDECESSOR_UNKNOWN"):
                self.h.advance("RECEIVED", copied, client=client)
            self.assertEqual(len(api.readback(self.h.audit)["history"]), 2)

    def test_response_loss_and_process_restart_use_exact_lookup(self):
        first = self.h.command("REQUESTED")
        journal = self.root / "srl.sqlite"
        with self.h.server() as api:
            class DiscardResponse:
                def execute(self, command, credential):
                    api.execute(command, credential)
                    raise OSError("simulated caller response loss after HTTP commit")

                def lookup(self, command, credential):
                    return api.lookup(command, credential)
            receipt = TransferClient(DiscardResponse(), journal).advance(first, self.h.tokens["custodian"])
            self.assertEqual(api.readback(self.h.audit)["external_checkpoint"], "PENDING")
            reflect(self.h.api, self.h.audit)
        with self.h.server() as api:
            self.assertEqual(api.lookup(first, self.h.audit), receipt)
            self.assertEqual(TransferClient(api, journal).advance(first, self.h.tokens["custodian"]), receipt)
            _, copied = self.h.advance("COPIED", receipt["receipt"], client=TransferClient(api, journal))
            self.assertEqual(api.readback(self.h.audit)["history"][-1], copied)

    def test_http_lookup_readback_after_restored_and_direct_witness_child(self):
        journal = self.root / "srl.sqlite"
        with self.h.server() as api:
            prior, finished = None, {}
            client = TransferClient(api, journal)
            for state in STATES[:4]:
                command, prior = self.h.advance(state, prior, client=client)
                finished[state] = command, prior
        with self.h.server() as api:
            later = api.readback(self.h.audit)
            self.assertEqual(later["external_checkpoint"], "MATCHED")
            self.assertEqual(later["integrity"], "ok")
            self.assertEqual(later["destination_state"], "RESTORED")
            with self.assertRaisesRegex(ClientHold, "QUALIFICATION_DENIED"):
                api.readback(self.h.tokens["receiver"])
            for command, receipt in finished.values():
                self.assertEqual(api.lookup(command, self.h.audit)["receipt"], receipt)
            output = subprocess.check_output(
                [sys.executable, "-X", "utf8", "-B", str(HERE / "runtime.py"),
                 "witness-read", "--witness", str(self.h.witness)])
            direct = json.loads(output)
            self.assertEqual(direct["receipt_digest"], later["checkpoint"]["receipt_digest"])
            self.assertEqual(direct["generation"], later["checkpoint"]["generation"])

    def test_failed_external_write_keeps_commit_pending_and_recovers(self):
        first, receipt = self.h.advance("REQUESTED", anchor=False)
        self.assertEqual(self.h.api.lookup(first, self.h.audit)["receipt"], receipt)
        with self.assertRaisesRegex(Hold, "CHECKPOINT_PENDING"):
            self.h.advance("COPIED", receipt)
        class UnavailableWriter(Witness):
            def append(self, point, prior):
                raise OSError("synthetic external write failure")
        fault = Authority(self.h.db, UnavailableWriter(self.h.witness), clock=self.h.clock)
        with self.assertRaises(OSError):
            reflect(fault, self.h.audit)
        self.assertEqual(self.h.api.readback(self.h.audit)["external_checkpoint"], "PENDING")
        reflect(self.h.api, self.h.audit)
        reflect(self.h.api, self.h.audit)
        self.h.advance("COPIED", receipt)
        self.assertEqual(len(self.h.api.readback(self.h.audit)["history"]), 2)

    def test_missing_external_point_does_not_create_replacement(self):
        first, receipt = self.h.advance("REQUESTED")
        self.h.witness.rename(self.h.witness.with_suffix(".disconnected"))
        self.assertEqual(self.h.api.lookup(first, self.h.audit)["receipt"], receipt)
        with self.assertRaisesRegex(Hold, "CHECKPOINT_UNAVAILABLE"):
            self.h.advance("COPIED", receipt)
        with self.assertRaisesRegex(Hold, "CHECKPOINT_UNAVAILABLE"):
            reflect(self.h.api, self.h.audit)
        self.assertFalse(self.h.witness.exists())

    def test_copy_state_corruption_rejects_even_with_latest_witness(self):
        command, _ = self.h.all_stages(4)[-1]
        self.h.edit("UPDATE copies SET state='RECEIVED' WHERE id=?", (self.h.plan["destination_copy"],))
        with self.assertRaisesRegex(Hold, "LEDGER_COPY_STATE_INCONSISTENT"):
            self.h.api.readback(self.h.audit)
        with self.assertRaisesRegex(Hold, "LEDGER_COPY_STATE_INCONSISTENT"):
            self.h.api.lookup(command, self.h.audit)

    def test_old_provider_revision_mismatch_and_subject_overlap(self):
        _, received = self.h.all_stages(3)[-1]
        with closing(TransferRegistry(self.h.db)) as registry:
            original = json.loads(registry.db.execute(
                "SELECT detail FROM eam49_observations WHERE kind='restored'").fetchone()[0])
        for field, value, reason in (("drive_revision", "other", "SAVED_REVISION_OR_CUSTODY_MISMATCH"),
                                     ("subject", "actor-receiver", "ADOPTION_OBSERVATION_CHANGED")):
            detail = {**original, field: value}
            self.h.edit("UPDATE eam49_observations SET detail=? WHERE kind='restored'", (json.dumps(detail),))
            with self.assertRaisesRegex(Hold, reason):
                self.h.advance("RESTORED", received)
        self.h.edit("UPDATE eam49_observations SET detail=? WHERE kind='restored'", (json.dumps(original),))
        self.h.edit("UPDATE eam49_grants SET subject='actor-receiver' WHERE role='restorer'")
        with self.assertRaisesRegex(Hold, "SUBJECT_REUSED"):
            self.h.advance("RESTORED", received)
        self.assertEqual(len(self.h.api.readback(self.h.audit)["history"]), 3)

    def test_concurrent_exact_request_commits_once(self):
        command = self.h.command("REQUESTED")
        with ThreadPoolExecutor(2) as jobs:
            replies = list(jobs.map(lambda _: self.h.api.execute(command, self.h.tokens["custodian"]), range(2)))
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(len(self.h.api.readback(self.h.audit)["history"]), 1)

    def test_partial_rollback_detected_and_three_way_rollback_is_unknown(self):
        old_central = self.h.db.with_suffix(".old.sqlite")
        old_witness = self.h.witness.with_suffix(".old.sqlite")
        old_journal = self.root / "srl-old.sqlite"
        journal = self.root / "srl.sqlite"
        client = TransferClient(self.h.api, journal)
        shutil.copyfile(self.h.db, old_central)
        shutil.copyfile(self.h.witness, old_witness)
        shutil.copyfile(journal, old_journal)
        first, _ = self.h.advance("REQUESTED", client=client)
        with self.assertRaisesRegex(Hold, "REGISTRY_ROLLBACK_OR_CHECKPOINT_DIVERGENCE"):
            Authority(old_central, self.h.witness).readback(self.h.audit)
        self.assertEqual(Authority(self.h.db, old_witness).readback(self.h.audit)["external_checkpoint"], "PENDING")
        rolled = Authority(old_central, old_witness)
        self.assertEqual(rolled.readback(self.h.audit)["external_checkpoint"], "MATCHED")
        self.assertEqual(rolled.lookup(first, self.h.audit), {"status": "UNKNOWN"})
        with closing(sqlite3.connect(old_journal)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM intents").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
