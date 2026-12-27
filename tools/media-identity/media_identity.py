"""Versioned media observations and value-free comparison reports."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sys
import uuid

from acquire import AcquisitionError, capture, filesystem_type, fs_id, guid, mbr_signature, table_style

VERSION = "0.1.0"
SCHEMA = "gpg.media-observation/1"
LEGACY = "gpg.windows-seven/1"
MAX_SIZE = 2_000_000
DIGEST = re.compile(r"[0-9a-f]{64}")
FIELD = re.compile(
    r"physical\.(?:model(?:_secondary)?|vendor(?:_secondary)?|os_serial(?:_secondary)?|usb_serial|wwn|capacity(?:_secondary)?_bytes)"
    r"|logical\.(?:table(?:_id)?|partition_count|part\.[1-9][0-9]{0,2}\."
    r"(?:offset_bytes|size_bytes|partition_id|filesystem(?:_id)?|os_volume_id))"
    r"|environment\.(?:bus(?:_secondary)?|usb_path|storage_id(?:_format)?|disk_locator|pnp_instance)"
)
LAYERS = ("physical", "logical", "environment")
EVIDENCE = {"preservation": "NOT_TESTED", "recovery": "NOT_TESTED",
            "separate_failure_domains": "UNKNOWN", "owner_approval": "NOT_EVALUATED"}


class InvalidTicket(Exception):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def layer_digests(fields):
    return {layer: digest({key: {"namespace": row["namespace"], "value": row["value"],
                                "reason": row["reason"]}
                          for key, row in fields.items() if key.startswith(layer + ".")}) for layer in LAYERS}


def ticket(fields, environment, hash_value=None, reason=None, kind="acquisition", capture_status="OBSERVED"):
    result = {"schema": SCHEMA, "tool_version": VERSION, "visibility": "OWNER_ONLY",
              "ticket_id": str(uuid.uuid4()), "captured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "kind": kind, "capture_status": capture_status, "environment": environment, "fields": fields,
              "legacy": {"spec": LEGACY, "sha256": hash_value, "reason": reason},
              "layer_sha256": layer_digests(fields), "evidence": EVIDENCE.copy()}
    result["record_sha256"] = digest(result)
    return validate(result)


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InvalidTicket("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def require(condition):
    if not condition:
        raise InvalidTicket("INVALID_TICKET_STRUCTURE")


def short_text(value):
    return isinstance(value, str) and 0 < len(value) <= 512 and all(ord(c) >= 32 for c in value)


def cell(value):
    return (value is None or short_text(value) or (type(value) is int and 0 <= value <= 2**64 - 1)
            or (isinstance(value, list) and len(value) <= 64 and all(short_text(entry) for entry in value)))


def code(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Z_]{2,64}", value) is not None


def validate_logical_row(name, row):
    value, namespace = row["value"], row["namespace"]
    if value is None:
        return
    try:
        if name == "logical.table":
            require(namespace == "partition-table" and table_style(value) == value)
        elif name.endswith(".filesystem"):
            require(namespace == "filesystem-type" and filesystem_type(value) == value)
        elif name.endswith("_bytes"):
            require(namespace == "bytes")
        elif name == "logical.partition_count":
            require(namespace == "count")
        elif name == "logical.table_id":
            require((namespace == "disk.gpt" and guid(value) == value) or
                    (namespace == "disk.mbr" and mbr_signature(value) == value))
        elif name.endswith(".partition_id"):
            require((namespace == "partition.gpt" and guid(value) == value) or
                    (namespace == "partition.mbr" and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{2,3}", value)))
        elif name.endswith(".filesystem_id"):
            if namespace == "win.logicaldisk-serial":
                require(re.fullmatch(r"[0-9A-F]{8}", value))
            else:
                require(namespace.startswith("filesystem.") and namespace != "filesystem.unknown")
                require(fs_id(value, namespace.removeprefix("filesystem.")) == value)
        elif name.endswith(".os_volume_id"):
            require(namespace == "win.volume-guid")
    except (AttributeError, ValueError, TypeError):
        raise InvalidTicket("INVALID_LOGICAL_VALUE") from None


def validate(item):
    require(isinstance(item, dict) and set(item) == {
        "schema", "tool_version", "visibility", "ticket_id", "captured_at", "kind", "capture_status",
        "environment", "fields", "legacy", "layer_sha256", "evidence", "record_sha256"})
    require(item["schema"] == SCHEMA and item["visibility"] == "OWNER_ONLY" and short_text(item["tool_version"]))
    require(item["kind"] in ("acquisition", "legacy-reference") and item["evidence"] == EVIDENCE)
    require(item["capture_status"] == "OBSERVED" or code(item["capture_status"]))
    require(isinstance(item["ticket_id"], str) and isinstance(item["captured_at"], str))
    try:
        require(str(uuid.UUID(item["ticket_id"])) == item["ticket_id"])
        require(datetime.fromisoformat(item["captured_at"]).utcoffset() is not None)
    except ValueError:
        raise InvalidTicket("INVALID_TICKET_STRUCTURE") from None
    env = item["environment"]
    require(isinstance(env, dict) and set(env) == {"os", "os_release", "host", "adapter", "subtool_version", "privileged", "python"})
    require(all(value is None or short_text(value) for name, value in env.items() if name != "privileged"))
    require(env["privileged"] is None or type(env["privileged"]) is bool)
    fields = item["fields"]
    require(isinstance(fields, dict) and len(fields) <= 4096)
    for name, row in fields.items():
        require(FIELD.fullmatch(name) and isinstance(row, dict))
        require(set(row) == {"namespace", "source", "value", "raw", "reason"})
        require(short_text(row["namespace"]) and short_text(row["source"]) and cell(row["value"]))
        # Raw OS output can contain padding/control characters. It is private and never printed.
        raw = row["raw"]
        require(cell(raw) or isinstance(raw, str) and len(raw) <= 4096)
        require(code(row["reason"]) if row["value"] is None else row["reason"] is None)
        if name.endswith("_bytes") or name == "logical.partition_count":
            require(row["value"] is None or type(row["value"]) is int)
        elif name.startswith("logical."):
            require(row["value"] is None or short_text(row["value"]))
        if name.startswith("logical."):
            validate_logical_row(name, row)
    legacy = item["legacy"]
    require(isinstance(legacy, dict) and set(legacy) == {"spec", "sha256", "reason"} and legacy["spec"] == LEGACY)
    if legacy["sha256"] is None:
        require(code(legacy["reason"]))
    else:
        require(isinstance(legacy["sha256"], str) and DIGEST.fullmatch(legacy["sha256"]) and legacy["reason"] is None)
    if item["kind"] == "legacy-reference":
        require(not fields and legacy["sha256"] is not None and item["capture_status"] == "OBSERVED")
    elif item["capture_status"] == "OBSERVED":
        require({"physical.capacity_bytes", "logical.table", "logical.table_id", "logical.partition_count",
                 "environment.bus"} <= fields.keys())
        count = fields["logical.partition_count"]["value"]
        require(type(count) is int and count <= 512)
        partitions = {int(key.split(".")[2]) for key in fields if key.startswith("logical.part.")}
        require(partitions == set(range(1, count + 1)))
        style = fields["logical.table"]["value"]
        table_id = fields["logical.table_id"]
        require(table_id["value"] is None or table_id["namespace"] == f"disk.{style}")
        capacity = fields["physical.capacity_bytes"]["value"]
        previous_end = 0
        for index in range(1, count + 1):
            base = f"logical.part.{index}"
            require({f"{base}.{suffix}" for suffix in
                     ("offset_bytes", "size_bytes", "filesystem", "filesystem_id", "partition_id")} <= fields.keys())
            part_id = fields[f"{base}.partition_id"]
            fs = fields[f"{base}.filesystem"]["value"]
            filesystem_id = fields[f"{base}.filesystem_id"]
            require(part_id["value"] is None or part_id["namespace"] == f"partition.{style}")
            require(filesystem_id["value"] is None or filesystem_id["namespace"] in {f"filesystem.{fs}", "win.logicaldisk-serial"})
            offset = fields[f"{base}.offset_bytes"]["value"]
            size = fields[f"{base}.size_bytes"]["value"]
            require(size is None or size > 0)
            if offset is not None:
                require(offset >= previous_end and (capacity is None or offset < capacity))
                previous_end = offset if size is None else offset + size
                require(capacity is None or previous_end <= capacity)
    else:
        require(not fields and legacy["sha256"] is None)
    require(item["layer_sha256"] == layer_digests(fields))
    observed = item["record_sha256"]
    if not isinstance(observed, str) or observed != digest({key: val for key, val in item.items() if key != "record_sha256"}):
        raise InvalidTicket("RECORD_CHECKSUM_MISMATCH")
    return item


def load(path):
    with path.open("rb") as handle:
        raw = handle.read(MAX_SIZE + 1)
    if len(raw) > MAX_SIZE:
        raise InvalidTicket("TICKET_TOO_LARGE")
    try:
        return validate(json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys))
    except (ValueError, RecursionError, UnicodeError):
        raise InvalidTicket("INVALID_TICKET_ENCODING_OR_JSON") from None


def save(path, value):
    payload = json.dumps(value, ensure_ascii=True, indent=2, allow_nan=False) + "\n"
    if len(payload) > MAX_SIZE:
        raise InvalidTicket("TICKET_TOO_LARGE")
    # Private destination is selected by the operator. Windows inherits the parent ACL.
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8", newline="\n") as out:
        out.write(payload)


def fresh_environment():
    return {"os": platform.system(), "os_release": platform.release() + " " + platform.version(), "host": platform.node() or None, "adapter": None,
            "subtool_version": None, "privileged": None, "python": platform.python_version()}


def compare_row(left, right):
    a, b = left.get("value"), right.get("value")
    reason_a = left.get("reason") or ("FIELD_UNAVAILABLE" if a is None else None)
    reason_b = right.get("reason") or ("FIELD_UNAVAILABLE" if b is None else None)
    if a is None or b is None:
        return {"status": "UNKNOWN", "left_reason": reason_a, "right_reason": reason_b}
    if left["namespace"] != right["namespace"] or type(a) is not type(b):
        return {"status": "NOT_COMPARABLE"}
    return {"status": "MATCH" if a == b else "MISMATCH"}


def compare(left, right):
    validate(left)
    validate(right)
    a, b = left["fields"], right["fields"]
    rows = {key: compare_row(a.get(key, {}), b.get(key, {})) for key in sorted(a.keys() | b.keys())}
    os_a, os_b = left["environment"]["os"], right["environment"]["os"]
    for name in ("os", "os_release", "host", "adapter", "subtool_version", "privileged", "python"):
        env_a = left["environment"][name]
        env_b = right["environment"][name]
        rows["environment.runtime." + name] = compare_row({"value": env_a, "namespace": name},
                                                          {"value": env_b, "namespace": name})
    comparable = {key: row["status"] for key, row in rows.items()}
    logical_rows = {key: status for key, status in comparable.items() if key.startswith("logical.") and
                    not key.endswith(".os_volume_id")}
    count = a.get("logical.partition_count", {}).get("value")
    core = {"logical.table", "logical.table_id", "logical.partition_count"}
    if type(count) is int and count <= 512:
        for index in range(1, count + 1):
            core.update(f"logical.part.{index}.{suffix}" for suffix in ("offset_bytes", "size_bytes", "filesystem", "filesystem_id"))
            if a.get("logical.table", {}).get("value") == "gpt":
                core.add(f"logical.part.{index}.partition_id")
    layout = "UNKNOWN"
    if "MISMATCH" in logical_rows.values():
        layout = "MISMATCH"
    elif type(count) is int and count <= 512 and left["ticket_id"] != right["ticket_id"] and all(logical_rows.get(key) == "MATCH" for key in core):
        layout = "MATCH_OBSERVED_CONFIGURATION"
    routes = comparable.get("environment.usb_path", "UNKNOWN")
    host = comparable["environment.runtime.host"]
    connection = "UNKNOWN"
    if left["ticket_id"] == right["ticket_id"] or not a or not b:
        connection = "UNKNOWN"
    elif os_a and os_b and os_a != os_b:
        connection = "OS_CHANGED"
    elif host == "MISMATCH":
        connection = "REPORTED_HOST_CHANGED"
    elif host == "MATCH" and (routes == "MISMATCH" or comparable.get("environment.bus") == "MISMATCH"):
        connection = "PATH_OR_BUS_CHANGED"
    elif host == "MATCH" and routes == "MATCH" and comparable.get("environment.bus") == "MATCH":
        connection = "MATCH_OBSERVED_PATH"

    legacy_a, legacy_b = left["legacy"], right["legacy"]
    old = compare_row({"value": legacy_a["sha256"], "namespace": LEGACY, "reason": legacy_a["reason"]},
                      {"value": legacy_b["sha256"], "namespace": LEGACY, "reason": legacy_b["reason"]})
    source_checks = {}
    for label, fields in (("left", a), ("right", b)):
        for row in ("model", "vendor", "os_serial", "capacity"):
            suffix = "_bytes" if row == "capacity" else ""
            main, other = f"physical.{row}{suffix}", f"physical.{row}_secondary{suffix}"
            if other in fields:
                # This is literal agreement across APIs, irrespective of their identifier semantics.
                source_checks[f"{label}.{row}"] = compare_row({**fields.get(main, {}), "namespace": "literal"},
                                                               {**fields[other], "namespace": "literal"})
    return {"schema": "gpg.media-comparison/1", "tool_version": VERSION,
            "compared_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "scope": "PRIVATE_FIELD_COMPARISON", "capture_status": [left["capture_status"], right["capture_status"]],
            "same_ticket": left["ticket_id"] == right["ticket_id"], "legacy": old,
            "layer_snapshot_equality": {layer: ("MATCH" if left["layer_sha256"][layer] == right["layer_sha256"][layer] else "MISMATCH")
                                        if any(key.startswith(layer + ".") for key in a) and any(key.startswith(layer + ".") for key in b)
                                        else "UNKNOWN" for layer in LAYERS},
            "assessment": {"physical_identity": "UNKNOWN", "logical_configuration": layout,
                           "connection": connection, **EVIDENCE}, "fields": rows, "source_agreement": source_checks}


def public_summary(result):
    # Explicit allowlist. No ticket IDs, filenames, source strings, field names, hash values, or free-text reasons.
    return {"schema": "gpg.eam.media-observation-summary/1", "tool_version": VERSION,
            "compared_at": result["compared_at"], "assessment": result["assessment"],
            "legacy_comparison": result["legacy"]["status"], "same_ticket": result["same_ticket"],
            "field_counts": {status: sum(row["status"] == status for row in result["fields"].values())
                             for status in ("MATCH", "MISMATCH", "UNKNOWN", "NOT_COMPARABLE")}}


def print_comparison(result):
    print(f'Media comparison {VERSION} ({result["compared_at"]})')
    print(f'Acquisition states: {", ".join(result["capture_status"])}; same ticket: {result["same_ticket"]}')
    for key, state in result["assessment"].items():
        print(f"{key}: {state}")
    print(f'Legacy {LEGACY}: {result["legacy"]}')
    for layer, status in result["layer_snapshot_equality"].items():
        print(f"{layer} snapshot hash comparison: {status}")
    for key, row in result["fields"].items():
        missing = [f'{side}={row[side + "_reason"]}' for side in ("left", "right") if row.get(side + "_reason")]
        print(f'{key}: {row["status"]}' + (" (" + ", ".join(missing) + ")" if missing else ""))
    for key, row in result["source_agreement"].items():
        print(f"Same-capture API literal comparison {key}: {row}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    acquire = commands.add_parser("capture")
    acquire.add_argument("--target", required=True, help="Windows disk number or Linux whole-disk /dev node")
    acquire.add_argument("--output", type=Path, required=True, help="New file on the owner's work disk")
    legacy = commands.add_parser("wrap-legacy")
    legacy.add_argument("--digest-file", type=Path, required=True)
    legacy.add_argument("--output", type=Path, required=True)
    diff = commands.add_parser("compare")
    diff.add_argument("left", type=Path)
    diff.add_argument("right", type=Path)
    diff.add_argument("--json", action="store_true", help="Return the private value-free field report as JSON")
    diff.add_argument("--ledger-output", type=Path, help="New file for the privacy-minimized EAM summary")
    args = parser.parse_args(argv)
    try:
        if args.command == "compare":
            result = compare(load(args.left), load(args.right))
            if args.ledger_output:
                save(args.ledger_output, public_summary(result))
            if args.json:
                print(json.dumps(result, ensure_ascii=True, indent=2))
            else:
                print_comparison(result)
            return 0
        env = fresh_environment()
        if args.command == "wrap-legacy":
            with args.digest_file.open("rb") as handle:
                recorded = handle.read(1025)
            require(len(recorded) <= 1024)
            value = recorded.decode("ascii").strip().lower()
            require(DIGEST.fullmatch(value))
            save(args.output, ticket({}, dict.fromkeys(env), value, kind="legacy-reference"))
            return 0
        try:
            fields, adapter, hash_value, reason = capture(args.target)
            env.update(adapter)
            result = ticket(fields, env, hash_value, reason)
        except AcquisitionError as err:
            save(args.output, ticket({}, env, reason="ACQUISITION_UNAVAILABLE", capture_status=str(err)))
            print(f"Capture unavailable: {err}", file=sys.stderr)
            return 3
        except (KeyError, TypeError, ValueError, IndexError, OSError, InvalidTicket):
            save(args.output, ticket({}, env, reason="ACQUISITION_UNAVAILABLE", capture_status="TOOL_OUTPUT_INVALID"))
            print("Capture unavailable: TOOL_OUTPUT_INVALID", file=sys.stderr)
            return 3
        save(args.output, result)
        print("Owner-only observation written. Physical identity remains UNKNOWN.")
        return 0
    except (InvalidTicket, UnicodeError, OSError) as err:
        reason = str(err) if isinstance(err, InvalidTicket) else type(err).__name__
        print(f"Unable to process: {reason}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
