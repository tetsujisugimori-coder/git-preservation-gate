import copy
import json
import tempfile
import unittest
from pathlib import Path

import eam
import snapshots


class SnapshotTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("example.snapshots.json")
        self.conf = json.loads(path.read_text(encoding="utf-8"))

    def test_report_keeps_offline_distinct_and_escapes_text(self):
        with tempfile.TemporaryDirectory() as temp:
            row = self.conf["snapshots"][0]["files"][0]
            row["name"] = "<img src=\"fixture\">"
            html = eam.collect(self.conf, Path(temp)).read_text(encoding="utf-8")
        for expected in ("OFFLINE", "UNKNOWN", "E-001", "&lt;img", "原バイトの再取得は別途確認"):
            self.assertIn(expected, html)
        self.assertNotIn('<img src="fixture">', html)
        self.assertNotIn("ファイル欠損", html)

    def test_duplicate_names_and_cross_store_candidates(self):
        a, b = self.conf["snapshots"]
        row = a["files"][0]
        a["files"].append(dict(row, object_id="other", sha256="f" * 64))
        b["status"] = "PARTIAL"
        b["files"] = [dict(row, object_id="space-a")]
        rows = list(snapshots.external_rows(snapshots.validate([a, b]), []))
        self.assertIn("同名異内容候補", rows[0][-1])
        self.assertNotIn("同一内容候補", rows[1][-1])
        self.assertIn("同一内容候補", rows[2][-1])
        self.assertIn("Drive移行の検討候補", rows[2][-1])

    def test_invalid_snapshot_and_external_verification(self):
        a, b = self.conf["snapshots"]
        row = a["files"][0]
        for invalid in (dict(a, used_bytes=True), dict(a, files=[row, copy.copy(row)]),
                        dict(b, files=[row]), dict(a, files=[dict(row, verification="ref")]),
                        dict(a, files=[dict(row, verification="ref", receipt=" ")]),
                        dict(a, files=[dict(row, evidence_id=" ")])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                snapshots.validate([invalid])

    def test_size_conflict_is_not_a_migration_candidate(self):
        a, b = self.conf["snapshots"]
        b["status"] = "PARTIAL"
        b["files"] = [dict(a["files"][0], size=999)]
        title = list(snapshots.external_rows(snapshots.validate([a, b]), []))[1][-1]
        self.assertEqual(title, "サイズ矛盾")


if __name__ == "__main__":
    unittest.main()
