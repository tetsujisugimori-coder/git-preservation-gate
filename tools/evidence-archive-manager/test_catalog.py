import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from catalog import csv_cell, import_n2, link, render, validate, write_catalog


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(Path(__file__).with_name("example.catalog.json").read_text(encoding="utf-8"))

    def test_observation_boundaries_and_status(self):
        page = render(self.data, date(2026, 12, 10))
        self.assertIn("オフライン", page)
        self.assertNotIn("欠損の報告あり", page)
        self.assertIn("同名異内容", page)
        self.assertIn("同一内容候補", page)
        self.assertIn("2027-01-05", page)
        self.assertIn("344,000,000 B", page)

    def test_collision_blocks_migration(self):
        self.data["copies"][2].update(sha256="a" * 64, size=2)
        page = render(self.data, date(2026, 12, 10))
        self.assertIn("サイズ矛盾", page)
        self.assertNotIn("元ファイルの個別判断後の見込", page)

    def test_device_references(self):
        self.data["stores"][-1]["media_id"] = "unknown"
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_cannot_assume_recognition(self):
        self.data["stores"][0]["certification"] = "RECOGNIZED"
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_duplicate_purpose_is_rejected(self):
        original = self.data["recognitions"][0]
        self.data["recognitions"].append(dict(original, recognition_id="duplicate", status="HOLD"))
        with self.assertRaisesRegex(ValueError, "複数の現行判定"):
            validate(self.data)

    def test_conflicting_evidence_identity_is_rejected(self):
        self.data["copies"][1]["sha256"] = "c" * 64
        with self.assertRaises(ValueError):
            validate(self.data)

    def test_missing_recognition_ref_blocks_retrieved_label(self):
        self.data["copies"][0]["readback_ref"] = "  "
        page = render(self.data, date(2026, 12, 10))
        self.assertNotIn("元ファイルの個別判断後の見込", page)
        self.assertIn("取得未確認", page)

    def test_write_new_only_and_receipts_are_drafts(self):
        with tempfile.TemporaryDirectory() as temporary:
            out = Path(temporary) / "catalog"
            page = write_catalog(self.data, out)
            self.assertTrue(page.is_file())
            receipts = json.loads((out / "receipt-drafts.json").read_text(encoding="utf-8"))
            self.assertTrue(all(x["receipt_status"] == "DRAFT" for x in receipts))
            with self.assertRaises(FileExistsError):
                write_catalog(self.data, out)

    def test_export_escapes(self):
        self.assertEqual(link("javascript:alert(1)", "<script>"), "&lt;script&gt;")
        self.assertEqual(link("https://hidden@example.com", "a"), "a")
        self.assertEqual(csv_cell(" =1+1"), "' =1+1")

    def test_mobile_cards_include_filter_values_and_escape(self):
        self.data["copies"][0].update(retain_until="2026-12-01",
                                      next_action="<script>private</script>",
                                      receipt_url="javascript:alert(1)")
        page = render(self.data, date(2026, 12, 11))
        self.assertIn('data-store="space" data-deadline="expired"', page)
        self.assertIn("&lt;script&gt;private&lt;/script&gt;", page)
        self.assertNotIn("javascript:alert(1)", page)
        for copy in self.data["copies"]:
            copy["project"] = "A  B"
        self.assertIn('value="A  B"', render(self.data))

    def test_future_verification_and_offline_volume_do_not_count(self):
        copy = self.data["copies"][0]
        copy["last_verified_at"] = "2099-01-01T00:00:00Z"
        page = render(self.data, date(2026, 12, 11))
        self.assertIn("未来の照合日時・要確認", page)
        self.assertNotIn('data-verified="yes"', page)
        store = next(row for row in self.data["stores"] if row["store_id"] == copy["store_id"])
        store["volume_id"] = self.data["volumes"][0]["volume_id"]
        copy["last_verified_at"] = "2026-12-09T00:00:00Z"
        self.assertNotIn('data-verified="yes"', render(self.data, date(2026, 12, 11)))

    def test_volume_requires_valid_media_and_restore_evidence(self):
        volume = self.data["volumes"][0]
        volume.update(effective_bytes=100, used_bytes=22, free_bytes=97)
        with self.assertRaisesRegex(ValueError, "実効容量"):
            validate(self.data)
        volume["free_bytes"] = 60
        volume["restore_status"] = "PASS"
        with self.assertRaisesRegex(ValueError, "復元日時"):
            validate(self.data)
        volume.update(restore_ref="fixture", last_restored_at="2026-12-11T00:00:00Z")
        validate(self.data)
        volume["media_id"] = "ssd-01"
        self.data["stores"][-2]["media_id"] = "pc-disk"
        with self.assertRaisesRegex(ValueError, "媒体が不一致"):
            validate(self.data)

    def test_n2_import_is_metadata_only(self):
        source = json.loads(Path(__file__).with_name("example.snapshots.json").read_text(encoding="utf-8"))
        mapped = import_n2(source)
        self.assertTrue(mapped["copies"])
        self.assertTrue(all(c["role"] == "UNKNOWN" for c in mapped["copies"]))
        self.assertNotIn("取得・照合記録あり", render(mapped))

    def test_n2_reused_external_reference_remains_display_only(self):
        digest = "b" * 64
        source = {"snapshots": []}
        for store, extra in (("DRIVE", {"repo": "known"}), ("SPACE", {})):
            row = {"object_id": "fixture", "name": "evidence.zip", "size": 8,
                   "sha256": digest, "evidence_id": "shared-reference", **extra}
            source["snapshots"].append({"store": store, "observed_at": "2026-12-10T00:00:00Z",
                                        "status": "COMPLETE", "used_bytes": None,
                                        "limit_bytes": None, "files": [row]})
        mapped = import_n2(source)
        self.assertEqual(render(mapped).count("shared-reference"), 2)
        self.assertEqual(len({row["evidence_id"] for row in mapped["copies"]}), 2)
