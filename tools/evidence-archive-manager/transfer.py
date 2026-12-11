"""Prepare a local receipt for the recognized Drive transfer-only route."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path

import journal

RECOGNITION = "GPG-DRIVE-TRANSFER-001"
CAPACITY = 100 * 1024 * 1024


def prepare(source, metadata):
    """Bind local bytes to caller-supplied provider metadata without claiming download."""
    if metadata.get("recognition_id") != RECOGNITION or metadata.get("store_id") != "DRIVE-TRANSFER-01":
        raise ValueError("the first Drive transfer recognition and store are required")
    if metadata.get("classification") != "NONCONFIDENTIAL_GENERAL" or metadata.get("shared") is not False:
        raise ValueError("a nonconfidential unshared general deliverable is required")
    saved = date.fromisoformat(metadata["saved_on"])
    receive = date.fromisoformat(metadata["receive_by"])
    if not 0 <= (receive - saved).days <= 30:
        raise ValueError("this helper supports receipt deadlines within 30 days of saving")
    keep = metadata.get("retain_until")
    if keep is not None and date.fromisoformat(keep) < receive:
        raise ValueError("the storage deadline cannot precede the receipt deadline")
    with journal.open_regular(source) as (stream, stat):
        if stat.st_size > CAPACITY or type(metadata.get("size")) is not int or stat.st_size != metadata["size"]:
            raise ValueError("size differs from the saved metadata or exceeds 100 MiB")
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        sha256 = digest.hexdigest()
    if metadata.get("sha256") != sha256:
        raise ValueError("SHA-256 differs from the saved metadata")
    keys = ("copy_id", "evidence_id", "repository", "contract", "store_id", "object_id",
            "policy_version", "recorded_by", "head", "tree", "recognition_id", "classification",
            "saved_on", "receive_by", "retain_until")
    receipt = {key: metadata.get(key) for key in keys}
    receipt.update(schema="eam-receipt-1", size=stat.st_size, sha256=sha256, name=source.name,
                   route="Drive connector new save", retrieval="NOT_TESTED")
    data = journal.encode(receipt)
    journal.decode_receipt(data, journal.digest(data))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    try:
        data = prepare(args.source, json.loads(args.metadata.read_text(encoding="utf-8-sig")))
        with args.out.open("xb") as stream:
            stream.write(data)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f"BLOCKED: {error}\n")
    print(journal.digest(data))


if __name__ == "__main__":
    main()
