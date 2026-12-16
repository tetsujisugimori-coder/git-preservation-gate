"""Time isolated sequential updates and fresh process recovery."""

from datetime import datetime
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import tracemalloc

from durable_ledger import GENESIS, SyntheticWitness, append, create_ledger, readback, reconcile
from test_durable_ledger import KEY, clock, make_record


def bench(limit, trace):
    with tempfile.TemporaryDirectory(prefix="stage29-bench-") as folder:
        db = Path(folder) / "ledger.db"
        witness = SyntheticWitness(Path(folder) / "fixture.db", KEY, clock)
        create_ledger(db)
        witness.create()
        version = GENESIS
        samples = {}
        if trace:
            tracemalloc.start()
        start = time.perf_counter()
        for count in range(1, limit + 1):
            receipt, body = make_record(count)
            assert append(db, version, receipt, body, witness.fetch, KEY, version, clock) == "LOCAL_COMMIT_PENDING_ANCHOR"
            assert reconcile(db, receipt, witness.fetch, witness.update, KEY, version, clock) == "ANCHORED"
            version, _, _ = readback(db)
            if count in (64, 128, 256, 512):
                samples[str(count)] = round(time.perf_counter() - start, 6)
        total = time.perf_counter() - start
        peak = tracemalloc.get_traced_memory()[1] if trace else None
        if trace:
            tracemalloc.stop()
        start = time.perf_counter()
        separate = subprocess.run([sys.executable, "-B", __file__, "--read", str(db)],
                                  capture_output=True, text=True, check=True)
        separate_read = time.perf_counter() - start
        inside = json.loads(separate.stdout)
        assert inside["generation"] == limit
        return {"committed_and_anchored": limit, "seconds": round(total, 6), "seconds_by_count": samples,
                "traced_python_peak_bytes": peak, "db_bytes": db.stat().st_size,
                "witness_bytes": witness.path.stat().st_size, "fresh_subprocess_wall_seconds": round(separate_read, 6),
                "fresh_process_audit": inside}


if sys.argv[1:2] == ["--read"]:
    mark = time.perf_counter()
    current = readback(Path(sys.argv[2]))[0]
    print(json.dumps({"generation": current.generation, "seconds": round(time.perf_counter() - mark, 6)}))
else:
    print(json.dumps({"jst": datetime.now().astimezone().isoformat(), "sqlite": sqlite3.sqlite_version,
                      "samples": [bench(512, False), bench(128, True)]}, indent=2))
