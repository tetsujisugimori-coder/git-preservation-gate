"""Read-only operational view. External receipts stay the source of each judgment."""
import argparse
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import catalog


STATUSES = {"PASS", "PARTIAL", "FAIL", "HOLD", "BLOCKED", "UNKNOWN", "NOT_TESTED", "N/A"}
TABLES = (
    "devices", "media", "stores", "certifications", "cases", "evidence", "receipts",
    "verifications", "periodicChecks", "restores", "capacity", "deadlines", "incidents",
)


def iso_date(value):
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("日付は YYYY-MM-DD を指定してください")
    return parsed


def observation_time(value):
    timestamp = datetime.fromisoformat(value)
    if timestamp.utcoffset() is None:
        raise ValueError("観測にはタイムゾーン付き日時が必要です")
    return timestamp


def next_year(day):
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def latest(entries, key):
    return max(entries, key=lambda row: observation_time(row[key]), default=None)


def supported_status(row):
    if not row:
        return "NOT_TESTED"
    status = row.get("status", "UNKNOWN")
    if status not in STATUSES:
        raise ValueError("判定値が不明です")
    return status if row.get("source") or status != "PASS" else "UNKNOWN"


def fixed_status(case, key):
    result = case.get(key)
    status = supported_status(result)
    if status == "PASS" and (
            not all(re.fullmatch(r"[0-9a-f]{40}", case.get(field, "")) for field in ("head", "tree"))
            or any(result.get(field) != case[field] for field in ("head", "tree"))):
        return "HOLD"
    return status


def certification_status(certificate, store, as_of):
    status = supported_status(certificate)
    if status != "PASS":
        return status
    bounds = (certificate.get("effectiveOn"), certificate.get("expires"))
    if not all(bounds) or iso_date(bounds[0]) > as_of:
        return "HOLD"
    if as_of > iso_date(bounds[1]):
        return "EXPIRED"
    if (not store or store.get("state") != "CONNECTED"
            or not store.get("conditions") or store.get("conditions") != certificate.get("conditions")
            or not certificate.get("projects") or not certificate.get("classes")
            or "retain" not in certificate.get("operations", [])):
        return "HOLD"
    return "PASS"


def capacity_view(store, observations, as_of):
    row = latest((item for item in observations if item["storeId"] == store["id"]
                  and observation_time(item["observedAt"]).date() <= as_of), "observedAt")
    if row is None:
        return {"storeId": store["id"], "status": "UNKNOWN"}
    total, used = row.get("total"), row.get("used")
    if total is None or used is None:
        return {**row, "status": "UNKNOWN", "free": None}
    if type(total) is not int or type(used) is not int or not 0 <= used <= total or total == 0:
        raise ValueError("容量は 0 ≤ 使用 ≤ 総量（総量は正）の整数バイトを指定してください")
    if not row.get("source") or not row.get("scope"):
        raise ValueError("容量観測の取得元と計測範囲が必要です")
    level = next(status for threshold, status in (
        (95, "STOP_ROUTINE_WRITES"), (85, "DISTRIBUTE"), (70, "CAUTION"), (0, "NORMAL")
    ) if used * 100 >= total * threshold)
    return {**row, "free": total - used, "status": level}


def evidence_status(item, case, rows, as_of):
    receipt = rows["receipts"].get(item.get("receiptId"))
    verification = rows["verifications"].get(item.get("verificationId"))
    if (verification and verification.get("evidenceId") == item["id"]
            and item.get("caseId") == case["id"] and item.get("project") == case["project"]
            and case.get("head") and case.get("tree")
            and all(item.get(field) == case[field] for field in ("head", "tree"))
            and verification.get("source") and supported_status(verification) == "FAIL"):
        return "FAIL", "当該証拠の独立照合失敗"
    if (receipt and receipt.get("evidenceId") == item["id"] and item.get("project") == case["project"]
            and item.get("caseId") == case["id"]):
        store = rows["stores"].get(receipt.get("storeId"), {})
        if supported_status(receipt) == "FAIL" and receipt.get("source"):
            return "FAIL", "当該証拠の保存受領票がFAIL"
        if item.get("availability") == "MISSING" and item.get("availabilitySource") and store.get("state") == "CONNECTED":
            return "FAIL", "保存先で消失を観測"
    if not receipt or not verification:
        return "HOLD", "保存受領票または独立照合が未確認"
    certificate = rows["certifications"].get(case.get("certificationId"), {})
    store = rows["stores"].get(receipt.get("storeId"), {})
    if (item.get("project") != case["project"] or item.get("caseId") != case["id"]
            or any(record.get("evidenceId") != item["id"] for record in (receipt, verification))
            or verification.get("receiptId") != receipt["id"]):
        return "FAIL", "案件・証拠・受領票・保存先の対応不一致"
    if "FAIL" in (supported_status(receipt), supported_status(verification), verification.get("formatStatus")):
        return "FAIL", "取得・ハッシュまたは形式検査の不一致"
    if verification.get("source") and (
            any(receipt.get(field) is not None and verification.get(field) is not None
                and receipt[field] != verification[field] for field in ("sha256", "size"))
            or verification.get("bytesEqual") is False):
        return "FAIL", "保存受領票とのサイズ・SHA-256・全バイト照合の不一致"
    if (receipt.get("storeId") != certificate.get("storeId")
            or case["project"] not in certificate.get("projects", [])
            or item.get("class") not in certificate.get("classes", [])
            or (certificate.get("evidenceIds") is not None and item["id"] not in certificate["evidenceIds"])):
        return "HOLD", "認定範囲外"
    if not receipt.get("retainUntil") or iso_date(receipt["retainUntil"]) < as_of:
        return "HOLD", "保持期限が未設定または超過"
    if (case.get("head") is None or case.get("tree") is None
            or any(item.get(field) != case[field] for field in ("head", "tree"))
            or not item.get("runId") or not item.get("source") or not receipt.get("savedAt")
            or not receipt.get("locator") or not verification.get("observedAt")
            or type(receipt.get("size")) is not int or receipt["size"] < 0
            or not re.fullmatch(r"[0-9a-f]{64}", receipt.get("sha256", ""))
            or verification.get("sha256") != receipt["sha256"]
            or verification.get("size") != receipt["size"]
            or supported_status(receipt) != "PASS" or supported_status(verification) != "PASS"
            or verification.get("direct") is not True
            or not receipt.get("actor") or not verification.get("actor")
            or any(not receipt.get(key) or not verification.get(key) or receipt[key] == verification[key]
                   for key in ("actor", "session", "execution", "workspace"))
            or verification.get("formatStatus") != "PASS"
            or (item.get("byteComparisonRequired", True) and verification.get("bytesEqual") is not True)):
        return "HOLD", "固定版・原物来歴・直接取得・同一性・独立照合の成立を確認できない"
    saved = observation_time(receipt["savedAt"])
    verified = observation_time(verification["observedAt"])
    if verified < saved or verified.date() > as_of or saved.date() > as_of:
        return "HOLD", "基準日以前の保存・保存後の照合が必要"
    if (iso_date(receipt["retainUntil"]) < next_year(saved.date())
            and not receipt.get("retentionExceptionSource")):
        return "HOLD", "原則1年以上の保持または案件別例外承認が必要"
    return "PASS", ""


def make_view(data, as_of):
    mode = data.get("mode")
    if data.get("schema") != "eam-operations-1" or mode not in {"owner", "synthetic"}:
        raise ValueError("運用台帳の版と用途を指定してください")
    rows = {name: catalog.objects(data, name, "id") for name in TABLES}
    for name in TABLES:
        if any(row.get("mode", mode) != mode for row in rows[name].values()):
            raise ValueError("本人用記録と合成データの混在")
    if any(row.get("storeId") not in rows["stores"] for row in (
            *rows["certifications"].values(), *rows["capacity"].values(), *rows["receipts"].values())):
        raise ValueError("未登録の保存先")
    certificates = [
        {**row, "status": certification_status(row, rows["stores"][row["storeId"]], as_of),
         "impacted": [case["id"] for case in rows["cases"].values() if case.get("certificationId") == row["id"]]}
        for row in rows["certifications"].values()
    ]
    certificate_index = {row["id"]: row for row in certificates}
    cases = []
    evidence_view = []
    for case in rows["cases"].values():
        certificate = certificate_index.get(case.get("certificationId"), {})
        reasons = list(case.get("reasons", []))
        results = []
        for key in case.get("evidenceIds", []):
            item = rows["evidence"].get(key)
            status, reason = evidence_status(item, case, rows, as_of) if item else ("HOLD", "証拠台帳に未登録")
            results.append(status)
            if reason:
                reasons.append(f"{key}: {reason}")
            if item:
                evidence_view.append({**item, "status": status, "receipt": rows["receipts"].get(item.get("receiptId"))})
        recorded = supported_status(case.get("preservation"))
        certificate_state = certificate.get("status", "UNKNOWN")
        if "FAIL" in results or recorded == "FAIL":
            preservation = "FAIL"
        elif recorded == "PASS" and (not results or set(results) != {"PASS"} or certificate_state != "PASS"):
            preservation = "HOLD"
        else:
            preservation = recorded
        if case.get("certificationId") and certificate_state != "PASS":
            reasons.append("参照する認定の有効性・現条件を確認")
        references = list(case.get("references", []))
        for key, label in (("technical", "技術判定"), ("ci", "正式CI"), ("review", "独立審査"),
                           ("preservation", "保全票"), ("acceptance", "PR受入"), ("publication", "公開")):
            record = case.get(key, {})
            if record.get("source"):
                references.append({"label": label, "url": record["source"]})
        cases.append({**case, "reasons": list(dict.fromkeys(reasons)), "references": references,
                      **{key: fixed_status(case, key) for key in ("technical", "ci", "review", "acceptance", "publication")},
                      "preservation": preservation, "certification": certificate_state})
    deadlines = []
    for row in rows["deadlines"].values():
        until = iso_date(row["date"]) if row.get("date") else None
        state = "UNKNOWN"
        if until:
            state = "OVERDUE" if until < as_of else "UPCOMING" if until <= as_of + timedelta(days=30) else "SCHEDULED"
        if row.get("completedOn") and row.get("source") and iso_date(row["completedOn"]) <= as_of:
            state = "COMPLETED_LATE" if until and iso_date(row["completedOn"]) > until else "COMPLETED"
        deadlines.append({**row, "status": state})
    events = [
        {**row, "kind": row.get("kind", table), "status": supported_status(row)}
        for table in ("periodicChecks", "restores", "incidents")
        for row in rows[table].values()
    ]
    return {**{table: list(rows[table].values()) for table in ("devices", "media", "stores", "receipts", "verifications")},
            "mode": mode, "asOf": as_of.isoformat(), "certifications": certificates, "cases": cases,
            "evidence": evidence_view, "deadlines": deadlines, "events": events,
            "capacityHistory": list(rows["capacity"].values()),
            "capacity": [capacity_view(store, rows["capacity"].values(), as_of) for store in rows["stores"].values()]}


def import_n3(data):
    """Preserve N3 inputs and surface records without inferring certifications or receipts."""
    stores, copies, holds, _ = catalog.validate(data)
    cases = [{"id": key, "project": row["project"], "title": key, "reasons": [row["reason"]],
              "preservation": {"status": "HOLD"}} for key, row in holds.items()]
    project_cases = {}
    for project in sorted({row["project"] for row in copies.values()}):
        matching = [row["id"] for row in cases if row["project"] == project]
        if len(matching) == 1:
            project_cases[project] = matching[0]
            continue
        key = f"legacy:{project}"
        while any(row["id"] == key for row in cases):
            key += ":copies"
        project_cases[project] = key
        cases.append({"id": key, "project": project, "title": "旧台帳の保存記録",
                      "preservation": {"status": "UNKNOWN"}})
    capacities = [{"id": f"legacy:{key}", "storeId": key, "total": row.get("limit_bytes"),
                   "used": row.get("used_bytes"), "source": row.get("capacity_method"),
                   "scope": row.get("capacity_scope"), "observedAt": row["observed_at"], "basis": row["capacity_basis"]}
                  for key, row in stores.items() if row.get("observed_at") and row.get("capacity_method")
                  and row.get("capacity_scope") and row.get("capacity_basis") in {"MEASURED", "REGISTERED", "ESTIMATE"}]
    return {
        "schema": "eam-operations-1", "mode": "owner",
        "stores": [{**row, "id": key} for key, row in stores.items()],
        "devices": [{**row, "id": row["device_id"]} for row in data.get("devices", [])],
        "media": [{**row, "id": row["media_id"], "deviceId": row.get("device_id"),
                   "failureDomain": row.get("failure_domain")} for row in data.get("media", [])],
        "cases": cases,
        "capacity": capacities,
        "deadlines": [
            {"id": f"{key}:{kind}", "kind": kind, "caseId": project_cases[row["project"]], "date": row[field][:10]}
            for key, row in copies.items()
            for field, kind in (("retain_until", "長期保持"), ("retrieve_by", "取得期限"), ("source_expires_at", "原本失効"), ("next_check_on", "定期照合"))
            if row.get(field)
        ],
        "legacyCopies": list(copies.values()),
    }



def import_workbench(data):
    """Map PR #55 records conservatively and keep source observations separate."""
    if data.get("version") != 1 or not isinstance(data.get("cases"), list):
        raise ValueError("レビュー基盤の版が不明です")
    return [{
        "id": f"review-{index}", "project": row["project"], "title": row["title"],
        "head": row.get("head") or "", "tree": row.get("tree") or "",
        "reasons": [row["summary"]] if row.get("summary") else [],
        "preservation": {"status": "UNKNOWN"},
        "approval": row.get("owner_review", "UNKNOWN"), "references": row.get("sources", []),
    } for index, row in enumerate(data["cases"], 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--as-of", type=iso_date, required=True)
    parser.add_argument("--n3", action="store_true")
    parser.add_argument("--workbench", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=catalog.journal.unique_object)
    if args.n3:
        data = import_n3(catalog.import_n2(data) if data.get("schema") == 2 else data)
    if args.workbench:
        data["cases"] = data.get("cases", []) + import_workbench(json.loads(args.workbench.read_text(encoding="utf-8")))
    view = make_view(data, args.as_of)
    if "legacyCopies" in data:
        view["legacyCopies"] = data["legacyCopies"]
    payload = json.dumps(view, ensure_ascii=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("ops-view.html").read_text(encoding="utf-8")
    if template.count("__OPS_DATA__") != 1:
        raise ValueError("テンプレートに台帳の差し込み位置が必要です")
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(template.replace("__OPS_DATA__", payload))


if __name__ == "__main__":
    main()
