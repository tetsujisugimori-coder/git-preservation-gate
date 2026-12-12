import copy
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from operations import import_n3, import_workbench, make_view, verify_public_view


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

    def test_formal_preservation_and_automatic_hold_coexist(self):
        item = self.data["evidence"][0]
        verification = self.data["verifications"][0]
        verification.pop("session")
        item.update(
            preservation={"status": "PASS", "source": "approved receipt"},
            provenance={"status": "PARTIAL", "source": "origin receipt", "detail": "restore route only"},
            workingClassification="C1",
            classificationSource="classification report",
            restore={"status": "PASS", "source": "restore receipt"},
            independentReview={"status": "PASS", "source": "independent report"},
        )
        view = self.view()
        case = view["cases"][0]
        self.assertEqual((case["recordedPreservation"], case["automaticCheck"], case["preservation"]),
                         ("PASS", "HOLD", "HOLD"))
        entry = view["evidence"][0]
        axes = entry["axes"]
        self.assertEqual(axes["identity"]["status"], "PASS")
        self.assertEqual(axes["integrity"]["status"], "PASS")
        self.assertEqual(axes["preservation"]["status"], "PASS")
        self.assertEqual(axes["provenance"]["status"], "PARTIAL")
        self.assertEqual(axes["classification"]["status"], "C1")
        self.assertEqual(axes["restore"]["status"], "PASS")
        self.assertEqual(axes["independentReview"]["status"], "PASS")
        self.assertEqual(axes["automaticCheck"]["status"], "HOLD")
        self.assertIn("照合側のセッション識別記録を確認する", entry["automaticActions"])
        self.assertNotIn("session", verification)

    def test_invalid_binding_cannot_borrow_receipt_observations(self):
        item = self.data["evidence"][0]
        verification = self.data["verifications"][0]
        self.data["verifications"].append({**verification, "id": "other-run-verification", "evidenceId": "another-evidence"})
        item["verificationId"] = "other-run-verification"
        entry = self.view()["evidence"][0]
        self.assertEqual(entry["status"], "FAIL")
        for axis in ("retrieval", "identity", "integrity"):
            self.assertEqual(entry["axes"][axis]["status"], "UNKNOWN")

    def test_identity_format_and_certification_are_independent(self):
        verification = self.data["verifications"][0]
        verification["sha256"] = "d" * 64
        self.data["evidence"][0].update(workingClassification="CU")
        axes = self.view()["evidence"][0]["axes"]
        self.assertEqual(axes["identity"]["status"], "FAIL")
        self.assertEqual(axes["integrity"]["status"], "PASS")
        self.assertEqual(axes["classification"]["status"], "CU")
        self.data["stores"][0]["state"] = "OFFLINE"
        axes = self.view()["evidence"][0]["axes"]
        self.assertEqual(axes["retrieval"]["status"], "BLOCKED")
        self.assertEqual(axes["eligibility"]["status"], "HOLD")
        self.assertNotEqual(axes["existence"]["status"], "MISSING")

    def test_verification_of_same_bytes_from_other_run_stays_distinct(self):
        verification = self.data["verifications"][0]
        verification["runId"] = "another-run"
        entry = self.view()["evidence"][0]
        self.assertEqual(entry["axes"]["identity"]["status"], "PASS")
        self.assertEqual(entry["axes"]["automaticCheck"]["status"], "FAIL")

    def test_unresolved_classification_holds_automatic_scope(self):
        self.data["evidence"][0]["workingClassification"] = "CU"
        entry = self.view()["evidence"][0]
        self.assertEqual(entry["axes"]["automaticCheck"]["status"], "HOLD")
        self.assertIn("未確定の情報分類", entry["axes"]["automaticCheck"]["detail"])

    def test_deadline_keeps_timezone_and_managed_purpose(self):
        self.data["deadlines"][0].update(expiresAt="2026-12-12T18:17:55+00:00", date=None)
        deadlines = self.view()["deadlines"]
        self.assertEqual(deadlines[0]["date"], "2026-12-13")
        self.assertEqual(deadlines[0]["expiresAt"], "2026-12-12T18:17:55+00:00")
        self.assertEqual(deadlines[0]["expiresAtJst"], "2026-12-13T03:17:55+09:00")
        self.assertEqual(deadlines[-1]["kind"], "認定有効期限")
        deadline = make_view(self.data, date(2026, 12, 13))["deadlines"][0]
        self.assertEqual(deadline["status"], "DUE_TODAY")
        self.assertEqual(deadline["expiresAt"], deadlines[0]["expiresAt"])
        for receipt_date, expected in (("2026-12-12T17:30:00Z", "COMPLETED"),
                                       ("2026-12-12T20:30:00Z", "COMPLETED_LATE"),
                                       ("2026-12-13", "COMPLETED_TIME_UNKNOWN")):
            self.data["deadlines"][0].update(completedOn=receipt_date, source="fixed receipt")
            completed = make_view(self.data, date(2026, 12, 13))["deadlines"][0]
            self.assertEqual((completed["status"], completed["completedOn"]), (expected, "2026-12-13"))

    def test_domain_pair_never_infers_independence_before_observation(self):
        for store in self.data["stores"]:
            store["fault_profile"] = {
                "provider": "same-provider", "account": "same-account",
                "observationStatus": "PASS", "source": "synthetic source",
                "observedAt": "2026-12-13T01:00:00+09:00",
            }
        first, second = self.data["stores"]
        self.data["failureComparisons"] = [{"id": "pair", "leftStoreId": first["id"], "rightStoreId": second["id"]}]
        before = self.view()["failureComparisons"][0]["assessments"]
        after = make_view(self.data, date(2026, 12, 13))["failureComparisons"][0]["assessments"]
        self.assertEqual(before["provider_outage"], "UNKNOWN")
        self.assertEqual(after["provider_outage"], "SHARED")
        self.assertNotEqual(after["account_lockout"], "INDEPENDENT")

    def test_public_generation_refuses_owner_data_and_private_references(self):
        verify_public_view(self.view())
        self.data["mode"] = "owner"
        with self.assertRaisesRegex(ValueError, "合成台帳"):
            verify_public_view(self.view())
        self.data["mode"] = "synthetic"
        private = ("https://drive.google.com/drive/u/0/folders/example", "https://chatgpt.com/library?file_id=libfile_test",
                   r"C:\Users\synthetic\test", "Bearer forbiddenMockExample123",
                   "file:///tmp/synthetic-owner-only.zip", r"\\server\private\data.zip")
        for address in private:
            self.data["receipts"][0]["locator"] = address
            with self.subTest(address=address), self.assertRaisesRegex(ValueError, "本人用参照"):
                verify_public_view(self.view())
        self.data["receipts"][0]["locator"] = "https://example.com"
        for key in ("rawLocator", "driveFileId", "ownerOnly", "object_id"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "本人用参照"):
                self.data["evidence"][0][key] = "sensitive mock field"
                verify_public_view(self.view())
            self.data["evidence"][0].pop(key)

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
