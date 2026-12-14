"""Read-only operational view. External receipts stay the source of each judgment."""
import argparse
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import catalog


STATUSES = {"PASS", "PARTIAL", "FAIL", "HOLD", "BLOCKED", "UNKNOWN", "NOT_TESTED", "N/A"}
CLASSIFICATIONS = {"C0", "C1", "C2", "C3", "CU"}
IDENTITY_FIELDS = ("actor", "session", "execution", "workspace")
RUN_FIELDS = ("runId", "attempt", "artifactId", "head", "tree")
JST = timezone(timedelta(hours=9), name="JST")
TABLES = (
    "devices", "media", "stores", "certifications", "cases", "evidence", "receipts",
    "verifications", "periodicChecks", "restores", "capacity", "deadlines", "incidents",
    "approvalHistory", "workload", "failureComparisons",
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
    if any(str(record[key]) != str(item[key]) for key in RUN_FIELDS for record in (receipt, verification)
           if key in record and item.get(key) is not None and record[key] is not None):
        return "FAIL", "同一性の適用先となる実行・試行・固定版の識別情報が不一致"
    if "FAIL" in (supported_status(receipt), supported_status(verification), verification.get("formatStatus")):
        return "FAIL", "取得・ハッシュまたは形式検査の不一致"
    if verification.get("source") and (
            any(receipt.get(field) is not None and verification.get(field) is not None
                and receipt[field] != verification[field] for field in ("sha256", "size"))
            or verification.get("bytesEqual") is False):
        return "FAIL", "保存受領票とのサイズ・SHA-256・全バイト照合の不一致"
    if item.get("workingClassification") == "CU":
        return "HOLD", "未確定の情報分類を担当者が確認する"
    if (receipt.get("storeId") != certificate.get("storeId")
            or case["project"] not in certificate.get("projects", [])
            or item.get("class") not in certificate.get("classes", [])
            or (certificate.get("evidenceIds") is not None and item["id"] not in certificate["evidenceIds"])):
        return "HOLD", "認定範囲外"
    if certification_status(certificate, store, as_of) != "PASS":
        return "HOLD", "保存先の認定・接続・認定条件を確認"
    if not receipt.get("retainUntil") or iso_date(receipt["retainUntil"]) < as_of:
        return "HOLD", "保持期限が未設定または超過"
    missing = automatic_actions(item, case, receipt, verification)
    if missing:
        return "HOLD", " ／ ".join(missing)
    saved = observation_time(receipt["savedAt"])
    verified = observation_time(verification["observedAt"])
    if verified < saved or verified.date() > as_of or saved.date() > as_of:
        return "HOLD", "基準日以前の保存・保存後の照合が必要"
    if (iso_date(receipt["retainUntil"]) < next_year(saved.date())
            and not receipt.get("retentionExceptionSource")):
        return "HOLD", "原則1年以上の保持または案件別例外承認が必要"
    return "PASS", ""

def automatic_actions(item, case, receipt, verification):
    """Explain incomplete or nonindependent observations without filling them in."""
    if not receipt or not verification:
        return ["保存受領票と、別担当による直接取得・照合の記録を添付する"]
    actions = []
    if (not all(re.fullmatch(r"[0-9a-f]{40}", case.get(key) or "") for key in ("head", "tree"))
            or any(item.get(key) != case[key] for key in ("head", "tree"))
            or not item.get("runId") or not item.get("source")):
        actions.append("Run、固定HEAD/tree、取得根拠を実行記録で照合する")
    if not receipt.get("savedAt") or not receipt.get("locator") or supported_status(receipt) != "PASS":
        actions.append("保存日時、再取得参照、有効な保存受領票を照合する")
    if (not verification.get("observedAt") or supported_status(verification) != "PASS"
            or verification.get("direct") is not True):
        actions.append("別担当が保存先から直接取得し、取得日時・根拠を追記する")
    if (type(receipt.get("size")) is not int or receipt["size"] < 0
            or not re.fullmatch(r"[0-9a-f]{64}", receipt.get("sha256") or "")
            or any(verification.get(key) != receipt[key] for key in ("sha256", "size"))
            or (item.get("byteComparisonRequired", True) and verification.get("bytesEqual") is not True)):
        actions.append("サイズ・SHA-256と、適用条件で必要な全バイト照合を記録する")
    if verification.get("formatStatus") != "PASS":
        actions.append("直接取得した証拠の形式検査を記録する")

    labels = {"actor": "担当", "session": "セッション", "execution": "実行", "workspace": "作業領域"}
    for field in IDENTITY_FIELDS:
        missing = [name for name, record in (("保存", receipt), ("照合", verification)) if not record.get(field)]
        if missing:
            actions.append(f"{'・'.join(missing)}側の{labels[field]}識別記録を確認する")
        elif receipt[field] == verification[field]:
            actions.append(f"{labels[field]}が同じ。別の{labels[field]}による照合記録を確認する")
    return actions


def observation(status="UNKNOWN", source=None, detail=None):
    return {"status": status, "source": source, "detail": detail}


def recorded_observation(row):
    if not row:
        return observation()
    return observation(supported_status(row), row.get("source"), row.get("detail") or row.get("notes"))


def evidence_axes(item, receipt, verification, auto_status, auto_reason, certificate, store, as_of):
    receipt = receipt if receipt and receipt.get("evidenceId") == item["id"] else {}
    verification = verification if (receipt and verification and verification.get("receiptId") == receipt.get("id")
                                    and verification.get("evidenceId") == item["id"]) else {}
    source = verification.get("source")
    attributed = source and verification.get("direct") is True
    availability = item.get("availability")
    presence = "UNKNOWN"
    if receipt and availability == "MISSING" and item.get("availabilitySource") and store.get("state") == "CONNECTED":
        presence = "MISSING"
    elif availability == "PRESENT" and item.get("availabilitySource"):
        presence = "PRESENT"
    retrieval = "UNKNOWN"
    if attributed:
        retrieval = supported_status(verification)
    if store.get("state") in {"OFFLINE", "DISCONNECTED"}:
        retrieval = "BLOCKED"

    identity = "UNKNOWN"
    detail = None
    if attributed:
        if verification.get("bytesEqual") is False or any(
                receipt.get(key) is not None and verification.get(key) is not None and receipt[key] != verification[key]
                for key in ("size", "sha256")):
            identity = "FAIL"
        elif (type(receipt.get("size")) is int and verification.get("size") == receipt["size"]
              and re.fullmatch(r"[0-9a-f]{64}", receipt.get("sha256") or "")
              and verification.get("sha256") == receipt["sha256"]):
            identity = "PASS" if verification.get("bytesEqual") is True or not item.get("byteComparisonRequired", True) else "PARTIAL"
            detail = "全バイト・サイズ・SHA-256一致" if verification.get("bytesEqual") is True else "サイズ・SHA-256一致"
    if verification.get("previousReceiptBytesEqual") is True and verification.get("bytesEqual") is None:
        detail = "比較基準は受領票。一致確認は上流原物の同一性を表さない"

    classification = item.get("workingClassification")
    category = classification if classification in CLASSIFICATIONS else "UNKNOWN"
    formal = item.get("preservation")
    if not formal and item.get("formalReceiptUrl"):
        formal = {"status": item.get("formalDecision", "UNKNOWN"), "source": item["formalReceiptUrl"]}
    eligibility = certificate.get("status", "UNKNOWN")
    if eligibility == "PASS" and (
            receipt.get("storeId") != certificate.get("storeId")
            or item.get("project") not in certificate.get("projects", [])
            or item.get("class") not in certificate.get("classes", [])
            or (certificate.get("evidenceIds") is not None and item["id"] not in certificate["evidenceIds"])):
        eligibility = "HOLD"

    retain_until = receipt.get("retainUntil")
    next_check = item.get("nextCheckOn") or (certificate.get("plannedPeriodicCheckOn") if eligibility == "PASS" else None)
    return {
        "existence": observation(presence, item.get("availabilitySource")),
        "temporaryRescue": recorded_observation(item.get("temporaryRescue")),
        "saved": recorded_observation(receipt),
        "retrieval": observation(retrieval, source),
        "identity": observation(identity, source, detail),
        "integrity": observation(verification.get("formatStatus") if attributed else "UNKNOWN", source),
        "provenance": recorded_observation(item.get("provenance")),
        "classification": observation(category, item.get("classificationSource") or item.get("classificationReceipt"),
                                      item.get("classificationDetail")),
        "eligibility": observation(eligibility, certificate.get("source")),
        "preservation": recorded_observation(formal),
        "automaticCheck": observation(auto_status, detail=auto_reason),
        "restore": recorded_observation(item.get("restore")),
        "independentReview": recorded_observation(item.get("independentReview")),
        "retention": {"status": ("EXPIRED" if iso_date(retain_until) < as_of else "SCHEDULED") if retain_until else "UNKNOWN",
                      "date": retain_until, "source": receipt.get("source")},
        "nextCheck": {"status": ("OVERDUE" if iso_date(next_check) < as_of else "SCHEDULED") if next_check else "UNKNOWN",
                      "date": next_check, "source": item.get("nextCheckSource") or certificate.get("source")},
    }


def domain_comparisons(requests, stores, as_of):
    if not requests:
        return []
    from intake import compare_domains

    result = []
    for request in requests:
        left = stores.get(request.get("leftStoreId"))
        right = stores.get(request.get("rightStoreId"))
        if not left or not right or left["id"] == right["id"]:
            raise ValueError("故障領域の比較には別々の登録済み保存先が必要です")
        assessments = compare_domains(left.get("fault_profile") or {}, right.get("fault_profile") or {}, on=as_of)
        result.append({**request, "assessments": assessments})
    return result


def verify_public_view(view):
    """Reject accidental promotion of owner data and known private locators."""
    if view["mode"] != "synthetic":
        raise ValueError("公開出力には合成台帳を指定してください")
    sensitive_keys = re.compile(
        r"(?:owner[-_]?only|raw[-_]?locator|private[-_]?locator|drive[-_]?file[-_]?id|object[-_]?id"
        r"|file[-_]?object[-_]?id|account[-_]?email|auth[-_]?token|access[-_]?token|api[-_]?key)",
        re.IGNORECASE,
    )
    fragments = (
        r"drive\.google\.com/(?:file/d/|drive/(?:u/\d+/)?folders/|open\?)",
        r"chatgpt\.com/(?:library|api/library)|libfile[_-]",
        r"file\s*:[\\/]|(?:^|\s)[\\/]{2}[^\\/\s]+[\\/]",
        r"/(?:workspace|Users|home|tmp|mnt|media|private)/|(?<![\w])[A-Za-z]:[\\/]",
        r"(?:Bearer\s+[A-Za-z0-9_.-]{8,}|gh[pousr]_[A-Za-z0-9_]{12,}|sk-(?:proj-)?[A-Za-z0-9_-]{12,})",
    )
    private_string = re.compile("|".join(fragments), re.IGNORECASE)
    pending = [view]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            if any(sensitive_keys.fullmatch(key) for key in value):
                raise ValueError("公開出力に本人用参照または資格情報の項目があります")
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
        elif isinstance(value, str) and private_string.search(value):
            raise ValueError("公開出力に本人用参照または資格情報に一致する形式があります")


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
        {**row, "recordedStatus": supported_status(row),
         "status": certification_status(row, rows["stores"][row["storeId"]], as_of),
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
                receipt = rows["receipts"].get(item.get("receiptId"))
                verification = rows["verifications"].get(item.get("verificationId"))
                store = rows["stores"].get((receipt or {}).get("storeId"), {})
                axes = evidence_axes(item, receipt, verification, status, reason, certificate, store, as_of)
                actions = automatic_actions(item, case, receipt, verification) if status == "HOLD" else []
                if status == "HOLD" and reason and reason != " ／ ".join(actions):
                    actions.insert(0, reason)
                evidence_view.append({**item, "status": status, "receipt": receipt, "axes": axes,
                                      "automaticActions": actions})
        recorded = supported_status(case.get("preservation"))
        certificate_state = certificate.get("status", "UNKNOWN")
        if "FAIL" in results or recorded == "FAIL":
            preservation = "FAIL"
        elif recorded == "PASS" and (not results or set(results) != {"PASS"} or certificate_state != "PASS"):
            preservation = "HOLD"
        else:
            preservation = recorded
        automatic = "NOT_TESTED"
        if "FAIL" in results:
            automatic = "FAIL"
        elif results:
            automatic = "PASS" if set(results) == {"PASS"} and certificate_state == "PASS" else "HOLD"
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
                      "preservation": preservation, "recordedPreservation": recorded,
                      "automaticCheck": automatic, "certification": certificate_state})
    deadlines = []
    for row in rows["deadlines"].values():
        expires = observation_time(row["expiresAt"]).astimezone(JST) if row.get("expiresAt") else None
        until = expires.date() if expires else iso_date(row["date"]) if row.get("date") else None
        state = "UNKNOWN"
        if until:
            if expires and until == as_of:
                state = "DUE_TODAY"
            else:
                state = "OVERDUE" if until < as_of else "UPCOMING" if until <= as_of + timedelta(days=30) else "SCHEDULED"
        completion = row.get("completedAt") or row.get("completedOn")
        completed_at = observation_time(completion).astimezone(JST) if completion and len(completion) != 10 else None
        completed = completed_at.date() if completed_at else iso_date(completion) if completion else None
        if completed and row.get("source") and completed <= as_of:
            state = "COMPLETED_LATE" if until and completed > until else "COMPLETED"
            if expires and completed == until:
                if completed_at is None:
                    state = "COMPLETED_TIME_UNKNOWN"
                elif completed_at > expires:
                    state = "COMPLETED_LATE"
        deadlines.append({**row, "date": until.isoformat() if until else None, "status": state,
                          "expiresAtJst": expires.isoformat() if expires else None,
                          "completedOn": completed.isoformat() if completed else None})
    deadlines.extend({"id": f"certification:{row['id']}", "kind": "認定有効期限", "date": row["expires"],
                      "certificationId": row["id"], "responsible": row.get("responsible"), "status":
                      "OVERDUE" if iso_date(row["expires"]) < as_of else
                      "UPCOMING" if iso_date(row["expires"]) <= as_of + timedelta(days=30) else "SCHEDULED"}
                     for row in certificates if row.get("expires"))
    events = [
        {**row, "kind": row.get("kind", table), "status": supported_status(row)}
        for table in ("periodicChecks", "restores", "incidents")
        for row in rows[table].values()
    ]
    return {**{table: list(rows[table].values()) for table in ("devices", "media", "stores", "receipts", "verifications")},
            "mode": mode, "asOf": as_of.isoformat(), "certifications": certificates, "cases": cases,
            "evidence": evidence_view, "deadlines": deadlines, "events": events,
            "capacityHistory": list(rows["capacity"].values()),
            "approvalHistory": list(rows["approvalHistory"].values()),
            "workload": list(rows["workload"].values()),
            "failureComparisons": domain_comparisons(rows["failureComparisons"].values(), rows["stores"], as_of),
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
    parser.add_argument("--public", action="store_true", help="合成台帳の公開用出力を検査する")
    parser.add_argument("--ledger", action="store_true", help="台帳の手動バックアップと合成受付の操作を有効にする")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=catalog.journal.unique_object)
    if args.n3:
        data = import_n3(catalog.import_n2(data) if data.get("schema") == 2 else data)
    if args.workbench:
        data["cases"] = data.get("cases", []) + import_workbench(json.loads(args.workbench.read_text(encoding="utf-8")))
    if "integration" in data:
        from integrated import build_view
        view = build_view(data, args.as_of)
    else:
        view = make_view(data, args.as_of)
    if "legacyCopies" in data:
        view["legacyCopies"] = data["legacyCopies"]
    if args.public:
        verify_public_view(view)
        if args.ledger:
            verify_public_view(data)
    payload = json.dumps(view, ensure_ascii=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("ops-view.html").read_text(encoding="utf-8")
    if template.count("__OPS_DATA__") != 1:
        raise ValueError("テンプレートに台帳の差し込み位置が必要です")
    substitutions = {
        "__OPS_DATA__": payload,
        "__LEDGER_DATA__": "",
        "/* __LEDGER_SCRIPT__ */": "",
    }
    if args.ledger:
        data.setdefault("ledgerEntries", [])
        substitutions["__LEDGER_DATA__"] = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        substitutions["/* __LEDGER_SCRIPT__ */"] = Path(__file__).with_name("ledger-view.js").read_text(encoding="utf-8")
    pattern = "|".join(re.escape(key) for key in substitutions)
    with args.output.open("x", encoding="utf-8", newline="\n") as output:
        output.write(re.sub(pattern, lambda match: substitutions[match[0]], template))



if __name__ == "__main__":
    main()
