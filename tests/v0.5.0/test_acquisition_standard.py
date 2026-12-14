"""Check the acquisition procedure and its public casebook at the PR checkout."""

from pathlib import Path
import re
import unittest
from urllib.parse import urlparse


OPERATIONS = Path(__file__).resolve().parents[2] / "docs" / "operations"
STANDARD = OPERATIONS / "EAM-25-Acquisition-Standard.md"
CASEBOOK = OPERATIONS / "EAM-25-Preservation-Casebook.md"

CONTROLS = (
    ("repo・Run ID・attempt", "workflow", "必要job"),
    ("対象HEAD・実checkout", "期待HEAD/tree", "UNKNOWN"),
    ("認証・実効権限", "実効読取", "認可範囲"),
    ("公式取得経路", "公式UI", "公式REST"),
    ("取得完了", "隔離作業域", "原ファイル受領"),
    ("サイズ・SHA-256・ZIP構造・CRC", "全エントリー", "job収録"),
    ("分類", "機密性", "HOLD"),
    ("認定先の適格範囲", "有効な認定票", "共有設定"),
    ("容量・保持", "80%以上", "90%以上"),
    ("正式保存操作", "新規保存", "既存受領票"),
    ("別担当の直接再取得", "別担当", "確定ID"),
    ("全バイト照合", "取得時の原物", "全バイト比較UNKNOWN"),
    ("受領票", "復元参照", "証拠ID"),
    ("EAM登録候補", "独立世代下限", "確定対象の同一性"),
    ("正式判定", "台帳登録が必須", "NOT_TESTED"),
)

CASES = {
    "49229629443": ("FAIL", 109766, 33, 0),
    "49230366648": ("FAIL", 111029, 34, 1),
    "49230366651": ("PASS", 106325, 32, 1),
    "49230822454": ("PASS", 110406, 35, 2),
    "49230822435": ("PASS", 106388, 32, 2),
}

PUBLIC_HOSTS = {"github.com", "docs.github.com"}
PRIVATE_MARKERS = re.compile(
    r"drive\.google\.com|libfile[-_]|[/\\]Users[/\\]"
    r"|Authorization:\s*(?:Bearer|token)\b|\bgh[pousr]_[A-Za-z0-9]{16,}"
    r"|[?&](?:X-Amz-Signature|X-Goog-Signature|sig|access_token)=",
    re.IGNORECASE,
)


def table_section(text, heading):
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def read_controls(text):
    return re.findall(
        r"^\|\s*([0-9]+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|$",
        table_section(text, "15項目の照合票"),
        flags=re.MULTILINE,
    )


def read_cases(text):
    return re.findall(
        r"^###\s+([0-9]+)\s+/\s+attempt\s+([0-9]+)\s+[^\n]*\n(.*?)(?=^### |\Z)",
        table_section(text, "5件の事例別原票突合"),
        flags=re.MULTILINE | re.DOTALL,
    )


class AcquisitionStandardContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.standard = STANDARD.read_text(encoding="utf-8")
        cls.casebook = CASEBOOK.read_text(encoding="utf-8")

    def test_control_order_and_substance(self):
        controls = read_controls(self.standard)
        self.assertEqual([int(number) for number, _, _ in controls], list(range(1, 16)))
        for (number, actual_label, evidence), (expected_label, *terms) in zip(
            controls, CONTROLS, strict=True
        ):
            with self.subTest(control=number):
                self.assertEqual(actual_label, expected_label)
                for term in terms:
                    self.assertIn(term, evidence)

    def test_scope_and_enactment_gates(self):
        self.assertIn("`GPG-CI-LOG-ACQUISITION` v1.0.0", self.standard)
        targets = table_section(self.standard, "対象")
        for term in ("Level 1", "非機密一般CI", "分類未確定", "例外審査"):
            self.assertIn(term, targets)
        for term in ("70%注意", "85%分散検討", "95%緊急以外停止"):
            self.assertIn(term, self.standard)
        failures = table_section(self.standard, "失敗・中断と再実行")
        for term in ("匿名403は原物失効UNKNOWN", "ZIP破損", "取得期限不明", "上書きしない"):
            self.assertIn(term, failures)
        enactment = table_section(self.standard, "採用・適用・改定")
        for term in ("最終HEAD/tree", "正式CI", "独立技術審査", "原証拠の保全", "mainへ統合"):
            self.assertIn(term, enactment)

    def test_casebook_roster_and_receipt_identity(self):
        cases = read_cases(self.casebook)
        self.assertCountEqual([run for run, _, _ in cases], CASES.keys())
        versions = {}
        hashes = set()
        for run, attempt, body in cases:
            with self.subTest(run=run):
                ci, size, crc, revision = CASES[run]
                self.assertEqual(attempt, "1")
                self.assertIn(f"| CI | {ci}。", body)
                self.assertRegex(body, r"\| 実checkout \| 3/3。")
                commit = re.search(
                    r"実checkout `([a-f0-9]{40})`、tree `([a-f0-9]{40})`", body
                )
                self.assertIsNotNone(commit)
                self.assertEqual(versions.setdefault(revision, commit.groups()), commit.groups())
                digest = re.search(
                    rf"{size:,} B、SHA-256 `([a-f0-9]{{64}})`、ZIP CRC {crc}/{crc}", body
                )
                self.assertIsNotNone(digest)
                hashes.add(digest.group(1))
                self.assertIn("認定Drive第2号", body)
                self.assertIn("別担当が認定先から直接再取得", body)
                self.assertIn("全バイト", body)
                self.assertIn("2027-12-31 23:59:59 JST", body)
                self.assertIn(f"/{run}/attempt/1`", body)
                self.assertIn("正式保全 PASS", body)
        self.assertEqual(len(hashes), len(cases))
        self.assertEqual(len(set(versions.values())), 3)
        self.assertIn("49033867612", table_section(self.casebook, "先行事例"))
        self.assertIn("全バイト照合5/5も継承", self.casebook)
        self.assertIn("実checkout 15/15", self.casebook)
        self.assertIn("CRC 166/166", self.casebook)

    def test_only_public_references(self):
        for text in (self.standard, self.casebook):
            self.assertIsNone(PRIVATE_MARKERS.search(text))
            for url in re.findall(r"https?://[^\s)>`]+", text):
                with self.subTest(url=url):
                    parsed = urlparse(url)
                    self.assertEqual(parsed.scheme, "https")
                    self.assertIn(parsed.netloc, PUBLIC_HOSTS)
                    self.assertFalse(parsed.query)


if __name__ == "__main__":
    unittest.main(verbosity=2)
