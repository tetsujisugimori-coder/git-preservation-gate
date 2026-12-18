"""Compare repeated metadata entry with guarded planning on equivalent synthetic ZIPs."""
from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import hashlib
import json
import shutil
from zipfile import ZIP_STORED, ZipFile

import intake
import journal
from test_intake import ON, fixture, readback


MANUAL_FIELDS = ("id", "caseId", "project", "repo", "runId", "attempt", "artifactId", "head",
                 "tree", "class", "importance", "purpose", "source", "size", "sha256")


def timed(action):
    start = perf_counter()
    result = action()
    return result, (perf_counter() - start) * 1000


def new_copy(source, target):
    with source.open("rb") as original, target.open("xb") as out:
        shutil.copyfileobj(original, out)


def verify_equal(source, copy):
    expected, observed = source.read_bytes(), copy.read_bytes()
    with ZipFile(copy) as archive:
        return expected == observed and archive.testzip() is None


def manual(context, source, copy, working):
    def save():
        values = {field: context["evidence"][field] for field in MANUAL_FIELDS}
        values.update(storeId=context["store"]["id"], objectId=context["target"]["objectId"],
                      retainUntil=context["retention"]["until"], proof=context["certificate"]["id"])
        new_copy(source, copy)
        return values

    values, save_ms = timed(save)

    def review():
        new_copy(copy, working / "independent.zip")
        observed = (working / "independent.zip").read_bytes()
        match = verify_equal(source, working / "independent.zip")
        if not (match and len(observed) == values["size"] and hashlib.sha256(observed).hexdigest() == values["sha256"]):
            raise AssertionError("synthetic manual comparison failed")
        values.update(verification="PASS", verificationActor="reader")
        (working / "receipt.json").write_text(json.dumps(values), encoding="utf-8")

    _, verify_ms = timed(review)
    return save_ms, verify_ms


def guarded(context, source, copy, working):
    def save():
        plan = intake.make_plan(context, source, ON)
        new_copy(source, copy)
        return plan

    plan, save_ms = timed(save)

    def review():
        retrieved = working / "independent.zip"
        new_copy(copy, retrieved)
        evidence = intake.confirm(context, source, retrieved, plan, readback(plan, context), ON)
        raw = journal.encode(evidence)
        journal.register(working / "receipt.sqlite", raw, journal.digest(raw))

    _, verify_ms = timed(review)
    return save_ms, verify_ms


def benchmark(trials):
    timings = defaultdict(list)
    with TemporaryDirectory(prefix="eam-bench-") as storage:
        base = Path(storage)
        source = base / "source.zip"
        random = Random(13)
        with ZipFile(source, "x", compression=ZIP_STORED) as archive:
            for i in range(25):
                archive.writestr(f"sample-{i:02d}.bin", random.randbytes(41943))
        context = fixture(source)
        for i in range(trials):
            methods = (manual, guarded) if i % 2 == 0 else (guarded, manual)
            for method in methods:
                working = base / f"{i}-{method.__name__}"
                working.mkdir()
                timings[method.__name__].append(method(context, source, working / "saved.zip", working))
        source_size = source.stat().st_size
    def method_stats(name, entry_fields):
        samples = timings[name]
        return {
            "samplesMs": samples, "medianSaveMs": median(row[0] for row in samples),
            "medianIndependentCheckMs": median(row[1] for row in samples),
            "medianTotalMs": median(sum(row) for row in samples),
            "repeatedEvidenceMetadataKeys": entry_fields, "succeeded": len(samples),
            "exceptionCount": 0,
        }
    return {
        "scope": "Synthetic same-host scripted actors and local workspaces; includes local I/O, not human time or cloud wait",
        "archive": {"bytes": source_size, "entries": 25}, "trialsPerMethod": trials,
        "manual": method_stats("manual", len(MANUAL_FIELDS) + 4),
        "guarded": method_stats("guarded", 0),
        "humanTime": "NOT_MEASURED", "developmentDowntime": "NOT_MEASURED",
        "ownerApprovalQueriesInBenchmark": 0,
        "operatorInputNotes": "Counts repeated evidence metadata after the same fixture is supplied. Evidence, target, roles and verification claims still require source records.",
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--trials", type=int, default=20)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("trials must be positive")
    print(json.dumps(benchmark(args.trials), indent=2))


if __name__ == "__main__":
    main()
