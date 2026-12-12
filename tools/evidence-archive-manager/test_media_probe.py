from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from media_probe import ARCHIVE, RECORD, check, create


class SyntheticMediaProbeTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        first = create(self.root)
        self.probe = Path(first["testFolder"])
        self.outside_receipt = self.root / "independent.json"
        self.outside_receipt.write_bytes((self.probe / RECORD).read_bytes())

    def test_round_trip_and_new_folder_avoid_overwrite(self):
        first = (self.probe / ARCHIVE).read_bytes()
        second = create(self.root)
        self.assertNotEqual(second["testFolder"], str(self.probe))
        self.assertEqual((self.probe / ARCHIVE).read_bytes(), first)
        result = check(self.probe, self.outside_receipt)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["observation"]["effectiveOwnerOnlyACL"], "UNKNOWN")

    def test_unreachable_missing_and_corrupt_are_separate(self):
        self.assertEqual(check(self.root / "absent", self.outside_receipt)["status"], "BLOCKED")
        (self.probe / ARCHIVE).unlink()
        self.assertIn("missing", check(self.probe, self.outside_receipt)["reason"])
        (self.probe / ARCHIVE).write_bytes(b"synthetic bad ZIP")
        self.assertIn("not a readable ZIP", check(self.probe, self.outside_receipt)["reason"])


if __name__ == "__main__":
    unittest.main()
