"""EAM N3. Render a private, read-only catalog from an explicit JSON snapshot."""
import argparse
import csv
import html
import json
import re
import sqlite3
import tempfile
import webbrowser
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import journal
import snapshots

PROVIDERS = {
    "DRIVE": "Google Drive", "SPACE": "ChatGPT Space", "LIBRARY": "ChatGPT Library",
    "VAULT": "Evidence Vault", "ARCHIVE": "Artifact Archive", "ONEDRIVE": "OneDrive",
    "ACTIONS": "GitHub Actions", "GITHUB": "GitHub", "LOCAL": "ローカル", "NAS": "NAS",
}
AVAILABILITY = {
    "CONNECTED": "接続済み", "OFFLINE": "オフライン", "NOT_CONNECTED": "未接続",
    "UNREACHABLE": "接続不能", "AUTH_FAILURE": "認証不能", "ACCESS_DENIED": "アクセス拒否",
    "UNKNOWN": "接続未確認",
}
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
    volumes = objects(data, "volumes", "volume_id")
    for volume in volumes.values():
        if volume.get("media_id") not in media or volume.get("state") not in AVAILABILITY:
            raise ValueError("ボリュームの媒体と接続状態を確認してください")
        for key in ("effective_bytes", "used_bytes", "free_bytes"):
            check_bytes(volume.get(key))
        effective, used, free = (volume.get(key) for key in ("effective_bytes", "used_bytes", "free_bytes"))
        if effective is not None and (used or 0) + (free or 0) > effective:
            raise ValueError("使用量と空き容量が実効容量を超えています")
        validate_dates(volume, time_keys=("observed_at", "last_restored_at"))
        if volume.get("restore_status", "UNKNOWN") not in {"UNKNOWN", "NOT_TESTED", "PASS", "FAIL", "BLOCKED"}:
            raise ValueError("復元状態が不明です")
        if volume.get("restore_status") == "PASS" and not (
                has_reference(volume, "restore_ref") and volume.get("last_restored_at")):
            raise ValueError("復元PASSには復元日時と根拠が必要です")
    copies = objects(data, "copies", "copy_id")
    holds = objects(data, "holds", "case_id")
    for medium in media.values():
        if medium.get("device_id") is not None and medium["device_id"] not in devices:
            raise ValueError("記憶媒体の機器IDが未登録です")
    for store in stores.values():
        volume_id = store.get("volume_id")
        if volume_id is not None:
            if volume_id not in volumes or store.get("media_id") not in (None, volumes[volume_id]["media_id"]):
                raise ValueError("保存領域とボリュームの媒体が不一致です")
        if store.get("capacity_basis", "UNKNOWN") not in {"MEASURED", "REGISTERED", "ESTIMATE", "UNKNOWN"}:
            raise ValueError("容量の根拠が不明です")
        if store.get("capacity_basis") == "MEASURED" and not (
                store.get("observed_at") and has_reference(store, "capacity_method")):
            raise ValueError("容量実測には日時と計測方法が必要です")
        if store.get("provider") not in PROVIDERS or store.get("state") not in AVAILABILITY:
            raise ValueError("保存先の種類または接続状態が不明です")
        certification = store.get("certification", "UNKNOWN")
        if certification not in {"UNKNOWN", "HOLD", "CANDIDATE", "RECOGNIZED", "LIMITED"} or (certification in {"RECOGNIZED", "LIMITED"} and not has_reference(store, "registry_ref")):
            raise ValueError("用途別認定には中央台帳の参照を指定してください")
        if store.get("lifecycle", "ACTIVE") not in {"ACTIVE", "RETIRED", "CANDIDATE"}:
            raise ValueError("保存先の状態は ACTIVE・RETIRED・CANDIDATE のいずれかを指定してください")
        if store.get("media_id") is not None and store["media_id"] not in media:
            raise ValueError("保存先の記憶媒体IDが未登録です")
        if store.get("origin") not in ORIGINS or (store["origin"] == "DIRECT" and not has_reference(store, "observation_ref")):
            raise ValueError("直接観測には外部の観測記録を指定してください")
        for key in ("used_bytes", "limit_bytes"):
            check_bytes(store.get(key))
        validate_dates(store, date_keys=("next_check_on",),
                       time_keys=("observed_at", "last_connected_at", "last_verified_at"))
        if store.get("lifecycle") == "CANDIDATE" and store["state"] == "CONNECTED":
            raise ValueError("登録候補を接続済みとして登録できません")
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
        if copy.get("sha256") and (not isinstance(copy["sha256"], str) or not HEX.fullmatch(copy["sha256"])):
            raise ValueError("SHA-256 は小文字の16進64桁を指定してください")
        if copy.get("retrieval", "UNKNOWN") not in RETRIEVAL:
            raise ValueError("取得状態が不明です")
        validate_dates(copy, date_keys=("retain_until", "next_check_on"),
                       time_keys=("saved_at", "last_verified_at", "retrieve_by", "source_expires_at", "last_restored_at"))
        for key in ("repository", "contract"):
            if copy.get(key) is not None and not has_reference(copy, key):
                raise ValueError(f"{key}: 空欄を指定できません")
        for key in ("head", "tree"):
            value = copy.get(key)
            if value is not None and (not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value)):
                raise ValueError(f"{key}: Gitの40桁のハッシュを指定してください")
        identity = evidence_values.setdefault(copy["evidence_id"], {})
        for key in ("project", "size", "sha256"):
            value = copy.get(key)
            if value not in (None, "") and identity.setdefault(key, value) != value:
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
    for route in objects(data, "routes", "route_id").values():
        check_bytes(route.get("tested_bytes"))
        if route.get("status") not in {"PASS", "FAIL", "PARTIAL", "BLOCKED", "NOT_TESTED", "UNKNOWN"}:
            raise ValueError("経路の試験状態が不明です")
    purposes = set()
    for row in objects(data, "recognitions", "recognition_id").values():
        if row.get("store_id") not in stores or not has_reference(row, "purpose"):
            raise ValueError("認定には保存先と用途を指定してください")
        identity = (row["store_id"], row["purpose"].strip().casefold())
        if identity in purposes:
            raise ValueError("同じ保存先と用途に複数の現行判定があります")
        purposes.add(identity)
        if row.get("status") not in {"UNKNOWN", "HOLD", "CANDIDATE", "RECOGNIZED", "LIMITED"}:
            raise ValueError("用途別の認定状態が不明です")
        if row["status"] in {"RECOGNIZED", "LIMITED"} and not has_reference(row, "reference"):
            raise ValueError("正式認定には中央台帳の参照を指定してください")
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
        return AVAILABILITY[store["state"]]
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


def terms(values):
    return "<dl>" + "".join(f"<dt>{label}</dt><dd>{value}</dd>" for label, value in values) + "</dl>"


def render(data, today=None, journal_path=None):
    stores, copies, holds, migrations = validate(data)
    build = data.get("build", {})
    if not isinstance(build, dict):
        raise ValueError("build must be an object")
    validate_dates(build, date_keys=("updated_on",))
    local_clock = datetime.now().astimezone()
    as_of = datetime.combine(today, time.min, tzinfo=local_clock.tzinfo) if today else local_clock
    today = as_of.date()
    def escape(value):
        return html.escape(str(value if value is not None and str(value).strip() else "—"))
    by_project, by_store = Counter(), Counter()
    unknown_project, unknown_store = Counter(), Counter()
    by_name, by_content = defaultdict(set), defaultdict(list)
    digest_sizes = defaultdict(set)
    for copy in copies.values():
        if copy.get("sha256") and copy.get("size") is not None:
            digest_sizes[copy["sha256"]].add(copy["size"])
    volumes = objects(data, "volumes", "volume_id")
    store_media = {key: store.get("media_id") or volumes.get(store.get("volume_id"), {}).get("media_id")
                   for key, store in stores.items()}
    effective_stores = {}
    for key, store in stores.items():
        volume = volumes.get(store.get("volume_id"))
        if volume and store["state"] == "CONNECTED":
            store = dict(store, state=volume["state"])
        effective_stores[key] = store
    due, candidates, records = [], [], []
    retrieval_due, location_details, alerts = [], [], []
    logical = defaultdict(dict)
    medium_backups = []
    verification_rows = []
    effective_copies = {}
    for copy_id, c in copies.items():
        project, store = c["project"], effective_stores[c["store_id"]]
        size, digest = c.get("size"), c.get("sha256")
        by_project[project] += size or 0
        sizes = logical[project]
        if c["evidence_id"] not in sizes or sizes[c["evidence_id"]] is None:
            sizes[c["evidence_id"]] = size
        by_store[c["store_id"]] += size or 0
        unknown_project[project] += size is None
        unknown_store[c["store_id"]] += size is None
        if size is not None and digest:
            by_name[c["name"].casefold()].add((size, digest))
            by_content[(size, digest)].append(copy_id)
        item = link(c.get("url"), c["name"])
        state = retrieval(c, store)
        last_verified = c.get("last_verified_at")
        if journal_path is not None:
            try:
                tracked = journal.inspect(journal_path, copy_id)
            except KeyError:
                tracked = None
            except (ValueError, sqlite3.Error):
                tracked = None
                if store["state"] == "CONNECTED":
                    state = "照合台帳の整合性を確認できません"
                last_verified = None
                alerts.append((project, [escape(project), item, "照合台帳の整合性を確認できません"]))
            if tracked is not None:
                receipt = tracked["receipt"]
                keys = ("repository", "contract", "evidence_id", "store_id", "object_id",
                        "size", "sha256", "head", "tree")
                if any(c.get(key) != receipt[key] for key in keys):
                    if store["state"] == "CONNECTED":
                        state = "台帳と受領票が不一致"
                    last_verified = None
                    alerts.append((project, [escape(project), item, "台帳と受領票が不一致"]))
                else:
                    latest = next((event for event in reversed(tracked["events"])
                                   if event["status"] != "CONFLICT"), None)
                    last_verified = None
                    if store["state"] == "CONNECTED":
                        if latest is None:
                            state = "照合履歴なし"
                        elif latest["status"] != "PASS":
                            state = f'最終照合 {latest["status"]}'
                        elif state == "取得・照合記録あり":
                            last_verified = latest["recorded_at"]
                        elif not (c.get("retrieval") in {"MISSING", "MISMATCH"} and has_reference(c, "readback_ref")):
                            state = "バイト照合PASS・直接取得未確認"
                    for event in tracked["events"]:
                        verification_rows.append((project, [
                            escape(project), escape(copy_id), escape(event["status"]),
                            escape(event["generation"]), escape(event["actor"]), escape(event["session"]),
                            escape(event["route"]), escape(event["recorded_at"]),
                        ]))
        verified = state == "取得・照合記録あり" and bool(last_verified)
        if verified and datetime.fromisoformat(last_verified.replace("Z", "+00:00")) > as_of:
            state, verified = "未来の照合日時・要確認", False
        effective_copies[copy_id] = (verified, last_verified)
        end = c.get("retain_until")
        if end and date.fromisoformat(end) <= today + timedelta(days=30):
            due.append((project, [escape(project), item, escape(end), escape(c["evidence_id"])]))
        if c.get("migration_candidate") and len(digest_sizes[digest]) == 1 and c["role"] == "ORIGINAL" and state == "取得・照合記録あり" and has_reference(c, "independent_ref") and end and date.fromisoformat(end) > today:
            candidates.append((project, [escape(project), item, known_bytes(size), escape(end), "元ファイルの個別判断後の見込"]))
        for key, label in (("retrieve_by", "取得期限"), ("source_expires_at", "原本失効")):
            timestamp = c.get(key)
            if timestamp:
                deadline = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                warning = ("期限超過" if deadline <= as_of else
                           "30日以内" if deadline <= as_of + timedelta(days=30) else "予定")
                retrieval_due.append((project, [escape(project), item, label, escape(timestamp), warning]))
        details = ("repository", "contract", "issue_pr", "head", "tree", "run", "attempt", "job", "route", "policy_version",
                   "classification", "zip_crc_ref", "last_restored_at", "next_check_on")
        if any(c.get(key) is not None for key in details):
            location_details.append((project, [escape(project), item, *[escape(c.get(key)) for key in details]]))
        if c.get("backup_of"):
            other_medium = store_media[copies[c["backup_of"]]["store_id"]]
            current_medium = store_media[c["store_id"]]
            independence = ("同一媒体" if current_medium == other_medium and current_medium else
                            "別媒体ID・独立性未確認" if current_medium and other_medium else "媒体不明")
            medium_backups.append((project, [escape(project), escape(copy_id), escape(c["backup_of"]), independence]))
        if store["state"] != "CONNECTED" or c.get("retrieval") in {"MISMATCH", "MISSING"}:
            alerts.append((project, [escape(project), item, state]))
        records.append((project, c, item, state))
    evidence, cards = [], []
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
        store = stores[c["store_id"]]
        end = date.fromisoformat(c["retain_until"]) if c.get("retain_until") else None
        deadline = ("unknown" if end is None else "expired" if end < today else
                    "soon" if end <= today + timedelta(days=30) else "later")
        verified, last_verified = effective_copies[c["copy_id"]]
        receipt = link(c.get("receipt_url"), c.get("receipt") or "受領票を開く") if c.get("receipt_url") else escape(c.get("receipt"))
        fields = (
            ("保存先", escape(store.get("label") or c["store_id"])),
            ("サイズ", known_bytes(size)), ("保持期限", escape(c.get("retain_until"))),
            ("受領期限", escape(c.get("retrieve_by"))),
            ("保存日時", escape(c.get("saved_at"))), ("最終照合", escape(last_verified)),
            ("保全状態", escape(c.get("custody_status") or "UNKNOWN")),
            ("取得状態", escape(state)), ("認定", escape(store.get("certification", "UNKNOWN"))),
            ("HOLD理由", escape(c.get("hold_reason"))), ("次の操作", escape(c.get("next_action"))),
        )
        details = (("案件", escape(c.get("issue_pr"))), ("HEAD", escape(c.get("head"))),
                   ("tree", escape(c.get("tree"))), ("SHA-256", escape(digest)),
                   ("取得経路", escape(c.get("retrieve_route"))), ("受領票", receipt))
        attrs = dict(project=project, store=c["store_id"], deadline=deadline,
                     verified="yes" if verified else "no")
        attrs_html = " ".join(f'data-{key}="{html.escape(value, quote=True)}"' for key, value in attrs.items())
        cards.append(f'<article class="evidence-card" {attrs_html}><h3>{item}</h3><p>{escape(project)}</p>'
                     f'{terms(fields)}<details><summary>識別・受領票</summary>{terms(details)}</details></article>')
        evidence.append((project, [escape(project), item, escape(c.get("legacy_evidence_id") or c["evidence_id"]), escape(c["object_id"]), escape(c["store_id"]), escape(c["role"]), known_bytes(size), escape(digest), escape(c.get("retain_until")), state, escape(c.get("receipt")), escape(c.get("independent_ref")), escape(c.get("restore_ref")), escape("・".join(flags))]))
    capacities = []
    for key, store in effective_stores.items():
        used, limit = store.get("used_bytes"), store.get("limit_bytes")
        has_quota = used is not None and limit is not None
        left = max(limit - used, 0) if has_quota else None
        percent = f"{used / limit:.1%}" if has_quota and limit else "不明"
        capacities.append(("", [link(store.get("url"), store.get("label") or PROVIDERS[store["provider"]]), escape(key), escape(store.get("certification", "UNKNOWN")), store["state"], escape(store.get("lifecycle", "ACTIVE")), escape(store.get("media_id")), escape(store.get("last_connected_at")), escape(store.get("last_verified_at")), escape(store.get("coverage")), known_bytes(used), known_bytes(limit), known_bytes(left), percent, known_bytes(by_store[key]), str(unknown_store[key]), "直接観測の取込" if store["origin"] == "DIRECT" else "手動取込", escape(store.get("observed_at")), escape(store.get("capacity_scope")),
                               escape(store.get("capacity_method")), escape(store.get("next_check_on")),
                               escape(store.get("registry_ref")), escape(store.get("capacity_basis", "UNKNOWN"))]))
        if has_quota and limit and used * 10 >= limit * 9:
            alerts.append(("", [escape(key), "容量", "使用率90%以上"]))
    projects = [(k, [escape(k), known_bytes(v), str(unknown_project[k]),
                     known_bytes(sum(size for size in logical[k].values() if size is not None)),
                     str(sum(size is None for size in logical[k].values()))])
                for k, v in sorted(by_project.items())]
    hold_rows = [(h.get("project", ""), [escape(h.get("project")), link(h.get("url"), key), escape(h.get("reason")), escape(h.get("next_action"))]) for key, h in holds.items()]
    moves = [("", [escape(key), escape(m["from_copy"]), escape(m["to_copy"]), escape(m.get("recorded_at")), escape(m.get("restore_ref")), escape(m.get("independent_ref"))]) for key, m in migrations.items()]
    names = sorted(set(by_project) | {h["project"] for h in holds.values() if h.get("project")})
    options = "".join(f'<option value="{html.escape(name, quote=True)}">{escape(name)}</option>'
                      for name in names)
    route_rows = [("", [escape(row.get(key)) for key in ("route", "operation", "status", "tested_bytes", "note")])
                  for row in objects(data, "routes", "route_id").values()]
    recognition_rows = [("", [escape(row.get(key)) for key in ("store_id", "purpose", "status", "reference")])
                         for row in objects(data, "recognitions", "recognition_id").values()]
    media_index = objects(data, "media", "media_id")
    physical_rows = []
    for store_id, row in stores.items():
        volume_id = row.get("volume_id")
        if volume_id is None:
            continue
        volume = volumes[volume_id]
        medium = media_index[volume["media_id"]]
        physical_rows.append(("", [
            escape(store_id), escape(volume_id), escape(volume["media_id"]), escape(medium.get("device_id")),
            escape(volume.get("partition")), escape(volume.get("filesystem")), escape(volume.get("connection")),
            AVAILABILITY[volume["state"]],
            *[known_bytes(volume.get(key)) for key in ("effective_bytes", "used_bytes", "free_bytes")],
            escape(volume.get("observed_at")), escape(volume.get("restore_status", "UNKNOWN")),
            escape(volume.get("last_restored_at")),
        ]))
    sections = [
        ("全体概要", ("保存先数", "証拠コピー数", "HOLD件数", "要確認件数"),
         [("", [str(len(stores)), str(len(copies)), str(len(holds)), str(len(alerts))])]),
        ("異常と要確認", ("案件または保存先", "対象", "状態"), alerts),
        ("HOLD案件", ("案件", "参照", "残条件", "次の操作"), hold_rows),
        ("保持期限が近い証拠", ("案件", "ファイル", "保持期限", "証拠ID"), sorted(due, key=lambda row: row[1][2])),
        ("取得期限と原本失効", ("案件", "ファイル", "区分", "期限", "注意"), retrieval_due),
        ("保存・取得経路", ("経路", "操作", "状態", "実証バイト", "条件"), route_rows),
        ("用途別認定", ("保存先ID", "用途", "状態", "根拠"), recognition_rows),
        ("容量と保存先", ("保存先", "保存先ID", "認定", "接続", "登録状態", "媒体ID", "最終接続", "最終照合", "一覧範囲", "使用", "上限", "残り", "使用率", "一覧既知", "サイズ不明件数", "出所", "観測日時", "計測範囲", "計測方法", "次回照合日", "認定根拠", "容量根拠"), capacities),
        ("物理保存領域", ("領域ID", "ボリューム", "媒体", "端末", "区画", "ファイルシステム", "接続経路",
                          "接続", "実効", "使用", "空き", "最終確認", "復元", "復元日時"), physical_rows),
        ("プロジェクト別容量", ("案件", "コピー記載量", "コピーサイズ不明", "証拠ID別論理量", "証拠ID別サイズ不明"), projects),
        ("バックアップの媒体", ("案件", "コピー", "原本", "観測"), medium_backups),
        ("原票の識別と経路", ("案件", "ファイル", "リポジトリ", "案件契約", "Issue・PR", "HEAD", "tree", "Run", "Attempt", "Job",
                      "保存経路", "規約版", "分類", "ZIP CRC根拠", "最終復元", "次回照合日"), location_details),
        ("移行候補", ("案件", "証拠", "削減見込", "保持期限", "条件"), candidates),
        ("原証拠と保存履歴", ("案件", "ファイル", "証拠ID", "ファイルID", "保存先ID", "役割", "サイズ", "SHA-256", "保持期限", "取得記録", "受領票", "独立照合", "復元", "識別"), sorted(evidence, key=lambda row: -int(row[1][6].replace(",", "").split()[0]) if row[1][6] != "不明" else 1)),
        ("照合の追記履歴", ("案件", "コピーID", "結果", "世代", "担当", "セッション", "経路", "日時 UTC"), verification_rows),
        ("移行履歴", ("記録ID", "元コピー", "先コピー", "日時", "復元", "独立照合"), moves),
    ]
    content = "".join(f'<section id="section-{index}"><h2>{title}</h2>{table(head, rows)}</section>'
                      for index, (title, head, rows) in enumerate(sections))
    navigation = "".join(f'<a href="#section-{index}">{title}</a>'
                         for index, (title, _, _) in enumerate(sections))
    store_options = "".join(f'<option value="{html.escape(k, quote=True)}">{escape(v.get("label") or k)}</option>'
                            for k, v in stores.items())
    slots = {"CONTENT": content, "OPTIONS": options, "DATE": today.isoformat(), "NAV": navigation,
             "CARDS": "".join(cards), "STORES": store_options,
             "BUILD": escape(build.get("version") or "N3"), "UPDATED": escape(build.get("updated_on"))}
    return re.sub(r"\{\{([A-Z]+)\}\}", lambda match: slots[match[1]], DOCUMENT)


DOCUMENT = """<!doctype html><html lang="ja"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'">
<title>Evidence Archive Manager {{BUILD}}</title><style>
*{box-sizing:border-box} body{margin:0;background:#edf2f4;color:#182f36;font:15px/1.6 system-ui,sans-serif}
header{background:#143c43;color:white;padding:1.5rem max(1rem,calc((100% - 74rem)/2))}
header h1{margin:0;font-size:clamp(1.4rem,4vw,2rem)}header p{margin:.3rem 0}
nav{display:flex;flex-wrap:wrap;gap:.35rem .85rem;margin:1rem 0} nav a{padding:.2rem 0}
main{max-width:76rem;margin:auto;padding:1rem} section{background:white;padding:1rem;margin:1rem 0;border:1px solid #cddbdd;border-radius:.6rem;min-width:0}
h2{font-size:1.18rem;margin:0 0 .65rem} select{max-width:100%;padding:.45rem;font:inherit}
.table{overflow:auto} table{border-collapse:collapse;min-width:100%;font-size:.87rem}
td,th{border-bottom:1px solid #d6e1e2;white-space:nowrap;text-align:left;padding:.48rem .65rem}
th{background:#e6f1ee}a{color:#14605d}a:focus,select:focus,.table:focus{outline:2px solid #006f72;outline-offset:1px}
@media(max-width:480px){main,section{padding:.75rem}section{margin:.65rem 0}td,th{padding:.4rem}}
.filters{display:flex;flex-wrap:wrap;gap:.65rem} .filters label{display:grid;gap:.2rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,19rem),1fr));gap:.8rem}
.evidence-card{border:1px solid #cddbdd;border-radius:.5rem;padding:.8rem;min-width:0;overflow-wrap:anywhere}
.evidence-card h3,.evidence-card p{margin:0 0 .4rem}
.evidence-card dl{display:grid;grid-template-columns:7rem minmax(0,1fr);margin:.4rem 0;gap:.25rem}
.evidence-card dd{margin:0}.evidence-card dt{color:#38555d}.evidence-card summary{cursor:pointer}
[hidden]{display:none!important}
</style>
<header><h1>Evidence Archive Manager {{BUILD}}</h1><p>更新日 {{UPDATED}} · 台帳生成日 {{DATE}}</p></header>
<main><nav aria-label="台帳の項目"><a href="#results">成果物</a>{{NAV}}</nav>
<section id="results"><h2>成果物</h2><div class="filters">
<label>プロジェクト<select id="project"><option value="">すべて</option>{{OPTIONS}}</select></label>
<label>保存先<select id="store"><option value="">すべて</option>{{STORES}}</select></label>
<label>保持期限<select id="deadline"><option value="">すべて</option><option value="expired">期限超過</option><option value="soon">期限30日以内</option><option value="later">31日以上</option><option value="unknown">未登録</option></select></label>
<label>照合<select id="verified"><option value="">すべて</option><option value="no">要照合</option><option value="yes">照合記録あり</option></select></label>
</div><p id="count" role="status"></p><div class="cards">{{CARDS}}</div></section>
{{CONTENT}}
<section><h2>保存と照合</h2><ol><li>保存先と対象を確認し、原物を新規ファイルとして保存する。</li><li>保存先ID、ファイルID、サイズ、SHA-256、保持期限を受領票に記録する。</li><li>別担当がファイルIDから直接取得し、サイズ、SHA-256、必要な全バイトとZIP CRCを照合する。</li><li>照合記録を追記し、原物取得・保全・案件受入の判定を記録する。</li></ol></section>
</main><script>
const fields = [...document.querySelectorAll('.filters select')];
function applyFilters() {
  const project = document.querySelector('#project').value;
  const cards = [...document.querySelectorAll('.evidence-card')];
  cards.forEach(card => {
    card.hidden = fields.some(field => field.value && card.dataset[field.id] !== field.value);
  });
  document.querySelector('#count').textContent = `${cards.filter(card => !card.hidden).length} 件`;
  document.querySelectorAll('tr[data-project]').forEach(row => {
    row.hidden = Boolean(row.dataset.project && project && row.dataset.project !== project);
  });
}
const filterKey = 'eam.filters:' + location.pathname + ':' + document.title;
try {
  const saved = JSON.parse(sessionStorage.getItem(filterKey) || '{}');
  fields.forEach(field => {
    if ([...field.options].some(option => option.value === saved[field.id])) field.value = saved[field.id];
  });
} catch (_) {
  // A local or restricted browser can disable session storage.
}
fields.forEach(field => field.addEventListener('change', () => {
  applyFilters();
  try {
    sessionStorage.setItem(filterKey, JSON.stringify(Object.fromEntries(fields.map(f => [f.id, f.value]))));
  } catch (_) {
    // Filtering itself is available even when storage is disabled.
  }
}));
applyFilters();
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


def write_catalog(data, out, journal_path=None):
    stores, copies, _, _ = validate(data)
    page = render(data, journal_path=journal_path)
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
    parser.add_argument("--journal", type=Path, help="本人用 SQLite 照合履歴を読み取る")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and "schema" not in data and "snapshots" in data:
        data = import_n2(data)
    out = args.out or Path(tempfile.mkdtemp(prefix="eam-n3-")) / "output"
    page = write_catalog(data, out, journal_path=args.journal).resolve()
    print(page)
    if not args.no_open:
        webbrowser.open(page.as_uri())


if __name__ == "__main__":
    main()
