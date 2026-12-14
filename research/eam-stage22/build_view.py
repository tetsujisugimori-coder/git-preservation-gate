"""Render one offline EAM view from a fixed snapshot.

The public mode generates its own synthetic catalogue; owner records can only enter
owner mode explicitly. Inputs are offline snapshots and no provider API is loaded.
"""
import argparse
from datetime import date, datetime, timedelta
from html import escape
from itertools import groupby
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "tools" / "evidence-archive-manager"))
from integrated import audit, sha
from operations import JST

AUDIT_NAMES = {
    "MISSING_LISTING": "未掲載", "DUPLICATE": "重複", "CONFLICT": "不整合",
    "CONTENT": "内容差異", "FIXTURE_MATCH": "合成一致", "UNKNOWN": "確認不能",
    "MISSING_ORIGINAL": "原物欠損", "MISSING_RECEIPT": "受領票欠落",
    "DEADLINE": "期限不整合", "GENERATION": "世代差異",
}


def clean(value):
    return escape(str(value) if value is not None else "UNKNOWN", quote=True)


def reference(url):
    if url:
        parts = urlsplit(url)
        if (parts.scheme == "https" and parts.netloc in
                {"github.com", "drive.google.com", "chatgpt.com"}
                and "\\" not in url and not any(ord(char) <= 32 for char in url)):
            return f'<a href="{clean(url)}" rel="noreferrer">取得・復元参照を開く</a>'
    return "UNKNOWN"


def deadline(value, observed):
    if not value:
        return "期限不明", "期限不明"
    if len(value) == 10:
        end = datetime.combine(date.fromisoformat(value), datetime.max.time(), JST)
        label = value
    else:
        end = datetime.fromisoformat(value)
        if end.utcoffset() is None:
            raise ValueError("expiry time needs a timezone")
        label = end.astimezone(JST).strftime("%Y-%m-%d %H:%M:%S JST")
    if end <= observed:
        return "失効", label
    if end <= observed + timedelta(days=7):
        return "期限接近", label
    return "期限内", label


def options(values):
    return '<option value="">すべて</option>' + "".join(
        f'<option>{clean(value)}</option>' for value in sorted(set(values))
    )


def fixture(as_of):
    basis = {
        "observedAt": datetime.combine(as_of, datetime.min.time(), JST).isoformat(),
        "recordedBy": "fixture", "observationSha": "a" * 64,
    }
    coverage = {**basis, "store": "demo", "state": "ONLINE", "inventoryComplete": True,
                "recognition": "VERIFIED", "classes": ["GENERAL_CI"]}
    sample = {"index": [], "inventory": [], "receipts": [], "coverage": [coverage],
              "generation": 3, "receiptsComplete": True}
    rows = []
    specs = [
        ("DEMO-01", "教材・地図", "一括原ログZIP", 2, "PASS", "原物と受領票が一致"),
        ("DEMO-02", "教材・図鑑", "Artifact ZIP", -1, "HOLD", "保存先で確認したコピーの掲載候補"),
        ("DEMO-03", "教材・図鑑", "Artifact ZIP", None, "HOLD", "重複する台帳行とサイズ不一致"),
        ("DEMO-04", "教材・計算", "ジョブ別ログ", 18, "PASS", "原物と受領票が一致"),
    ]
    for number, (identity, project, kind, days, state, reason) in enumerate(specs, 1):
        obj = {**basis, "store": "demo", "copy": identity, "identity": identity,
               "classification": "GENERAL_CI", "size": 100 * number, "sha256": str(number) * 64,
               "retainUntil": "2027-12-31T23:59:59+09:00"}
        index = {**obj, "role": "legacy" if number == 2 else "primary", "generation": 3}
        sample["index"].append(index)
        if number == 3:
            sample["index"].append({**index, "size": 301})
        sample["inventory"].append({**obj, "readback": "VERIFIED"})
        sample["receipts"].append({**obj, "provenance": "VERIFIED", "receiptSha": "b" * 64})
        rows.append({"id": identity, "project": project, "kind": kind, "state": state,
                     "destination": "合成ストア（一般CI）", "size": obj["size"], "sha": obj["sha256"],
                     "expires": (as_of + timedelta(days=days)).isoformat() if days is not None else None,
                     "retain": "2027-12-31", "provenance": f"合成Run / attempt 1 / {identity}",
                     "independent": "合成照合", "reason": reason})
    results = audit(sample, datetime.combine(as_of, datetime.max.time(), JST))
    for row, verified in zip(rows, results["rows"], strict=True):
        assert row["id"] == verified["identity"]
        row["audit"] = verified["status"]
    return rows


def evidence(row, observed):
    expiration, expiry_label = deadline(row.get("expires"), observed)
    findings = row.get("audit") or ["UNKNOWN"]
    labels = "・".join(AUDIT_NAMES.get(x, x) for x in findings)
    fields = {
        "保存先・認定範囲": row.get("destination"),
        "元の取得期限": (expiry_label + " · " + expiration) if row.get("expires") else expiration,
        "保管先での保持期限": row.get("retain"),
        "サイズ": f'{row["size"]:,} B' if type(row.get("size")) is int else None,
        "SHA-256": row["sha"] if sha(row.get("sha")) else None,
        "来歴": row.get("provenance"),
        "独立照合": row.get("independent"),
        "監査所見": labels,
        "判定根拠": row.get("reason"),
    }
    definition = "".join(f"<dt>{clean(key)}</dt><dd>{clean(value)}</dd>" for key, value in fields.items())
    return (
        f'<article class="record" data-kind="{clean(row["kind"])}" data-state="{clean(row["state"])}"'
        f' data-deadline="{clean(expiration)}" data-audit="{clean(" ".join(findings))}">'
        f'<details><summary><strong>{clean(row["id"])}</strong> · {clean(row["kind"])}'
        f' <span class="badge">{clean(row["state"])}</span></summary><dl>{definition}'
        f'<dt>復元参照</dt><dd>{reference(row.get("reference"))}</dd></dl></details></article>'
    )


def section_list(items):
    return "<ul>" + "".join(
        f"<li><strong>{clean(label)}</strong> · {clean(value)}</li>" for label, value in items
    ) + "</ul>"


def render(meta, rows, as_of, owner, capacity=None):
    observed = datetime.fromisoformat(meta.get("observedAt") or f"{as_of}T00:00:00+09:00")
    project_names = [row["project"] for row in rows]
    sorted_rows = sorted(rows, key=lambda row: (row["project"], row.get("expires") or "9999", row["id"]))
    groups = [
        f'<div class="project" data-project="{clean(project)}"><h3>{clean(project)}</h3>'
        + "".join(evidence(row, observed) for row in entries) + "</div>"
        for project, entries in groupby(sorted_rows, key=lambda row: row["project"])
    ]
    context = meta["owner"] if owner else meta["public"]
    common = list(meta["sections"].items())
    if owner:
        common = [
            ("保存先・容量", context["storage"] + ([] if not capacity else [
                ["アカウントの容量票", capacity]
            ])),
            ("照合根拠", context["references"]),
            ("帰宅後の作業", meta["sections"]["帰宅後の作業"]),
        ]
    addenda = "".join(f"<details open><summary>{clean(title)}</summary>{section_list(items)}</details>"
                       for title, items in common)
    return (HERE / "view.html").read_text(encoding="utf-8").format(
        title="EAM 本人用閲覧・監査" if owner else "EAM 第22次 統合確認室",
        audience="本人専用・固定参照" if owner else "実測報告と合成教材",
        opening=clean(context["opening"]),
        latest=clean(context["latest"]),
        timestamp=clean(context["captured"]),
        generation=clean(context["generation"]),
        catalogue="既存原証拠の参照一覧" if owner else "合成証拠カタログ",
        status=clean(meta["status"]),
        project_options=options(project_names),
        kind_options=options(row["kind"] for row in rows),
        state_options=options(row["state"] for row in rows),
        count=len(rows),
        projects="".join(groups),
        details=addenda,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--owner-snapshot", type=Path)
    parser.add_argument("--facts", type=Path, default=HERE / "facts.json")
    parser.add_argument("--owner-capacity", type=Path)
    args = parser.parse_args()
    meta = json.loads(args.facts.read_text(encoding="utf-8"))
    as_of = date.fromisoformat(meta["asOf"])
    if args.owner_capacity and not args.owner_snapshot:
        parser.error("capacity observations belong to owner mode")
    capacity = None
    if args.owner_snapshot:
        rows = json.loads(args.owner_snapshot.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or any(row["id"].startswith("DEMO-") for row in rows):
            parser.error("owner snapshot requires real reference rows")
        for row in rows:
            if not isinstance(row.get("audit"), list):
                parser.error("audit findings must be a list of status codes")
        if args.owner_capacity:
            sample = json.loads(args.owner_capacity.read_text(encoding="utf-8"))
            capacity = (
                f'{sample["at"]} の確認票、表示 {sample["display"]}。'
                f'丸め値からの推定空き {sample["freeEstimateGB"]} GB。現在値はUNKNOWN。'
            )
    else:
        rows = fixture(as_of)
    output = render(meta, rows, as_of, owner=bool(args.owner_snapshot), capacity=capacity)
    args.output.write_text(output, encoding="utf-8")


if __name__ == "__main__":
    main()
