"""Compare an anchored source and a direct download already in a work area."""
import argparse
import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path

CHUNK_SIZE = 1024 * 1024


@contextmanager
def open_regular(path):
    entry = path.lstat()
    if not stat.S_ISREG(entry.st_mode):
        raise OSError("expected a regular file")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(entry, opened):
            raise OSError("file changed before comparison")
        yield stream, opened
        current = os.fstat(stream.fileno())
        before = opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns
        after = current.st_size, current.st_mtime_ns, current.st_ctime_ns
        if before != after or not os.path.samestat(current, path.lstat()):
            raise OSError("file changed during comparison")


def compare_copy(source, retrieved, expected_size, expected_sha256):
    if type(expected_size) is not int or expected_size < 0:
        raise ValueError("expected size must be a non-negative integer")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise ValueError("expected SHA-256 must be 64 lowercase hex digits")
    if source is None or retrieved is None:
        return {"status": "NOT_TESTED", "reason": "raw_bytes_not_supplied"}
    source, retrieved = Path(source), Path(retrieved)
    original_hash, retrieved_hash = hashlib.sha256(), hashlib.sha256()
    equal = True
    try:
        with open_regular(source) as (original, source_stat), open_regular(retrieved) as (download, target_stat):
            if os.path.samestat(source_stat, target_stat):
                return {"status": "NOT_TESTED", "reason": "same_local_file"}
            if source_stat.st_size != expected_size or target_stat.st_size != expected_size:
                return {
                    "status": "FAIL",
                    "reason": "size_mismatch",
                    "source_size": source_stat.st_size,
                    "retrieved_size": target_stat.st_size,
                }
            remaining = expected_size
            while remaining:
                count = min(remaining, CHUNK_SIZE)
                left = original.read(count)
                right = download.read(count)
                if len(left) != count or len(right) != count:
                    return {"status": "UNKNOWN", "reason": "raw_bytes_changed_during_read"}
                equal &= left == right
                remaining -= count
                original_hash.update(left)
                retrieved_hash.update(right)
            source_has_extra = bool(original.read(1))
            retrieved_has_extra = bool(download.read(1))
            if source_has_extra or retrieved_has_extra:
                return {
                    "status": "FAIL",
                    "reason": "unexpected_data_after_expected_size",
                    "source_has_extra": source_has_extra,
                    "retrieved_has_extra": retrieved_has_extra,
                }
    except OSError:
        return {"status": "UNKNOWN", "reason": "raw_bytes_unavailable"}
    source_matches = original_hash.hexdigest() == expected_sha256
    return {
        "status": "PASS" if source_matches and equal else "FAIL",
        "source_matches_anchor": source_matches,
        "retrieved_size": target_stat.st_size,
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
