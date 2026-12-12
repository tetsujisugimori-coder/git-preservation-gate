"""Create and re-read a synthetic probe in an explicitly chosen test area."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile


RECORD = "media-probe.json"
ARCHIVE = "media-probe.zip"
ENTRY = "synthetic.txt"
PAYLOAD = b"Evidence Archive Manager synthetic media probe\n" * 8192


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def snapshot(folder):
    volume = folder.stat()
    capacity = shutil.disk_usage(folder)
    return {
        "observedAt": now(),
        "deviceNumber": volume.st_dev,
        "mountPointVisible": folder.is_mount(),
        "posixMode": oct(stat.S_IMODE(volume.st_mode)),
        "capacityTotalBytes": capacity.total,
        "capacityFreeBytes": capacity.free,
        "effectiveOwnerOnlyACL": "UNKNOWN",
    }


def identity(archive):
    data = archive.read_bytes()
    with zipfile.ZipFile(archive) as stream:
        intact = stream.namelist() == [ENTRY] and stream.testzip() is None
        synthetic = intact and stream.read(ENTRY) == PAYLOAD
    return {"size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "zipCRC": intact, "syntheticPayload": synthetic}


def create(parent):
    if not parent.is_dir():
        raise ValueError("Choose an existing authorized test directory")
    folder = Path(tempfile.mkdtemp(prefix="eam-synthetic-", dir=parent))
    with zipfile.ZipFile(folder / ARCHIVE, mode="x") as stream:
        stream.writestr(ENTRY, PAYLOAD)
    record = {"schema": 1, "testId": folder.name, "identity": identity(folder / ARCHIVE), "initial": snapshot(folder)}
    with (folder / RECORD).open("x", encoding="utf-8") as output:
        json.dump(record, output, indent=2)
    return {**record, "testFolder": str(folder)}


def check(folder, receipt):
    if not folder.is_dir():
        return {"status": "BLOCKED", "reason": "test area unreachable", "observedAt": now()}
    baseline = json.loads(receipt.read_text(encoding="utf-8"))
    if baseline["schema"] != 1 or baseline["testId"] != folder.name:
        return {"status": "HOLD", "reason": "test ID differs", "observedAt": now()}
    try:
        actual = identity(folder / ARCHIVE)
        observed = snapshot(folder)
    except FileNotFoundError:
        return {"status": "FAIL", "reason": "probe missing in reachable test area", "observedAt": now()}
    except zipfile.BadZipFile:
        return {"status": "FAIL", "reason": "probe is not a readable ZIP", "observedAt": now()}
    except OSError as error:
        return {"status": "BLOCKED", "reason": type(error).__name__, "observedAt": now()}
    same = actual == baseline["identity"] and actual["syntheticPayload"]
    return {
        "status": "PASS" if same else "FAIL",
        "testId": folder.name, "identity": actual, "observation": observed,
        "deviceNumberChanged": observed["deviceNumber"] != baseline["initial"]["deviceNumber"],
        "note": "Reconnect and stable hardware identity require an external observation. The OS device number can change.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="command", required=True)
    init = cmd.add_parser("create")
    init.add_argument("parent", type=Path)
    read = cmd.add_parser("check")
    read.add_argument("folder", type=Path)
    read.add_argument("receipt", type=Path)
    args = parser.parse_args()
    result = create(args.parent) if args.command == "create" else check(args.folder, args.receipt)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("status", "PASS") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
