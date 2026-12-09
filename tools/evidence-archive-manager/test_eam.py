import copy
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from datetime import date
from unittest.mock import patch

import eam


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root = Path(self.t.name).resolve()
        self.source = self.root/"source"
        self.source.mkdir()
        self.state = self.root/"state"
        self.data = self.source/"a.txt"
        self.data.write_bytes(b"abc")
        self.sha = hashlib.sha256(b"abc").hexdigest()
        self.evidence = dict(id="unique",store="ARCHIVE",path="a.txt",repo="test/repo",pr="1",head="1"*40,tree="2"*40,sha256=self.sha,retain_until="2027-12-09")
        self.config = dict(stores=[dict(id="ARCHIVE",root=str(self.source))],evidence=[self.evidence])

    def collect(self):
        return eam.collect(self.config,self.state).read_text(encoding="utf-8")

    def test_hash_known_original_unchanged_history(self):
        for _ in range(2):
            self.assertIn(self.sha,self.collect())
        with closing(sqlite3.connect(self.state/"inventory.sqlite")) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM scans").fetchone()[0],2)
            self.assertEqual(con.execute("SELECT DISTINCT size,sha256 FROM files").fetchall(),[(3,self.sha)])
        self.assertEqual(self.data.read_bytes(),b"abc")
        self.assertEqual(list(self.source.iterdir()),[self.data])

    def test_offline_never_missing(self):
        self.collect()
        self.source.rename(self.root/"gone")
        html=self.collect()
        self.assertIn("接続不能",html)
        self.assertNotIn("ファイル欠損",html)
        self.assertIn("比較なし",html)

    def test_unconfigured_is_not_offline(self):
        self.config["stores"][0]["root"]=""
        report=self.collect()
        self.assertIn("未確認",report)
        self.assertNotIn(">接続不能<",report)

    def test_connected_complete_missing(self):
        self.collect()
        self.data.unlink()
        self.assertIn("ファイル欠損",self.collect())

    def test_partial_never_missing(self):
        self.data.unlink()
        self.evidence["path"]="absent"
        with patch("eam.inventory",return_value=("PARTIAL",{},["permission denied"])):
            report=self.collect()
        self.assertIn("再確認が必要",report)
        self.assertNotIn("ファイル欠損",report)

    def test_same_size_change(self):
        self.collect()
        self.data.write_bytes(b"def")
        report=self.collect()
        self.assertIn("内容不一致",report)
        self.assertIn("内容変更",report)

    @unittest.skipUnless(os.name == "nt", "Windows filename spelling check")
    def test_different_case_is_not_reported_missing(self):
        self.evidence["path"] = "A.TXT"
        self.collect()
        report = self.collect()
        self.assertIn("相対パスの大文字・小文字を再確認", report)
        self.assertNotIn("ファイル欠損", report)

    def test_two_duplicate_types_and_distinct_case_history(self):
        (self.source/"copy").write_bytes(b"abc")
        sub=self.source/"nested"
        sub.mkdir()
        (sub/"a.txt").write_bytes(b"other")
        self.evidence["receipt"]="receipt one"
        self.evidence["verification"]="independent witness one"
        self.config["evidence"].append(dict(self.evidence,id="distinct",pr="2",receipt="receipt two",verification="",retain_until="2030-02-01"))
        report=self.collect()
        for expected in ("同一内容 2件","同名異内容","unique","distinct","receipt one","receipt two","再取得確認済み（外部記録）","2030-02-01"):
            self.assertIn(expected,report)

    def test_date_flag_survives_offline(self):
        self.evidence["retain_until"]="2026-12-09"
        self.assertEqual(eam.status(self.evidence,("OFFLINE",{},False),date(2026,12,9)),("接続不能",["保持期限到達"]))

    def test_escape_rendered_local_metadata(self):
        self.evidence["approval"]='<script>alert("should never render")</script>'
        report=self.collect()
        self.assertNotIn("<script>",report)
        self.assertIn("&lt;script&gt;",report)

    def test_blocks_output_inside_source(self):
        with self.assertRaises(ValueError):
            eam.collect(self.config,self.source/"out")
        self.assertFalse((self.source/"out").exists())

    def test_refuse_existing_unmanaged_output(self):
        self.state.mkdir()
        existing=self.state/"index.html"
        existing.write_bytes(b"independent existing file")
        with self.assertRaises(ValueError):
            self.collect()
        self.assertEqual(existing.read_bytes(),b"independent existing file")

    def test_reject_links(self):
        outside=self.root/"outside"
        outside.write_bytes(b"different")
        try:
            (self.source/"link").symlink_to(outside)
        except OSError:
            self.skipTest("OS does not allow creating symlink")
        code, files, errors=eam.inventory(self.source)
        self.assertEqual(code,"PARTIAL")
        self.assertNotIn("link",files)
        self.assertTrue(errors)

    def test_reject_unsafe_evidence_references(self):
        for mutation in ({"path":"../a.txt"},{"head":"abcd"},{"sha256":"0"},{"receipt":"","verification":"unlinked"},{"retain_until":"2026-02-30"}):
            c=copy.deepcopy(self.config); c["evidence"][0].update(mutation)
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):
                eam.validate(c)

    def test_same_path_replacement_never_missing(self):
        self.collect()
        self.source.rename(self.root/"old")
        self.source.mkdir()
        for _ in range(2):
            report=self.collect()
            self.assertIn("保存先の識別子が初回と異なる",report)
            self.assertNotIn(">ファイル欠損<",report)

    def test_unconfigured_breaks_comparison(self):
        self.collect()
        self.config["stores"][0]["root"]=""
        self.collect()
        self.config["stores"][0]["root"]=str(self.source)
        self.data.unlink()
        report=self.collect()
        self.assertNotIn(">ファイル欠損<",report)
        self.assertIn("比較なし",report)
        self.assertIn("接続試行なし",report)
        self.assertIn(">ファイル欠損<",self.collect())

    def test_online_only_file_attribute_blocks_open(self):
        from types import SimpleNamespace
        for attribute in (0x400,0x1000,0x40000,0x400000):
            with self.subTest(attribute=attribute):
                self.assertTrue(eam.linked(SimpleNamespace(st_mode=0o100600,st_file_attributes=attribute)))
        self.assertFalse(eam.linked(SimpleNamespace(st_mode=0o100600,st_file_attributes=0x20)))

    def test_config_alias_cannot_point_inside_generated_state(self):
        self.state.mkdir()
        config_target=self.state/"index.html"
        config_target.write_bytes(b"existing aliased input")
        alias=self.root/"config-alias.json"
        try:
            alias.symlink_to(config_target)
        except OSError:
            self.skipTest("OS does not allow creating symlink")
        with self.assertRaises(ValueError):
            eam.collect(self.config,self.state,alias)
        self.assertEqual(config_target.read_bytes(),b"existing aliased input")

    def test_reject_registration_without_reference(self):
        self.config["stores"][0]["registration"]="REGISTERED_FOR_USE"
        with self.assertRaises(ValueError):
            self.collect()

    def test_path_change_never_diffed_as_same_storage(self):
        self.collect()
        other=self.root/"other"
        other.mkdir()
        self.config["stores"][0]["root"]=str(other)
        report=self.collect()
        self.assertIn("比較なし",report)
        self.assertNotIn("<td>欠損</td>",report)


if __name__=="__main__":
    unittest.main()
