"""Compare an anchored source and a direct download already in a work area."""
import argparse
import hashlib
import json
import re
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


def compare_copy(source, retrieved, expected_size, expected_sha256):
    if type(expected_size) is not int or expected_size < 0:
        raise ValueError("expected size must be a non-negative integer")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected SHA-256 must be 64 lowercase hex digits")
    if source is None or retrieved is None:
        return {"status": "NOT_TESTED", "reason": "raw_bytes_not_supplied"}
    source, retrieved = Path(source), Path(retrieved)
    original_hash, retrieved_hash = hashlib.sha256(), hashlib.sha256()
    original_size = retrieved_size = 0
    equal = True
    try:
        with source.open("rb") as original, retrieved.open("rb") as download:
            if source.samefile(retrieved):
                return {"status": "NOT_TESTED", "reason": "same_local_file"}
            while True:
                left = original.read(CHUNK_SIZE)
                right = download.read(CHUNK_SIZE)
                if not left and not right:
                    break
                equal &= left == right
                original_size += len(left)
                retrieved_size += len(right)
                original_hash.update(left)
                retrieved_hash.update(right)
    except OSError:
        return {"status": "UNKNOWN", "reason": "raw_bytes_unavailable"}
    source_matches = (original_size, original_hash.hexdigest()) == (expected_size, expected_sha256)
    return {
        "status": "PASS" if source_matches and equal else "FAIL",
        "source_matches_anchor": source_matches,
        "retrieved_size": retrieved_size,
        "retrieved_sha256": retrieved_hash.hexdigest(),
        "full_byte_match": equal,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--retrieved", type=Path)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    try:
        result = compare_copy(args.source, args.retrieved, args.size, args.sha256)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
