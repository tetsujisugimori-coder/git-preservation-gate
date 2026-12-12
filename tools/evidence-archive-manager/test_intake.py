"""Contract checks for synthetic intake, with untouched originals on failure."""
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import BadZipFile, ZipFile

import intake
import journal

ON = date(2026, 12, 13)
CLAIM = {"status": "PASS", "source": "synthetic:record", "effectiveOn": "2026-12-12", "expires": "2027-12-31"}
FAULT_OBSERVATION = {"source": "synthetic:domain", "observedAt": "2026-12-13T08:00:00+09:00",
                     "observationStatus": "PASS"}


def fixture(source):
    """Synthetic benchmark fixture for any known regular ZIP."""
    observed = intake._zip(source)
    return {
        "mode": "synthetic",
        "evidence": {
            "id": "e-1", "caseId": "case-1", "project": "Pilot", "repo": "person/pilot",
            "runId": "11111", "attempt": 1, "artifactId": "33", "kind": "ARTIFACT",
            "head": "a" * 40, "tree": "b" * 40, "format": "ZIP", "size": observed["size"],
            "sha256": observed["sha256"], "class": "C1", "classSource": "synthetic:class",
            "importance": "GENERAL", "purpose": "LONG_RETENTION", "source": "synthetic:run",
            "provenance": "DIRECT", "provenanceSource": "synthetic:provenance",
        },
        "store": {
            "id": "store-1", "regionId": "area-1", "conditions": "version-1", "state": "CONNECTED",
            "access": {"ownerOnly": True, "principal": "owner", "source": "synthetic:access",
                       "observedAt": "2026-12-13T08:00:00+09:00"},
            "capacity": {"total": max(100_000, observed["size"] * 10), "used": 1000, "scope": "account",
                         "source": "synthetic:capacity", "basis": "MEASURED", "observedAt": "2026-12-13T08:00:00+09:00"},
        },
        "certificate": dict(CLAIM, id="cert-1", storeId="store-1", regionId="area-1",
                            conditions="version-1", projects=["Pilot"], classes=["C1"],
                            purposes=["LONG_RETENTION"], operations=["save", "retain"],
                            minimumRetentionDays=365, longRetention=True, allowsSameOwnerCredential=True,
                            standardNewSave=True),
        "saver": dict(actor="writer", session="write-session", execution="write-run",
                      workspace="write-area", principal="owner", credential="owner-credential"),
        "target": {"objectId": "copy-1.zip", "regionId": "area-1",
                   "locator": "synthetic:restore", "treatment": "SAVE_NEW"},
        "retention": {"until": "2027-12-31", "managedBy": "owner", "source": "synthetic:retention"},
        "standard": dict(CLAIM, id="standard-1", certificationIds=["cert-1"], classes=["C1"],
                         purposes=["LONG_RETENTION"], waivesIndividualApproval=True),
    }


def readback(plan, context):
    return {
        "planId": plan["id"], "evidenceId": context["evidence"]["id"], "storeId": context["store"]["id"],
        "objectId": context["target"]["objectId"], "regionId": context["target"]["regionId"],
        "actor": "reviewer", "session": "review-session", "execution": "review-run",
        "workspace": "review-area", "credential": "owner-credential", "direct": True,
        "status": "PASS", "bytesEqual": True, "formatStatus": "PASS",
        "source": "synthetic:direct-read", "savedSource": "synthetic:save-record",
        "savedAt": "2026-12-13T08:01:00+09:00", "observedAt": "2026-12-13T08:02:00+09:00",
    }


class IntakeContract(unittest.TestCase):
    def setUp(self):
        self.dir = TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name).resolve()
        self.original = self.path / "source.zip"
        self.restored = self.path / "readback.zip"
        with ZipFile(self.original, "w") as archive:
            archive.writestr("known.txt", "synthetic evidence")
        self.restored.write_bytes(self.original.read_bytes())
        self.context = fixture(self.original)

    def confirm(self, plan=None, verification=None, *, on=ON):
        plan = plan or intake.make_plan(self.context, self.original, ON)
        return intake.confirm(self.context, self.original, self.restored, plan,
                              verification or readback(plan, self.context), on)

    def test_valid_ordinary_route_and_repeat_are_registerable(self):
        self.assertEqual(intake.assess_permission(self.context, ON)["route"], "STANDARD")
        first, repeated = self.confirm(), self.confirm()
        self.assertEqual(first, repeated)
        self.assertEqual(first["verification"]["zipStatus"], "PASS")
        self.assertEqual(first["formal_preservation"], "NOT_ASSESSED")
        path = self.path / "journal.sqlite"
        raw = journal.encode(first)
        for _ in range(2):
            self.assertEqual(journal.register(path, raw, journal.digest(raw)), first["copy_id"])
        changed = journal.encode(dict(first, name="other claim"))
        with self.assertRaisesRegex(ValueError, "different receipt"):
            journal.register(path, changed, journal.digest(changed))
        idempotent_bytes = journal.inspect(path, first["copy_id"])["receipt"]
        self.assertEqual(idempotent_bytes, first)

    def test_affirmative_case_authority_required_when_standard_draft(self):
        self.context["standard"]["status"] = "HOLD"
        with self.assertRaisesRegex(intake.Hold, "individual_approval_required"):
            self.confirm()
        self.context["approval"] = dict(CLAIM, id="owner-case", caseId="case-1", evidenceIds=["e-1"],
                                        certificationIds=["cert-1"], purposes=["LONG_RETENTION"])
        self.assertEqual(self.confirm()["contract"], "owner-case")
        self.context["approval"]["caseId"] = "another-case"
        with self.assertRaisesRegex(intake.Hold, "individual_approval_required"):
            self.confirm()

    def test_recognition_must_allow_standard_new_save(self):
        del self.context["certificate"]["standardNewSave"]
        with self.assertRaisesRegex(intake.Hold, "individual_approval_required"):
            self.confirm()

    def test_explicit_adverse_independent_observation_blocks_matched_bytes(self):
        plan = intake.make_plan(self.context, self.original, ON)
        for field, replacement in (("status", "FAIL"), ("bytesEqual", False), ("formatStatus", "FAIL"),
                                   ("direct", False)):
            with self.subTest(field=field):
                verification = dict(readback(plan, self.context), **{field: replacement})
                with self.assertRaisesRegex(intake.Hold, "whole-byte and format"):
                    self.confirm(plan, verification)

    def test_owner_snapshot_and_draft_can_never_confer_live_authority(self):
        self.context["mode"] = "owner"
        decision = intake.assess_permission(self.context, ON)
        self.assertIn("live_authority_not_established", decision["reasons"])
        with self.assertRaisesRegex(intake.Hold, "live_authority_not_established"):
            self.confirm()

    def test_no_off_scope_uncertain_offline_or_projected_full(self):
        for section, key, value, reason in (
            ("certificate", "projects", ["another"], "certification_scope"),
            ("certificate", "operations", ["receive"], "certification_scope"),
            ("certificate", "expires", "2026-12-12", "certification_scope"),
            ("evidence", "class", "CU", "unconfirmed_classification"),
            ("evidence", "provenance", "UNKNOWN", "unconfirmed_provenance"),
            ("store", "state", "OFFLINE", "store_not_connected"),
            ("store", "access", {}, "owner_only_access"),
            ("store", "capacity", {}, "capacity_unknown"),
            ("store", "capacity", dict(self.context["store"]["capacity"], total=100, used=99), "capacity_"),
            ("target", "regionId", "another", "unconfirmed_target"),
            ("retention", "until", "2026-12-25", "retention_management"),
        ):
            with self.subTest(section=section, key=key, value=value):
                candidate = deepcopy(self.context)
                candidate[section][key] = value
                decision = intake.assess_permission(candidate, ON)
                self.assertEqual(decision["status"], "HOLD")
                self.assertIn(reason, " ".join(decision["reasons"]))

    def test_confirm_refuses_changed_target_and_access_revalidation(self):
        plan = intake.make_plan(self.context, self.original, ON)
        self.context["target"]["objectId"] = "replacement"
        with self.assertRaisesRegex(intake.Hold, "state changed"):
            self.confirm(plan)
        self.context["store"]["access"]["ownerOnly"] = False
        with self.assertRaisesRegex(intake.Hold, "owner_only_access"):
            self.confirm(plan)

    def test_altered_retrieved_missing_source_and_fake_independence(self):
        plan = intake.make_plan(self.context, self.original, ON)
        with ZipFile(self.restored, "w") as archive:
            archive.writestr("known.txt", "different bytes")
        with self.assertRaisesRegex(intake.Hold, "retrieved bytes"):
            self.confirm(plan)
        self.restored.write_bytes(self.original.read_bytes())
        unverifiable = dict(readback(plan, self.context), actor="writer")
        with self.assertRaisesRegex(intake.Hold, "separate actor"):
            self.confirm(plan, unverifiable)
        self.original.unlink()
        with self.assertRaisesRegex(intake.Hold, "raw byte comparison failed"):
            self.confirm(plan)

    def test_existing_copy_preserves_old_timestamp_with_explicit_claim(self):
        plan = intake.make_plan(self.context, self.original, ON)
        old = dict(readback(plan, self.context), savedAt="2026-12-11T08:01:00+09:00")
        with self.assertRaisesRegex(intake.Hold, "timestamps"):
            self.confirm(plan, old)
        old["inPlace"] = True
        with self.assertRaisesRegex(intake.Hold, "timestamps"):
            self.confirm(plan, old)
        self.context["target"]["treatment"] = "ADOPT_EXISTING"
        self.context["approval"] = dict(CLAIM, id="adopt-copy", caseId="case-1", evidenceIds=["e-1"],
                                        certificationIds=["cert-1"], purposes=["LONG_RETENTION"])
        plan = intake.make_plan(self.context, self.original, ON)
        self.assertEqual(self.confirm(plan, dict(old, planId=plan["id"]))["verification"]["savedAt"], old["savedAt"])

    def test_same_byte_input_with_changed_run_gets_distinct_identity(self):
        first = self.confirm()
        self.context["evidence"]["runId"] = "11112"
        later = self.confirm()
        self.assertEqual(later["sha256"], first["sha256"])
        self.assertNotEqual(later["copy_id"], first["copy_id"])

    def test_local_save_is_scoped_and_cannot_replace(self):
        self.context["store"].update(provider="LOCAL", localRoot=str(self.path))
        target = self.path / self.context["target"]["objectId"]
        self.context["target"]["locator"] = target.as_uri()
        plan = intake.make_plan(self.context, self.original, ON)
        self.assertEqual(intake.save_local(self.context, self.original, plan, ON), target)
        with self.assertRaises(FileExistsError):
            intake.save_local(self.context, self.original, plan, ON)
        self.assertEqual(target.read_bytes(), self.original.read_bytes())
        self.assertEqual(list(self.path.glob(".eam-intake-*")), [])

    def test_corrupt_zip_cannot_be_planned_even_with_correct_hash(self):
        self.original.write_bytes(b"not a zip")
        self.context["evidence"].update(size=9, sha256=journal.digest(b"not a zip"))
        with self.assertRaises(BadZipFile):
            intake.make_plan(self.context, self.original, ON)

    def test_fault_domain_is_threat_specific(self):
        left = dict(FAULT_OBSERVATION, provider="Drive", account="owner", device="Windows", media="internal",
                    filesystem="fs1", credential="session", connected=True, sync_group="sync",
                    account_dependency="sso-a")
        different_area = dict(left, area="subfolder2")
        self.assertEqual(set(intake.compare_domains(left, different_area, ON).values()), {"SHARED"})
        external = dict(left, media="external", filesystem="fs2", sync_group=None, sync_isolated=True)
        connected = intake.compare_domains(left, external, ON)
        self.assertEqual(connected["ransomware"], "SHARED")
        self.assertEqual(connected["media_failure"], "INDEPENDENT")
        self.assertEqual(connected["sync_propagation"], "INDEPENDENT")
        separate_offline = dict(external, connected=False, offline_isolated=True)
        self.assertEqual(intake.compare_domains(left, separate_offline, ON)["ransomware"], "INDEPENDENT")
        self.assertEqual(set(intake.compare_domains(left, {}, ON).values()), {"UNKNOWN"})

    def test_different_providers_can_share_identity_and_unproven_ids_are_unknown(self):
        left = dict(FAULT_OBSERVATION, provider="first", account="first-account", account_dependency="sso",
                    credential="secret-1")
        right = dict(FAULT_OBSERVATION, provider="second", account="second-account", account_dependency="sso",
                     credential="secret-2")
        verified = intake.compare_domains(left, right, ON)
        self.assertEqual(verified["provider_outage"], "INDEPENDENT")
        self.assertEqual(verified["account_lockout"], "SHARED")
        self.assertEqual(verified["credential_compromise"], "SHARED")
        candidate = dict(right, source=None)
        left_isolated = dict(left, account_dependency=None, account_isolated=True, sync_isolated=True)
        self.assertEqual(set(intake.compare_domains(left_isolated, candidate, ON).values()), {"UNKNOWN"})
        self.assertEqual(intake.compare_domains(left, dict(right, observedAt="2028-01-01T00:00:00Z"), ON)["provider_outage"], "UNKNOWN")

    def test_important_needs_case_and_independently_retrieved_secondary(self):
        item = self.context["evidence"]
        item["importance"] = "IMPORTANT"
        self.assertIn("individual_approval_required", intake.assess_permission(self.context, ON)["reasons"])
        self.context["approval"] = dict(CLAIM, id="owner-case", caseId="case-1", evidenceIds=["e-1"],
                                        certificationIds=["cert-1"], purposes=["LONG_RETENTION"])
        self.assertIn("distinct_failure_domain", intake.assess_permission(self.context, ON)["reasons"])
        self.context["certificate"]["requiredFailureThreats"] = ["provider_outage", "media_failure", "sync_propagation"]
        self.context["store"]["fault_profile"] = dict(FAULT_OBSERVATION, provider="Drive", media="cloud", sync_group="sync")
        second = deepcopy(self.context["store"])
        second.update(id="store-2", regionId="area-2",
                      fault_profile=dict(FAULT_OBSERVATION, provider="local-PC", media="SSD", sync_isolated=True))
        cert = dict(self.context["certificate"], id="cert-2", storeId="store-2", regionId="area-2")
        meta = readback({"id": "recorded-plan"}, self.context)
        observed = dict(meta, **{field: item[field] for field in (*intake.FIXED, "sha256", "size")})
        observed.update(storeId="store-2", regionId="area-2", objectId="copy-2",
                        status="PASS", bytesEqual=True, formatStatus="PASS")
        self.context["secondary"] = {
            "store": second, "certificate": cert, "retention": deepcopy(self.context["retention"]),
            "saver": dict(self.context["saver"], source="synthetic:second-save"), "verification": observed,
        }
        self.assertEqual(self.confirm()["contract"], "owner-case")
        for field, replacement in (
            ("runId", "other-run"), ("bytesEqual", False), ("formatStatus", "UNKNOWN"),
            ("actor", "writer"), ("direct", False), ("regionId", "incorrect"),
        ):
            with self.subTest(field=field):
                candidate = deepcopy(self.context)
                candidate["secondary"]["verification"][field] = replacement
                self.assertIn("distinct_failure_domain", intake.assess_permission(candidate, ON)["reasons"])
        self.context["secondary"]["store"]["fault_profile"]["source"] = None
        self.assertIn("distinct_failure_domain", intake.assess_permission(self.context, ON)["reasons"])
        self.context["secondary"]["store"]["fault_profile"]["source"] = "synthetic:domain"
        self.context["secondary"]["retention"]["until"] = "2026-12-31"
        self.assertIn("distinct_failure_domain", intake.assess_permission(self.context, ON)["reasons"])


if __name__ == "__main__":
    unittest.main()
