import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from operations import import_n3, import_workbench, make_view


ROOT = Path(__file__).resolve().parent
DAY = date(2026, 12, 12)


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "ops-example.json").read_text(encoding="utf-8"))

    def view(self):
        return make_view(self.data, DAY)

    def case(self):
        return self.view()["cases"][0]

    def test_reuse_and_separate_axes(self):
        view = self.view()
        self.assertEqual(view["certifications"][0]["impacted"], ["demo-a", "demo-b"])
        self.assertEqual([(row["technical"], row["certification"], row["preservation"], row["acceptance"])
                          for row in view["cases"]],
                         [("PASS", "PASS", "PASS", "HOLD"), ("PASS", "PASS", "HOLD", "NOT_TESTED")])

    def test_recognition_scope_and_expiry(self):
        certificate = self.data["certifications"][0]
        certificate["evidenceIds"] = ["unrelated"]
        self.assertEqual(self.case()["preservation"], "HOLD")
        certificate["expires"] = "2026-12-11"
        self.assertEqual(self.case()["certification"], "EXPIRED")

    def test_acl_destination_change_and_offline(self):
        store = self.data["stores"][0]
        store["conditions"] = "owner-scope-v2"
        self.assertEqual(self.case()["certification"], "HOLD")
        store["conditions"] = "test-scope-v1"
        self.data["receipts"][0]["storeId"] = "test-vault"
        self.assertEqual(self.case()["preservation"], "HOLD")
        self.data["receipts"][0]["storeId"] = "test-cloud"
        store["state"] = "OFFLINE"
        self.assertEqual(self.case()["preservation"], "HOLD")

    def test_capacity_boundaries_and_unknown(self):
        observation = self.data["capacity"][0]
        for percent, expected in ((50, "NORMAL"), (69, "NORMAL"), (70, "CAUTION"),
                                  (84, "CAUTION"), (85, "DISTRIBUTE"), (94, "DISTRIBUTE"),
                                  (95, "STOP_ROUTINE_WRITES"), (100, "STOP_ROUTINE_WRITES")):
            with self.subTest(percent=percent):
                observation["used"] = percent * 10000
                self.assertEqual(self.view()["capacity"][0]["status"], expected)
        observation["used"] = None
        self.assertIsNone(self.view()["capacity"][0]["free"])
        self.assertEqual(self.view()["capacity"][0]["status"], "UNKNOWN")
        self.assertEqual(self.view()["capacity"][1]["status"], "UNKNOWN")

    def test_missing_offline_hash_and_zip(self):
        evidence = self.data["evidence"][0]
        evidence.update(availability="MISSING", availabilitySource="identified inspection")
        self.assertEqual(self.case()["preservation"], "FAIL")
        self.data["stores"][0]["state"] = "OFFLINE"
        self.assertEqual(self.case()["preservation"], "HOLD")
        evidence.pop("availability")
        self.data["stores"][0]["state"] = "CONNECTED"
        verification = self.data["verifications"][0]
        original = copy.deepcopy(verification)
        verification["sha256"] = "b" * 64
        self.assertEqual(self.case()["preservation"], "FAIL")
        verification.update(original, formatStatus="FAIL")
        self.assertEqual(self.case()["preservation"], "FAIL")

    def test_cross_case_references_and_legacy_ci(self):
        self.data["evidence"][0]["caseId"] = "demo-b"
        self.assertEqual(self.case()["preservation"], "FAIL")
        self.data["cases"][0]["ci"]["head"] = "c" * 40
        self.assertEqual(self.case()["ci"], "HOLD")
        self.assertEqual(self.case()["technical"], "PASS")

    def test_independence_and_retention(self):
        verification = self.data["verifications"][0]
        verification["actor"] = self.data["receipts"][0]["actor"]
        self.assertEqual(self.case()["preservation"], "HOLD")
        self.data["verifications"] = []
        self.assertEqual(self.case()["preservation"], "HOLD")
        self.data["verifications"] = [verification]
        verification["actor"] = "reader"
        self.data["receipts"][0]["retainUntil"] = "2026-12-11"
        self.assertEqual(self.case()["preservation"], "HOLD")

    def test_overdue_periodic_check_and_completed_receipt(self):
        deadline = self.data["deadlines"][0]
        deadline["date"] = "2026-12-11"
        self.assertEqual(self.view()["deadlines"][0]["status"], "OVERDUE")
        deadline.update(completedOn="2026-12-10", source="record")
        self.assertEqual(self.view()["deadlines"][0]["status"], "COMPLETED")
        self.assertEqual(self.view()["events"][-1]["status"], "BLOCKED")

    def test_separate_new_outputs_and_safe_inline_data(self):
        self.data["cases"][0]["title"] = "</script><script>alert(1)</script>"
        with tempfile.TemporaryDirectory() as directory:
            source, output = (Path(directory) / file for file in ("model.json", "output.html"))
            raw = json.dumps(self.data)
            source.write_text(raw, encoding="utf-8")
            command = [sys.executable, str(ROOT / "operations.py"), str(source), str(output),
                       "--as-of", DAY.isoformat()]
            subprocess.run(command, check=True, capture_output=True)
            self.assertNotIn("<script>alert(1)</script>", output.read_text(encoding="utf-8"))
            self.assertNotEqual(subprocess.run(command, capture_output=True).returncode, 0)
            self.assertEqual(source.read_text(encoding="utf-8"), raw)
        self.data["cases"][0]["mode"] = "owner"
        with self.assertRaises(ValueError):
            self.view()

    def test_legacy_input_compatibility(self):
        original = json.loads((ROOT / "example.catalog.json").read_text(encoding="utf-8"))
        imported = import_n3(original)
        self.assertEqual(len(imported["legacyCopies"]), len(original["copies"]))
        self.assertNotIn("certifications", imported)
        self.assertEqual(make_view(imported, DAY)["mode"], "owner")
        old = json.loads((ROOT.parent / "review-workbench" / "example.json").read_text(encoding="utf-8"))
        self.assertEqual(import_workbench(old)[0]["preservation"]["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main()
