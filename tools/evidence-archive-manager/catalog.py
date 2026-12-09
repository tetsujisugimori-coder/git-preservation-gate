"""EAM N3. Render a private, read-only catalog from an explicit JSON snapshot."""
import argparse
import csv
import html
import json
import re
import tempfile
import webbrowser
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import snapshots

PROVIDERS = {
    "DRIVE": "Google Drive", "SPACE": "ChatGPT Space", "LIBRARY": "ChatGPT Library",
    "VAULT": "Evidence Vault", "ARCHIVE": "Artifact Archive", "ONEDRIVE": "OneDrive",
    "ACTIONS": "GitHub Actions", "LOCAL": "ローカル", "NAS": "NAS",
}
AVAILABILITY = {"CONNECTED", "OFFLINE", "UNREACHABLE", "UNKNOWN"}
RETRIEVAL = {"UNKNOWN", "NOT_TESTED", "RETRIEVED", "MISSING", "MISMATCH"}
ORIGINS = {"MANUAL", "DIRECT"}
HEX = re.compile(r"[0-9a-f]{64}\Z")


def objects(data, key, identity):
    rows = data.get(key, [])
    if not isinstance(rows, list):
        raise ValueError(f"{key}: 配列を指定してください")
    indexed = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{key}: オブジェクトを指定してください")
        value = row.get(identity)
        if not isinstance(value, str) or not value.strip() or value in indexed:
            raise ValueError(f"{key}: {identity} は空欄を避け、一意にしてください")
        indexed[value] = row
    return indexed


def check_bytes(value):
    if value is not None and (type(value) is not int or value < 0):
        raise ValueError("容量またはサイズは非負整数、または null を指定してください")


def has_reference(row, key):
    value = row.get(key)
    return isinstance(value, str) and bool(value.strip())


def validate_dates(row, date_keys=(), time_keys=()):
    for key in date_keys:
        if row.get(key):
            date.fromisoformat(row[key])
    for key in time_keys:
        if row.get(key) and datetime.fromisoformat(row[key].replace("Z", "+00:00")).utcoffset() is None:
            raise ValueError(f"{key}: タイムゾーン付き日時を指定してください")


def validate(data):
    if not isinstance(data, dict) or data.get("schema") != 3:
        raise ValueError("schema 3 を指定してください")
    devices = objects(data, "devices", "device_id")
    media = objects(data, "media", "media_id")
    stores = objects(data, "stores", "store_id")
    copies = objects(data, "copies", "copy_id")
    holds = objects(data, "holds", "case_id")
    for medium in media.values():
        if medium.get("device_id") is not None and medium["device_id"] not in devices:
            raise ValueError("記憶媒体の機器IDが未登録です")
    for store in stores.values():
        if store.get("provider") not in PROVIDERS or store.get("state") not in AVAILABILITY:
            raise ValueError("保存先の種類または接続状態が不明です")
        certification = store.get("certification", "UNKNOWN")
        if certification not in {"UNKNOWN", "HOLD", "CANDIDATE", "RECOGNIZED", "LIMITED"} or (certification in {"RECOGNIZED", "LIMITED"} and not has_reference(store, "registry_ref")):
            raise ValueError("用途別認定には中央台帳の参照を指定してください")
        if store.get("lifecycle", "ACTIVE") not in {"ACTIVE", "RETIRED"}:
            raise ValueError("保存先の状態は ACTIVE または RETIRED を指定してください")
        if store.get("media_id") is not None and store["media_id"] not in media:
            raise ValueError("保存先の記憶媒体IDが未登録です")
        if store.get("origin") not in ORIGINS or (store["origin"] == "DIRECT" and not has_reference(store, "observation_ref")):
            raise ValueError("直接観測には外部の観測記録を指定してください")
        for key in ("used_bytes", "limit_bytes"):
            check_bytes(store.get(key))
        validate_dates(store, time_keys=("observed_at", "last_connected_at", "last_verified_at"))
    object_ids = set()
    evidence_values = {}
    for copy in copies.values():
        required = ("evidence_id", "store_id", "object_id", "name", "project", "role")
        if any(not isinstance(copy.get(key), str) or not copy[key].strip() for key in required):
            raise ValueError("証拠ID、保存先、ファイルID、名称、案件、役割を指定してください")
        if copy["store_id"] not in stores or copy["role"] not in {"ORIGINAL", "BACKUP", "DERIVED", "TEMPORARY", "UNKNOWN"}:
            raise ValueError("保存先または証拠の役割が不明です")
        pair = (copy["store_id"], copy["object_id"])
        if pair in object_ids:
            raise ValueError("同一保存先のファイルIDが重複しています")
        object_ids.add(pair)
        check_bytes(copy.get("size"))
        if copy.get("sha256") and not HEX.fullmatch(copy["sha256"]):
            raise ValueError("SHA-256 は小文字の16進64桁を指定してください")
        if copy.get("retrieval", "UNKNOWN") not in RETRIEVAL:
            raise ValueError("取得状態が不明です")
        validate_dates(copy, date_keys=("retain_until",), time_keys=("last_verified_at",))
        if copy.get("sha256") and copy.get("size") is not None:
            identity = (copy["project"], copy["size"], copy["sha256"])
            if evidence_values.setdefault(copy["evidence_id"], identity) != identity:
                raise ValueError("同じ証拠IDの案件・サイズ・SHA-256に矛盾があります")
        if copy.get("backup_of"):
            original = copies.get(copy["backup_of"])
            if not original or copy["role"] != "BACKUP" or original["role"] != "ORIGINAL" or original["evidence_id"] != copy["evidence_id"] or original["store_id"] == copy["store_id"]:
                raise ValueError("バックアップには別の保存先にある元証拠を指定してください")
    migrations = objects(data, "migrations", "migration_id")
    for move in migrations.values():
        old, new = copies.get(move.get("from_copy")), copies.get(move.get("to_copy"))
        if not old or not new or old["store_id"] == new["store_id"] or old["evidence_id"] != new["evidence_id"]:
            raise ValueError("移行履歴は同じ証拠IDの異なる保存先を参照してください")
        validate_dates(move, time_keys=("recorded_at",))
    return stores, copies, holds, migrations


def import_n2(data):
    """Map N2 listing metadata without inferring evidence classification or readback."""
    stores, copies = [], []
    for snapshot in snapshots.validate(data.get("snapshots", [])):
        key = snapshot["store"]
        state = {"COMPLETE": "CONNECTED", "PARTIAL": "CONNECTED",
                 "OFFLINE": "OFFLINE", "NOT_TESTED": "UNKNOWN"}[snapshot["status"]]
        stores.append({"store_id": key, "provider": key, "origin": "MANUAL", "state": state,
                       "coverage": snapshot["status"], "observed_at": snapshot["observed_at"],
                       "used_bytes": snapshot["used_bytes"], "limit_bytes": snapshot["limit_bytes"]})
        for entry in snapshot["files"]:
            row = entry.copy()
            row.update(copy_id=f'{key}:{row["object_id"]}', store_id=key,
                       legacy_evidence_id=row.get("evidence_id"), evidence_id=f'N2:{key}:{row["object_id"]}',
                       project=row.get("repo") or "未分類", role="UNKNOWN")
            copies.append(row)
    return {"schema": 3, "stores": stores, "copies": copies}


def known_bytes(value):
    return "不明" if value is None else f"{value:,} B"


def retrieval(copy, store):
    if store["state"] != "CONNECTED":
        return {"OFFLINE": "オフライン", "UNREACHABLE": "接続不能", "UNKNOWN": "接続未確認"}[store["state"]]
    if copy.get("retrieval") == "MISMATCH" and has_reference(copy, "readback_ref"):
        return "不一致の報告あり"
    if copy.get("retrieval") == "MISSING" and has_reference(copy, "readback_ref"):
        return "欠損の報告あり"
    if copy.get("retrieval") == "RETRIEVED" and has_reference(copy, "readback_ref") and copy.get("sha256") and copy.get("size") is not None:
        return "取得・照合記録あり"
    return "取得未確認"


def link(url, label):
    if isinstance(url, str):
        try:
            p = urlsplit(url)
            if p.scheme == "https" and p.hostname and not p.username and not p.password and not any(c.isspace() or c == "\\" for c in url):
                return f'<a href="{html.escape(url, quote=True)}" rel="noreferrer">{html.escape(label)}</a>'
        except ValueError:
            pass
    return html.escape(label)


def table(head, rows):
    header = "".join(f"<th scope=col>{html.escape(h)}</th>" for h in head)
    body = []
    for project, cells in rows:
        data = "".join(f"<td>{cell}</td>" for cell in cells)
        body.append(f'<tr data-project="{html.escape(project, quote=True)}">{data}</tr>')
    if not body:
        return "<p>該当する記録はありません。</p>"
    return '<div class="table" tabindex="0" role="region" aria-label="台帳"><table><thead><tr>' + header + "</tr></thead><tbody>" + "".join(body) + "</tbody></table></div>"


def render(data, today=None):
    stores, copies, holds, migrations = validate(data)
    today = today or date.today()
    def escape(value):
        return html.escape(str(value if value is not None and str(value).strip() else "—"))
    by_project, by_store = Counter(), Counter()
    unknown_project, unknown_store = Counter(), Counter()
    by_name, by_content = defaultdict(set), defaultdict(list)
    digest_sizes = defaultdict(set)
    for copy in copies.values():
        if copy.get("sha256") and copy.get("size") is not None:
            digest_sizes[copy["sha256"]].add(copy["size"])
    due, candidates, records = [], [], []
    for copy_id, c in copies.items():
        project, store = c["project"], stores[c["store_id"]]
        size, digest = c.get("size"), c.get("sha256")
        by_project[project] += size or 0
        by_store[c["store_id"]] += size or 0
        unknown_project[project] += size is None
        unknown_store[c["store_id"]] += size is None
        if size is not None and digest:
            by_name[c["name"].casefold()].add((size, digest))
            by_content[(size, digest)].append(copy_id)
        item = link(c.get("url"), c["name"])
        state = retrieval(c, store)
        end = c.get("retain_until")
        if end and date.fromisoformat(end) <= today + timedelta(days=30):
            due.append((project, [escape(project), item, escape(end), escape(c["evidence_id"])]))
        if c.get("migration_candidate") and len(digest_sizes[digest]) == 1 and c["role"] == "ORIGINAL" and state == "取得・照合記録あり" and has_reference(c, "independent_ref") and end and date.fromisoformat(end) > today:
            candidates.append((project, [escape(project), item, known_bytes(size), escape(end), "元ファイルの個別判断後の見込"]))
        records.append((project, c, item, state))
    evidence = []
    for project, c, item, state in records:
        size, digest = c.get("size"), c.get("sha256")
        flags = []
        if digest and size is not None:
            if len(by_name[c["name"].casefold()]) > 1:
                flags.append("同名異内容")
            if len(digest_sizes[digest]) > 1:
                flags.append("サイズ矛盾")
            elif len(by_content[(size, digest)]) > 1:
                flags.append("同一内容候補")
        evidence.append((project, [escape(project), item, escape(c.get("legacy_evidence_id") or c["evidence_id"]), escape(c["object_id"]), escape(c["store_id"]), escape(c["role"]), known_bytes(size), escape(digest), escape(c.get("retain_until")), state, escape(c.get("receipt")), escape(c.get("independent_ref")), escape(c.get("restore_ref")), escape("・".join(flags))]))
    capacities = []
    for key, store in stores.items():
        used, limit = store.get("used_bytes"), store.get("limit_bytes")
        has_quota = used is not None and limit is not None
        left = max(limit - used, 0) if has_quota else None
        percent = f"{used / limit:.1%}" if has_quota and limit else "不明"
        capacities.append(("", [link(store.get("url"), store.get("label") or PROVIDERS[store["provider"]]), escape(key), escape(store.get("certification", "UNKNOWN")), store["state"], escape(store.get("lifecycle", "ACTIVE")), escape(store.get("media_id")), escape(store.get("last_connected_at")), escape(store.get("last_verified_at")), escape(store.get("coverage")), known_bytes(used), known_bytes(limit), known_bytes(left), percent, known_bytes(by_store[key]), str(unknown_store[key]), "直接観測の取込" if store["origin"] == "DIRECT" else "手動取込", escape(store.get("observed_at"))]))
    projects = [(k, [escape(k), known_bytes(v), str(unknown_project[k])]) for k, v in sorted(by_project.items())]
    hold_rows = [(h.get("project", ""), [escape(h.get("project")), link(h.get("url"), key), escape(h.get("reason"))]) for key, h in holds.items()]
    moves = [("", [escape(key), escape(m["from_copy"]), escape(m["to_copy"]), escape(m.get("recorded_at")), escape(m.get("restore_ref")), escape(m.get("independent_ref"))]) for key, m in migrations.items()]
    options = "".join(f"<option>{escape(p)}</option>" for p in sorted(set(by_project) | {h["project"] for h in holds.values() if h.get("project")}))
    sections = [
        ("HOLD案件", ("案件", "参照", "残条件"), hold_rows),
        ("保持期限が近い証拠", ("案件", "ファイル", "保持期限", "証拠ID"), sorted(due, key=lambda row: row[1][2])),
        ("容量と保存先", ("保存先", "保存先ID", "認定", "接続", "登録状態", "媒体ID", "最終接続", "最終照合", "一覧範囲", "使用", "上限", "残り", "使用率", "一覧既知", "サイズ不明件数", "出所", "観測日時"), capacities),
        ("プロジェクト別容量", ("案件", "既知サイズ計", "サイズ不明件数"), projects),
        ("移行候補", ("案件", "証拠", "削減見込", "保持期限", "条件"), candidates),
        ("原証拠と保存履歴", ("案件", "ファイル", "証拠ID", "ファイルID", "保存先ID", "役割", "サイズ", "SHA-256", "保持期限", "取得記録", "受領票", "独立照合", "復元", "識別"), sorted(evidence, key=lambda row: -int(row[1][6].replace(",", "").split()[0]) if row[1][6] != "不明" else 1)),
        ("移行履歴", ("記録ID", "元コピー", "先コピー", "日時", "復元", "独立照合"), moves),
    ]
    content = "".join(f"<section><h2>{title}</h2>{table(head, rows)}</section>" for title, head, rows in sections)
    return DOCUMENT.replace("{{CONTENT}}", content).replace("{{OPTIONS}}", options).replace("{{DATE}}", today.isoformat())


DOCUMENT = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Evidence Archive Manager N3</title><style>
*{box-sizing:border-box} body{margin:0;background:#edf2f4;color:#182f36;font:15px/1.6 system-ui,sans-serif}
header{background:#143c43;color:white;padding:1.5rem max(1rem,calc((100% - 74rem)/2))}
header h1{margin:0;font-size:clamp(1.4rem,4vw,2rem)}header p{margin:.3rem 0}
main{max-width:76rem;margin:auto;padding:1rem} section{background:white;padding:1rem;margin:1rem 0;border:1px solid #cddbdd;border-radius:.6rem;min-width:0}
h2{font-size:1.18rem;margin:0 0 .65rem} select{max-width:100%;padding:.45rem;font:inherit}
.table{overflow:auto} table{border-collapse:collapse;min-width:100%;font-size:.87rem}
td,th{border-bottom:1px solid #d6e1e2;white-space:nowrap;text-align:left;padding:.48rem .65rem}
th{background:#e6f1ee}a{color:#14605d}a:focus,select:focus,.table:focus{outline:2px solid #006f72;outline-offset:1px}
@media(max-width:480px){main,section{padding:.75rem}section{margin:.65rem 0}td,th{padding:.4rem}}
</style>
<header><h1>Evidence Archive Manager N3</h1><p>本人管理用の保全台帳 · {{DATE}}</p></header>
<main><label for="project">プロジェクト</label> <select id="project"><option value="">すべて</option>{{OPTIONS}}</select>
{{CONTENT}}
<section><h2>保存と照合</h2><ol><li>保存先と対象を確認し、原物を新規ファイルとして保存する。</li><li>保存先ID、ファイルID、サイズ、SHA-256、保持期限を受領票に記録する。</li><li>別担当がファイルIDから直接取得し、サイズ、SHA-256、必要な全バイトとZIP CRCを照合する。</li><li>照合記録を追記し、原物取得・保全・案件受入の判定を記録する。</li></ol></section>
</main><script>
document.querySelector('#project').addEventListener('change', event => {
  document.querySelectorAll('tr[data-project]').forEach(row => {
    row.hidden = Boolean(row.dataset.project && event.target.value && row.dataset.project !== event.target.value);
  });
});
</script></html>"""


def draft_receipt(copy, store):
    return {
        "receipt_status": "DRAFT",
        "evidence_id": copy.get("legacy_evidence_id") if copy["role"] == "UNKNOWN" else copy["evidence_id"],
        "project": copy["project"],
        "store_id": store["store_id"], "object_id": copy["object_id"],
        "name": copy["name"], "size": copy.get("size"), "sha256": copy.get("sha256"),
        "retain_until": copy.get("retain_until"), "independent_ref": copy.get("independent_ref"),
        "readback_ref": copy.get("readback_ref"), "restore_ref": copy.get("restore_ref"),
    }


def csv_cell(value):
    return "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else value


def write_catalog(data, out):
    stores, copies, _, _ = validate(data)
    page = render(data)
    out.mkdir(mode=0o700, parents=False)
    with (out / "catalog.html").open("x", encoding="utf-8") as stream:
        stream.write(page)
    with (out / "catalog.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        cols = ("copy_id", "evidence_id", "project", "store_id", "object_id", "name", "role", "size", "sha256", "retain_until")
        writer = csv.writer(stream)
        writer.writerow(cols)
        for c in copies.values():
            writer.writerow([csv_cell(c.get(k)) for k in cols])
    receipts = [draft_receipt(c, stores[c["store_id"]]) for c in copies.values()]
    for name, payload in (("catalog.json", data), ("receipt-drafts.json", receipts)):
        with (out / name).open("x", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
    return out / "catalog.html"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path(__file__).with_name("example.catalog.json"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and "schema" not in data and "snapshots" in data:
        data = import_n2(data)
    out = args.out or Path(tempfile.mkdtemp(prefix="eam-n3-")) / "output"
    page = write_catalog(data, out).resolve()
    print(page)
    if not args.no_open:
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    main()
