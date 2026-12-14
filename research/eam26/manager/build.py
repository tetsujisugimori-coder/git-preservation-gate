#!/usr/bin/env python3
"""Build the EAM26 isolated manager from the fixed EAM25 Git tree."""
import argparse
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile


EXPECTED_BASE = "e22a49fcaa024c0dd706c38686c03c162dba8dd8a45b9b7e48d5707d4be6d551"
NOTICE = (
    '<div class="notice" role="status"><strong>限定実用化 HOLD</strong>'
    '<p>第2段階の実機受入と正式統合が保留中です。隔離台帳だけを操作します。'
    '外部保存・通知・容量予約は実行しません。</p>'
    '<p>事例集で共通標準のCI Run 49256757079を確認できます。'
    '保存・独立照合は第25次の実績で、今回の操作は隔離再現です。</p></div>'
)


def replace_once(path, old, new):
    body = path.read_text(encoding="utf-8")
    if body.count(old) != 1:
        raise ValueError(f"Expected one occurrence in {path.name}: {old}")
    path.write_text(body.replace(old, new, 1), encoding="utf-8")


def build(upstream, output, merged_fixtures):
    from hashlib import sha256

    with tempfile.TemporaryDirectory(prefix="eam26-manager-") as directory:
        work = Path(directory)
        baseline_html = work / "baseline.html"
        subprocess.run([sys.executable, upstream / "build.py", baseline_html], check=True)
        if sha256(baseline_html.read_bytes()).hexdigest() != EXPECTED_BASE:
            raise ValueError("Upstream release does not match the fixed EAM25 delivery")
        for path in upstream.iterdir():
            if path.is_file():
                shutil.copyfile(path, work / path.name)
        template = work / "index.template.html"
        replace_once(template, "<title>EAM 第25次 手動保全管理</title>",
                     "<title>EAM 第26次 手動保全管理</title>")
        replace_once(template, "第25次 · 隔離版", "第26次 · 隔離版")
        replace_once(template, '    <dl id="metrics"', NOTICE + '\n    <dl id="metrics"')
        replace_once(work / "ui.js", '"eam25-isolated-manager"', '"eam26-isolated-manager"')
        fixtures_path = work / "cases.json"
        fixtures = json.loads(fixtures_path.read_text(encoding="utf-8"))
        own_case = json.loads(Path(__file__).with_name("self-case.json").read_text(encoding="utf-8"))
        if any(case["id"] == own_case["id"] for case in fixtures["cases"]):
            raise ValueError("Duplicate self-application case")
        fixtures["cases"].append(own_case)
        fixtures_path.write_text(json.dumps(fixtures, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
        subprocess.run([sys.executable, work / "build.py", output.resolve()], check=True)
        if merged_fixtures:
            shutil.copyfile(fixtures_path, merged_fixtures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fixtures", type=Path)
    arguments = parser.parse_args()
    build(arguments.upstream.resolve(), arguments.output, arguments.fixtures)
