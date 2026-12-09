"""Validate imported Drive listings and Space indexes without contacting either."""
import re
from collections import Counter, defaultdict
from datetime import date, datetime

SHA256 = re.compile(r"[0-9a-f]{64}")
STATES = {"COMPLETE", "PARTIAL", "OFFLINE", "NOT_TESTED"}
STORE_IDS = {"DRIVE", "SPACE"}


def optional_bytes(value):
    return value is None or (type(value) is int and value >= 0)


def validate(snapshots):
    if not isinstance(snapshots, list):
        raise ValueError("snapshots must be an array")
    seen_stores = set()
    for item in snapshots:
        if not isinstance(item, dict) or set(item) != {"store", "observed_at", "status", "used_bytes", "limit_bytes", "files"}:
            raise ValueError("invalid snapshot fields")
        store, state = item["store"], item["status"]
        if store not in STORE_IDS or store in seen_stores or state not in STATES:
            raise ValueError("invalid or duplicate snapshot")
        seen_stores.add(store)
        if datetime.fromisoformat(item["observed_at"]).utcoffset() is None:
            raise ValueError("snapshot timestamp needs a timezone")
        if not all(optional_bytes(item[k]) for k in ("used_bytes", "limit_bytes")):
            raise ValueError("quota values must be nonnegative integers or null")
        files = item["files"]
        if not isinstance(files, list) or (files and state in {"OFFLINE", "NOT_TESTED"}):
            raise ValueError("unavailable snapshots cannot contain current file observations")
        ids = set()
        for row in files:
            required = {"object_id", "name", "size", "sha256"}
            optional = {"evidence_id", "repo", "pr", "saved_at", "retain_until", "receipt", "verification"}
            if not isinstance(row, dict) or not required <= row.keys() or row.keys() - required - optional:
                raise ValueError("invalid snapshot file fields")
            if any(not isinstance(value, str) for key, value in row.items() if key != "size"):
                raise ValueError("snapshot file fields must be strings except size")
            object_id = row["object_id"]
            if not object_id.strip() or not row["name"].strip() or object_id in ids:
                raise ValueError("empty or duplicate snapshot object")
            ids.add(object_id)
            if not optional_bytes(row["size"]) or (row["sha256"] and not SHA256.fullmatch(row["sha256"])):
                raise ValueError("invalid snapshot size or digest")
            if row.get("saved_at") and datetime.fromisoformat(row["saved_at"]).utcoffset() is None:
                raise ValueError("save timestamp needs a timezone")
            if row.get("retain_until"):
                date.fromisoformat(row["retain_until"])
            if any(key in row and not row[key].strip() for key in ("evidence_id", "receipt", "verification")):
                raise ValueError("external references cannot be empty")
            if row.get("verification") and not row.get("receipt"):
                raise ValueError("external verification needs a receipt reference")
    return snapshots


def external_rows(snapshots, local_files):
    sizes = Counter()
    hashes = Counter()
    names = defaultdict(set)
    for _, _, name, size, _, sha in local_files:
        sizes[(size, sha)] += 1
        hashes[sha] += 1
        names[name.casefold()].add(sha)
    for snapshot in snapshots:
        for row in snapshot["files"]:
            size, sha = row["size"], row["sha256"]
            if size is not None and sha:
                sizes[(size, sha)] += 1
                hashes[sha] += 1
                names[row["name"].casefold()].add(sha)
    for snapshot in snapshots:
        store = snapshot["store"]
        for row in snapshot["files"]:
            size, sha = row["size"], row["sha256"]
            flags = []
            has_identity = size is not None and bool(sha)
            conflicting_size = has_identity and hashes[sha] != sizes[(size, sha)]
            if has_identity:
                if sizes[(size, sha)] > 1:
                    flags.append("同一内容候補")
                if conflicting_size:
                    flags.append("サイズ矛盾")
                if len(names[row["name"].casefold()]) > 1:
                    flags.append("同名異内容候補")
            if store == "SPACE" and has_identity and not conflicting_size and row.get("evidence_id"):
                flags.append("Drive移行の検討候補")
            yield (
                store, row["object_id"], row["name"], "UNKNOWN" if size is None else size, sha,
                row.get("evidence_id", ""), row.get("repo", ""), row.get("pr", ""),
                row.get("saved_at", ""), row.get("retain_until", ""), row.get("receipt", ""),
                row.get("verification", ""), " / ".join(flags),
            )


def capacity_rows(snapshots, local_files):
    local = Counter()
    for store, _, _, size, _, _ in local_files:
        local[store] += size
    for store, total in sorted(local.items()):
        yield store, "ローカル走査の観測分", "", total, "UNKNOWN", "UNKNOWN"
    for item in snapshots:
        known_sizes = [row["size"] for row in item["files"] if row["size"] is not None]
        indexed_bytes = sum(known_sizes) if known_sizes or item["status"] == "COMPLETE" and not item["files"] else "UNKNOWN"
        used, limit = item["used_bytes"], item["limit_bytes"]
        yield (
            item["store"], item["status"], item["observed_at"], indexed_bytes,
            used if used is not None else "UNKNOWN", limit if limit is not None else "UNKNOWN",
        )
