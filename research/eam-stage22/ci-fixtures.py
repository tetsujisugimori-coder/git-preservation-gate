"""Create isolated read-only browser fixtures for the PR checks."""
import json
import sys
from datetime import date
from pathlib import Path

from build_view import HERE, fixture, render


output = Path(sys.argv[1])
output.mkdir(parents=True, exist_ok=True)
facts = json.loads((HERE / "facts.json").read_text(encoding="utf-8"))
day = date.fromisoformat(facts["asOf"])
rows = fixture(day)
(output / "public.html").write_text(render(facts, rows, day, False), encoding="utf-8")

owner_rows = [
    dict(row, id=f"TEST-OWNER-{index}", reference="https://github.com/example/evidence")
    for index, row in enumerate(rows)
]
(output / "owner.html").write_text(render(facts, owner_rows, day, True), encoding="utf-8")

workload = [
    dict(rows[index % len(rows)], id=f"LOAD-{index:04}", project=f"対照 {index % 25}",
         reason="<em>リテラル対照</em>")
    for index in range(1200)
]
(output / "load.html").write_text(render(facts, workload, day, False), encoding="utf-8")
