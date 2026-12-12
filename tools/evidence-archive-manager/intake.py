"""Plan controlled evidence intake and register an independently verified receipt.

This executable trial accepts explicit synthetic context records. It reads
local inputs and can make a new synthetic local copy or register the receipt.
It issues no provider requests. Owner intake is held until authoritative
approval and access observations can be revalidated through an active adapter.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import journal

JST = timezone(timedelta(hours=9))
GENERAL_CLASSES = {"C0", "C1", "GENERAL_CI_ORIGINAL", "NONCONFIDENTIAL_GENERAL"}
CASE_CLASSES = GENERAL_CLASSES | {"C2", "C3"}
DIMENSIONS = ("actor", "session", "execution", "workspace")
FIXED = ("id", "project", "repo", "runId", "attempt", "artifactId", "kind", "head", "tree")


class Hold(ValueError):
    """The caller can retain inputs and resume when the requirement is met."""


def _known(value):
    return isinstance(value, str) and bool(value.strip()) and value not in {"UNKNOWN", "NOT_TESTED", "N/A"}


def _fields(record, keys):
    return isinstance(record, dict) and all(_known(record.get(key)) for key in keys)


def _contains(record, key, value):
    values = record.get(key)
    return isinstance(values, list) and value in values


def _date(value):
    if not isinstance(value, str):
        raise ValueError("date required")
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("use YYYY-MM-DD")
    return result


def _stamp(value):
    if not isinstance(value, str):
        raise ValueError("time required")
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("time with UTC offset required")
    return result


def _effective(row, on):
    if not _fields(row, ("id", "source")) or row.get("status") != "PASS":
        return False
    try:
        return _date(row.get("effectiveOn")) <= on <= _date(row.get("expires"))
    except ValueError:
        return False


def _compare(left, right, *fields):
    if not _fields(left, fields) or not _fields(right, fields):
        return "UNKNOWN"
    return ("SHARED" if all(left[key] == right[key] for key in fields)
            else "INDEPENDENT")


def _joint(*checks):
    if "SHARED" in checks:
        return "SHARED"
    return "INDEPENDENT" if all(state == "INDEPENDENT" for state in checks) else "UNKNOWN"


def _dependency(left, right, group, isolated):
    if not left or not right:
        return "UNKNOWN"
    if any(row.get(isolated) is True and _known(row.get(group)) for row in (left, right)):
        return "UNKNOWN"
    if any(row.get(isolated) is True for row in (left, right)):
        return "INDEPENDENT"
    return _compare(left, right, group)


def _observed_domain(profile, on):
    if (_fields(profile, ("source", "observedAt")) and profile.get("observationStatus") == "PASS"
            and _evidence_time(profile["observedAt"], on)):
        return profile
    return {}


def compare_domains(left, right, on=None):
    """Compare observed structural dependencies per cause, effective as of a date."""
    on = on or datetime.now(JST).date()
    left, right = (_observed_domain(profile, on) for profile in (left, right))
    provider = _compare(left, right, "provider")
    sso = _dependency(left, right, "account_dependency", "account_isolated")
    account = _joint(_compare(left, right, "provider", "account"), sso)
    device = _compare(left, right, "device")
    media = _compare(left, right, "media")
    filesystem = _compare(left, right, "filesystem")
    sync = _dependency(left, right, "sync_group", "sync_isolated")
    credential = _joint(_compare(left, right, "credential"), sso)
    disconnected = any(row.get("connected") is False and row.get("offline_isolated") is True
                       for row in (left, right))
    ransomware = _joint(sync, device, credential)
    if disconnected and (media, sync) == ("INDEPENDENT", "INDEPENDENT"):
        ransomware = "INDEPENDENT"
    return {
        "provider_outage": provider,
        "account_lockout": account,
        "device_failure": device,
        "media_failure": media,
        "filesystem_failure": filesystem,
        "sync_propagation": sync,
        "credential_compromise": credential,
        "accidental_deletion": _joint(sync, credential),
        "ransomware": ransomware,
    }


def _allows_classified_scope(item, cert, operation):
    return (all(_contains(cert, key, item[field]) for key, field in
                (("projects", "project"), ("classes", "class"), ("purposes", "purpose")))
            and _contains(cert, "operations", operation)
            and ("evidenceIds" not in cert or _contains(cert, "evidenceIds", item["id"])))


def _capacity(store, size, on):
    capacity = store.get("capacity", {})
    if not isinstance(capacity, dict) or not _fields(capacity, ("scope", "source", "basis", "observedAt")):
        return None
    try:
        observed = _stamp(capacity["observedAt"]).astimezone(JST).date()
    except ValueError:
        return None
    total, used = capacity.get("total"), capacity.get("used")
    if (type(total) is not int or type(used) is not int or total <= 0
            or not 0 <= used <= total or observed > on):
        return None
    projected = used + size
    if projected > total:
        return "INSUFFICIENT"
    return next(label for threshold, label in (
        (95, "STOP_ROUTINE_WRITES"), (85, "DISTRIBUTE"), (70, "CAUTION"), (0, "NORMAL"),
    ) if projected * 100 >= total * threshold)


def _distinct_copy(context, on):
    second = context.get("secondary", {})
    names = ("store", "certificate", "retention", "saver", "verification")
    if not isinstance(second, dict) or any(not isinstance(second.get(name), dict) for name in names):
        return False
    second_store, second_cert, retention, saver, record = (second[name] for name in names)
    store, item = context["store"], context["evidence"]
    profile = second_store.get("fault_profile", {})
    connected = second_store.get("state") == "CONNECTED"
    offline = (second_store.get("state") == "OFFLINE" and isinstance(profile, dict)
               and profile.get("connected") is False and profile.get("offline_isolated") is True)
    if (not _fields(second_store, ("id", "conditions", "regionId"))
            or second_store["id"] == store.get("id") or not (connected or offline)
            or not _effective(second_cert, on)
            or second_cert.get("storeId") != second_store["id"]
            or second_cert.get("conditions") != second_store["conditions"]
            or second_cert.get("regionId") != second_store["regionId"]
            or not _allows_classified_scope(item, second_cert, "retain")
            or second_cert.get("longRetention") is not True
            or not _owner_access(second_store, on) or not _retention_matches(retention, second_cert, on)
            or not _fields(saver, (*DIMENSIONS, "credential", "principal", "source"))
            or saver["principal"] != second_store["access"]["principal"]
            or not _fields(record, (*DIMENSIONS, "credential", "source", "objectId", "observedAt", "savedAt"))
            or not _separate_sides(saver, record, second_cert)
            or record.get("status") != "PASS" or record.get("direct") is not True
            or record.get("bytesEqual") is not True or record.get("formatStatus") != "PASS"
            or record.get("storeId") != second_store["id"] or record.get("regionId") != second_store["regionId"]
            or any(record.get(key) != item[key] for key in (*FIXED, "sha256", "size"))
            or not _evidence_time(record.get("observedAt"), on)
            or not _evidence_time(record.get("savedAt"), on)
            or _stamp(record["observedAt"]) < _stamp(record["savedAt"])):
        return False
    threats = context["certificate"].get("requiredFailureThreats")
    if not isinstance(threats, list) or not threats:
        return False
    comparison = compare_domains(store.get("fault_profile", {}), profile, on)
    return all(isinstance(threat, str) and comparison.get(threat) == "INDEPENDENT" for threat in threats)


def _separate_sides(saver, reader, cert):
    return (all(reader.get(field) != saver[field] for field in DIMENSIONS)
            and (reader.get("credential") != saver["credential"]
                 or cert.get("allowsSameOwnerCredential") is True))


def _evidence_time(value, on):
    try:
        return _stamp(value).astimezone(JST).date() <= on
    except ValueError:
        return False


def _owner_access(store, on):
    access = store.get("access", {})
    return (_fields(access, ("source", "principal", "observedAt"))
            and access.get("ownerOnly") is True and _evidence_time(access["observedAt"], on))


def _retention_matches(retention, cert, on):
    days = cert.get("minimumRetentionDays")
    try:
        until = _date(retention.get("until"))
    except ValueError:
        return False
    if not _fields(retention, ("managedBy", "source")) or type(days) is not int or days < 0:
        return False
    # A long-retention certificate can establish a longer interval than the
    # policy minimum. The rule is one calendar year, including leap days.
    minimum = (on.replace(year=on.year + 1, day=28) if on.month == 2 and on.day == 29
               else on.replace(year=on.year + 1))
    if cert.get("longRetention") is True and until < minimum:
        return False
    return (until - on).days >= days


def assess_permission(context, on=None):
    """Return PASS only for an observed recognized scope with effective authority."""
    on = on or datetime.now(JST).date()
    keys = ("evidence", "store", "certificate", "saver", "target", "retention")
    if not isinstance(context, dict) or any(not isinstance(context.get(key), dict) for key in keys):
        return {"status": "HOLD", "route": "REVIEW", "reasons": ["required_context"]}
    item, store, cert, saver, target, retention = (context[key] for key in keys)
    classification = item.get("class")
    importance = item.get("importance")
    reasons = []
    if context.get("mode") != "synthetic":
        reasons.append("live_authority_not_established")
    treatment = target.get("treatment")
    operation = ({"SAVE_NEW": "save", "ADOPT_EXISTING": "retain"}.get(treatment)
                 if isinstance(treatment, str) else None)
    if (not _fields(item, ("id", "project", "repo", "runId", "kind", "head", "tree", "purpose", "source"))
            or not re.fullmatch(r"[a-f0-9]{40}", item["head"])
            or not re.fullmatch(r"[a-f0-9]{40}", item["tree"])
            or type(item.get("attempt")) is not int or item["attempt"] < 1
            or item["kind"] not in {"ARTIFACT", "RUN_LOG"}
            or "artifactId" not in item
            or (item.get("kind") == "ARTIFACT" and not _known(item["artifactId"]))
            or (item.get("kind") == "RUN_LOG" and item["artifactId"] is not None)
            or item.get("format") != "ZIP"
            or not isinstance(item.get("sha256"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", item["sha256"])
            or type(item.get("size")) is not int or item["size"] < 0):
        return {"status": "HOLD", "route": "REVIEW", "reasons": ["fixed_evidence_identity"]}
    if not isinstance(classification, str) or classification not in CASE_CLASSES or not _known(item.get("classSource")):
        reasons.append("unconfirmed_classification")
    if importance not in ("GENERAL", "IMPORTANT"):
        reasons.append("unconfirmed_importance")
    if not _fields(item, ("provenanceSource",)) or item.get("provenance") not in ("DIRECT", "DOCUMENTED_RESTORATION"):
        reasons.append("unconfirmed_provenance")
    if (not _effective(cert, on) or not _fields(store, ("id", "regionId", "conditions"))
            or cert.get("storeId") != store.get("id")
            or cert.get("regionId") != store.get("regionId")
            or cert.get("conditions") != store.get("conditions")
            or not operation or not _allows_classified_scope(item, cert, operation)
            or (item.get("purpose") == "LONG_RETENTION" and cert.get("longRetention") is not True)):
        reasons.append("certification_scope")
    if (not _fields(target, ("objectId", "regionId", "locator"))
            or target.get("regionId") != store.get("regionId") or not operation):
        reasons.append("unconfirmed_target")
    if store.get("state") != "CONNECTED":
        reasons.append("store_not_connected")
    access = store.get("access", {})
    if not _owner_access(store, on) or saver.get("principal") != access.get("principal"):
        reasons.append("owner_only_access")
    if not _fields(saver, (*DIMENSIONS, "principal", "credential")):
        reasons.append("saver_identity")
    capacity = _capacity(store, item["size"], on)
    if capacity in (None, "INSUFFICIENT", "STOP_ROUTINE_WRITES"):
        reasons.append("capacity_" + (capacity.lower() if capacity else "unknown"))
    if not _retention_matches(retention, cert, on):
        reasons.append("retention_management")

    standard = context.get("standard", {})
    approval = context.get("approval", {})
    regular = isinstance(classification, str) and classification in GENERAL_CLASSES and importance == "GENERAL"
    route = "REVIEW"
    if (_effective(standard, on) and regular and operation == "save"
            and cert.get("standardNewSave") is True and standard.get("waivesIndividualApproval") is True
            and all(_contains(standard, key, value) for key, value in (
                ("certificationIds", cert.get("id")), ("classes", classification), ("purposes", item["purpose"])))):
        route = "STANDARD"
    elif (_effective(approval, on) and approval.get("caseId") == item.get("caseId")
          and _known(item.get("caseId"))
          and all(_contains(approval, key, value) for key, value in (
              ("evidenceIds", item["id"]), ("certificationIds", cert.get("id")), ("purposes", item["purpose"])))):
        route = "CASE"
    else:
        reasons.append("individual_approval_required")
    if importance == "IMPORTANT" and not _distinct_copy(context, on):
        reasons.append("distinct_failure_domain")
    return {"status": "HOLD" if reasons else "PASS", "route": route, "reasons": reasons,
            "capacity": capacity or "UNKNOWN"}


def _zip(path):
    with journal.open_regular(Path(path)) as (stream, source_stat):
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with ZipFile(stream) as archive:
            files = archive.infolist()
            if not files:
                raise Hold("empty ZIP")
            # Use ZipInfo to test each member, including duplicate names,
            # without extracting any member onto the filesystem.
            for info in files:
                with archive.open(info) as member:
                    for _ in iter(lambda: member.read(1024 * 1024), b""):
                        pass
        return {"size": source_stat.st_size, "sha256": digest, "zipEntries": len(files)}


def _allow(context, on):
    decision = assess_permission(context, on)
    if decision["status"] != "PASS":
        raise Hold(", ".join(decision["reasons"]))
    return decision


def _descriptor(context, on, observed, decision):
    item = context["evidence"]
    if any(observed.get(field) != item[field] for field in ("size", "sha256")):
        raise Hold("source does not match the approved evidence")
    descriptor = {
        "schema": "eam-intake-plan-1",
        "plannedOn": on.isoformat(),
        "stateSha256": journal.digest(journal.encode(context)),
        "source": observed,
        "route": decision["route"],
        "mode": context["mode"],
        "identity": {field: item[field] for field in FIXED},
        "storeId": context["store"]["id"],
        "target": dict(context["target"]),
    }
    return dict(descriptor, id=journal.digest(journal.encode(descriptor)))


def make_plan(context, source, on):
    """Bind the current scope and source bytes to a reproducible, private plan."""
    decision = _allow(context, on)
    return _descriptor(context, on, _zip(source), decision)


def _revalidate(context, plan, on):
    decision = _allow(context, on)
    planned = _date(plan.get("plannedOn"))
    if planned > on or plan != _descriptor(context, planned, plan.get("source", {}), decision):
        raise Hold("confirmed state changed, create a new plan")
    return planned


def save_local(context, source, plan, on):
    """Save a new local copy only inside the recorded store root, without replacement."""
    _revalidate(context, plan, on)
    store, target = context["store"], context["target"]
    if target.get("treatment") != "SAVE_NEW":
        raise Hold("the recorded target is an existing copy")
    if store.get("provider") != "LOCAL" or not _known(store.get("localRoot")):
        raise Hold("local save needs an explicitly recorded local storage root")
    root = Path(store["localRoot"])
    name = target["objectId"]
    if not root.is_absolute() or root.resolve(strict=True) != root or not root.is_dir():
        raise Hold("local storage root must be an existing canonical directory")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.zip", name, flags=re.IGNORECASE):
        raise Hold("local target needs a safe ZIP filename")
    destination = root / name
    if target["locator"] != destination.as_uri():
        raise Hold("local destination does not match the planned locator")
    fd, temporary = tempfile.mkstemp(prefix=".eam-intake-", dir=root)
    temporary = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as output, journal.open_regular(Path(source)) as (stream, _):
            shutil.copyfileobj(stream, output)
            output.flush()
            os.fsync(output.fileno())
        if _zip(temporary) != plan["source"]:
            raise Hold("source changed during save")
        if os.name == "nt":
            # Windows rename rejects an existing target. The same-directory
            # move publishes the verified ZIP without requiring hard links.
            os.rename(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def confirm(context, source, retrieved, plan, verification, on):
    """Prepare a journal receipt after revalidating state and both byte streams."""
    planned = _revalidate(context, plan, on)
    item, target, store, saver = (context[key] for key in ("evidence", "target", "store", "saver"))
    fields = ("storeId", "objectId", "regionId", "evidenceId", "planId")
    identity = (store["id"], target["objectId"], target["regionId"], item["id"], plan["id"])
    if any(verification.get(field) != value for field, value in zip(fields, identity)):
        raise Hold("independent read targets a different object or plan")
    if (verification.get("status") != "PASS" or verification.get("bytesEqual") is not True
            or verification.get("formatStatus") != "PASS" or verification.get("direct") is not True):
        raise Hold("successful independent, direct whole-byte and format observations are required")
    if (not _fields(verification, (*DIMENSIONS, "source", "credential"))
            or not _separate_sides(saver, verification, context["certificate"])):
        raise Hold("a separate actor, session, execution and workspace, and permitted credentials are required")
    written = _stamp(verification.get("savedAt"))
    read_at = _stamp(verification.get("observedAt"))
    interval_start = datetime.combine(planned, time.min, tzinfo=JST)
    if (target["treatment"] == "SAVE_NEW" and written < interval_start
            or read_at < max(written, interval_start)
            or read_at.astimezone(JST).date() > on or not _known(verification.get("savedSource"))):
        raise Hold("saved and independent read timestamps require separate supporting records")
    observed = _zip(retrieved)
    if observed != plan["source"]:
        raise Hold("retrieved bytes or format differ from the planned archive")
    readback = journal.compare_copy(source, retrieved, item["size"], item["sha256"])
    if readback.get("status") != "PASS":
        raise Hold("raw byte comparison failed: " + readback.get("reason", readback["status"]))
    # Fixed-source identity and the destination object form the retry key even
    # when multiple executions produce byte-identical archives.
    key = (item["repo"], item["runId"], item["attempt"], item["artifactId"], item["kind"],
           store["id"], target["objectId"])
    retention = context["retention"]
    authority = context["standard"] if plan["route"] == "STANDARD" else context["approval"]
    return {
        "schema": "eam-receipt-1", "copy_id": "intake-" + journal.digest(journal.encode(key)),
        "evidence_id": item["id"], "repository": item["repo"], "contract": authority["id"],
        "store_id": store["id"], "object_id": target["objectId"], "route": "evidence intake",
        "name": item.get("name") or item["id"], "policy_version": context["certificate"]["id"],
        "recorded_by": saver["actor"], "head": item["head"], "tree": item["tree"],
        "size": item["size"], "sha256": item["sha256"], "format": "ZIP",
        "classification": item["class"], "classification_source": item["classSource"],
        "source_provenance": item["provenanceSource"], "plan_id": plan["id"],
        "fixed_identity": plan["identity"], "private_locator": target["locator"],
        "retain_until": retention["until"], "managed_by": retention["managedBy"],
        "retrieval": "PASS", "verification": dict(verification, localReadback=readback,
                                                   zipStatus="PASS", zipEntries=observed["zipEntries"]),
        "formal_preservation": "NOT_ASSESSED", "mode": context["mode"],
        "authorization_effect": "SIMULATION_ONLY",
    }


def _load(path):
    with journal.open_regular(path) as (stream, _):
        return json.load(stream, object_pairs_hook=journal.unique_object)


def _arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--on", type=_date)
    action = parser.add_subparsers(dest="action", required=True)
    for name in ("plan", "save-local", "commit"):
        command = action.add_parser(name)
        for field in ("context", "source", "plan"):
            command.add_argument(field, type=Path)
        if name == "commit":
            for field in ("retrieved", "verification", "journal"):
                command.add_argument(field, type=Path)
    return parser, parser.parse_args()


def main():
    parser, args = _arguments()
    on = args.on or datetime.now(JST).date()
    try:
        context = _load(args.context)
        if args.action == "plan":
            plan = make_plan(context, args.source, on)
            with args.plan.open("xb") as output:
                output.write(journal.encode(plan))
            result = {"status": "PASS", "mode": context["mode"], "plan": plan["id"], "route": plan["route"]}
        elif args.action == "save-local":
            save_local(context, args.source, _load(args.plan), on)
            result = {"status": "PASS", "mode": context["mode"], "verification": "NOT_TESTED"}
        else:
            receipt = confirm(context, args.source, args.retrieved, _load(args.plan), _load(args.verification), on)
            if _load(args.context) != context:
                raise Hold("working state changed during the final comparison")
            raw = journal.encode(receipt)
            key = journal.register(args.journal, raw, journal.digest(raw))
            result = {"status": "PASS", "mode": context["mode"], "receipt": key, "formal_preservation": "NOT_ASSESSED"}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, BadZipFile, RuntimeError, sqlite3.Error) as error:
        parser.exit(1, f"HOLD: {error}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
