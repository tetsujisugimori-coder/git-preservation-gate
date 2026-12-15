"""Process and filesystem contrasts for the isolated SQLite ledger."""

from contextlib import closing
from pathlib import Path
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from persistent_ledger import Review, commit, create_synthetic, digest, readback
from generation import Anchor, Version


QUALIFICATION = b"synthetic qualification only"


def reviewed(label, base):
    data = label.encode("ascii")
    return Review("separate demo reviewer", label, digest(data), digest(QUALIFICATION), base), data


def apply(path, label, base, floor, after_write=None):
    receipt, data = reviewed(label, base)
    return commit(path, receipt, data, QUALIFICATION, lambda: [Anchor(floor, "external-fixture", True)],
                  after_write=after_write)


def actor(root, operation, label):
    db = root / "ledger.sqlite"
    version = Version(0, (root / "genesis.txt").read_text(encoding="ascii"))
    if operation == "crash-before-commit":
        apply(db, label, version, version, lambda: os._exit(91))
    elif operation == "commit-then-exit":
        result = apply(db, label, version, version)
        os._exit(92 if result == "COMMITTED" else 93)
    elif operation == "read":
        current, certificate, rows = readback(db)
        print(current.generation, current.sha256, certificate.sha256, rows[0][0], rows[0][2], rows[0][4])
    else:
        print(apply(db, label, version, version))


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory(prefix="eam28-cas-")
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.db = self.root / "ledger.sqlite"
        self.initial = create_synthetic(self.db)
        (self.root / "genesis.txt").write_text(self.initial.sha256, encoding="ascii")

    def child(self, operation, label="demo"):
        return [sys.executable, "-B", str(Path(__file__).resolve()), str(self.root), operation, label]

    def saved(self, label="demo"):
        self.assertEqual(apply(self.db, label, self.initial, self.initial), "COMMITTED")
        return readback(self.db)[0]

    def test_01_normal_update(self):
        current = self.saved()
        generation, certificate, records = readback(self.db)
        self.assertEqual((current, generation, certificate), (current, current, current))
        self.assertEqual((current.generation, len(records), records[0][0], records[0][4]),
                         (1, 1, "demo", "separate demo reviewer"))
        self.assertEqual(records[0][2], digest(b"demo"))
        self.assertEqual(records[0][3], digest(QUALIFICATION))

    def test_02_duplicate_id_and_bytes(self):
        current = self.saved()
        self.assertEqual(apply(self.db, "demo", current, current), "DUPLICATE")
        receipt = Review("reviewer", "new-id", digest(b"demo"), digest(QUALIFICATION), current)
        report = commit(self.db, receipt, b"demo", QUALIFICATION, lambda: [Anchor(current, "outside", True)])
        self.assertEqual(report, "DUPLICATE")
        self.assertEqual(len(readback(self.db)[2]), 1)

    def test_03_two_processes_one_base(self):
        commands = [self.child("write", label) for label in ("alpha", "beta")]
        with subprocess.Popen(commands[0], stdout=subprocess.PIPE, text=True) as first:
            with subprocess.Popen(commands[1], stdout=subprocess.PIPE, text=True) as second:
                outcomes = [worker.communicate(timeout=20)[0].strip() for worker in (first, second)]
                self.assertEqual([first.returncode, second.returncode], [0, 0])
        self.assertCountEqual(outcomes, ["COMMITTED", "CURRENT_AHEAD_OF_INDEPENDENT_ANCHOR"])
        self.assertEqual(len(readback(self.db)[2]), 1)

    def test_04_old_generation_cannot_overwrite(self):
        current = self.saved()
        self.assertEqual(apply(self.db, "older", self.initial, current), "VERSION_CONFLICT")
        self.assertEqual(readback(self.db)[0], current)

    def test_05_generation_change_before_commit(self):
        old_review, data = reviewed("later", self.initial)
        current = self.saved("first")
        self.assertEqual(commit(self.db, old_review, data, QUALIFICATION,
                                lambda: [Anchor(current, "outside", True)]), "VERSION_CONFLICT")

    def test_06_digest_change_at_same_generation(self):
        wrong_base = Version(0, "a" * 64)
        self.assertEqual(apply(self.db, "later", wrong_base, self.initial), "VERSION_CONFLICT")
        self.assertEqual(readback(self.db)[0], self.initial)

    def test_07_interrupted_process_before_commit(self):
        self.assertEqual(subprocess.run(self.child("crash-before-commit"), timeout=20).returncode, 91)
        self.assertEqual(readback(self.db), (self.initial, self.initial, []))
        self.assertEqual(self.saved().generation, 1)

    def test_08_process_exits_after_commit_then_separate_read(self):
        self.assertEqual(subprocess.run(self.child("commit-then-exit"), timeout=20).returncode, 92)
        output = subprocess.check_output(self.child("read"), text=True, timeout=20).strip()
        current = readback(self.db)[0]
        self.assertEqual(output, f"1 {current.sha256} {current.sha256} demo {digest(b'demo')} separate demo reviewer")

    def test_09_path_unavailable_then_returns(self):
        current = self.saved()
        unmounted = self.root / "offline.sqlite"
        self.db.rename(unmounted)
        self.assertEqual(apply(self.db, "new", current, current), "STORE_UNAVAILABLE")
        self.assertFalse(self.db.exists())
        unmounted.rename(self.db)
        self.assertEqual(readback(self.db)[0], current)

    def test_10_ledger_and_certificate_rollback(self):
        copy = self.root / "old.sqlite"
        shutil.copyfile(self.db, copy)
        current = self.saved()
        shutil.copyfile(copy, self.db)
        self.assertEqual(apply(self.db, "next", self.initial, current), "ROLLBACK_DETECTED")
        self.assertEqual(readback(self.db)[0], self.initial)

    def test_11_all_anchors_are_unverifiable(self):
        copy = self.root / "old.sqlite"
        shutil.copyfile(self.db, copy)
        self.saved()
        shutil.copyfile(copy, self.db)
        receipt, data = reviewed("next", self.initial)
        self.assertEqual(commit(self.db, receipt, data, QUALIFICATION,
                                lambda: [Anchor(self.initial, "outside", False)]), "NO_TRUSTED_INDEPENDENT_ANCHOR")
        self.assertEqual(readback(self.db)[0], self.initial)

    def test_12_tampered_record_and_changed_input(self):
        current = self.saved()
        with closing(sqlite3.connect(self.db, isolation_level=None)) as db:
            db.execute("UPDATE records SET reviewer = 'tampered'")
        self.assertEqual(apply(self.db, "new", current, current), "LEDGER_INVALID")
        receipt, data = reviewed("other", current)
        self.assertEqual(commit(self.db, receipt, data + b"extra", QUALIFICATION, lambda: []), "REVIEW_INPUT_CHANGED")

    def test_13_external_anchor_timeout(self):
        receipt, data = reviewed("new", self.initial)

        def disconnected():
            raise OSError("synthetic disconnected source")

        self.assertEqual(commit(self.db, receipt, data, QUALIFICATION, disconnected), "NO_TRUSTED_INDEPENDENT_ANCHOR")
        self.assertEqual(readback(self.db)[0], self.initial)

    def test_14_malformed_or_lazy_anchor_providers(self):
        receipt, data = reviewed("new", self.initial)

        def lazy_disconnection():
            yield Anchor(self.initial, "outside", True)
            raise OSError("source vanished before complete result")

        def malformed_version():
            return [Anchor(Version("0", self.initial.sha256), "outside", True)]

        for provider in (lambda: None, lambda: [None], lazy_disconnection, malformed_version):
            with self.subTest(provider=provider):
                self.assertEqual(commit(self.db, receipt, data, QUALIFICATION, provider),
                                 "NO_TRUSTED_INDEPENDENT_ANCHOR")
        self.assertEqual(readback(self.db)[0], self.initial)


if __name__ == "__main__":
    if len(sys.argv) == 4:
        actor(Path(sys.argv[1]), *sys.argv[2:])
    else:
        unittest.main()
