"""Offline builder for the public synthetic review, adjacent to EAM engine modules.

Only aggregate status keys/counts and percentages are copied into HTML. No arbitrary
input is accepted. Private ledger data should never be passed to this builder.
"""
from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) >= 2 else HERE
HTML = Path(sys.argv[2]).resolve() if len(sys.argv) >= 3 else HERE / "EAM-20-Review-Center.html"
AS_OF = date(2026, 12, 14)

def build() -> dict:
    sys.path.insert(0, str(ROOT))
    import integrated

    doc = json.loads((ROOT / "ops-example.json").read_text(encoding="utf8"))
    assert doc["mode"] == "synthetic"
    basis = {"observedAt": "2026-12-14T00:00:00Z", "recordedBy": "synthetic-observer", "observationSha": "a"*64}
    st = {**basis, "store": "syn-store", "state": "ONLINE", "inventoryComplete": True, "classes": ["GENERAL_CI"],
          "recognition": "VERIFIED"}
    data, inv, receipts = [], [], []
    for i, role in enumerate(("primary", "legacy"), start=1):
        core = {**basis, "identity": f"syn-identity-{i}", "store": "syn-store", "copy": f"syn-copy-{i}",
                "sha256": str(i)*64, "size": i*17, "classification": "GENERAL_CI",
                "retainUntil": "2027-12-31T23:59:59+09:00"}
        data.append({**core, "role": role, "generation": 3})
        inv.append({**core, "readback": "VERIFIED"})
        receipts.append({**core, "receiptSha": str(i+2)*64, "provenance": "VERIFIED"})
    doc["integration"] = {
        "schema": "eam-integrated-1",
        "audit": {"index": data, "inventory": inv, "receipts": receipts, "coverage": [st],
                  "generation": 3, "receiptsComplete": True},
        "accountCapacity": [{"service": "drive", "account": "synthetic-01",
                             "source": "SYNTHETIC-FIXTURE", "observedAt": "2026-12-14T00:00:00Z",
                             "basis": "PROVIDER", "total": 100, "used": 85}]
    }
    view = integrated.build_view(doc, AS_OF)["integration"]
    audit = Counter(code for row in view["audit"]["rows"] for code in row["status"])
    cap = view["capacity"][0]
    result = {"kind": "EAM20_SYNTHETIC_PROJECTION", "audit": dict(audit),
              "candidateCount": len(view["audit"]["candidates"]),
              "capacity": {k: cap[k] for k in ("actualPct", "projectedPct", "projectedLevel")},
              "recovery": view["recovery"]["status"], "stageOne": view["completion"][0]["status"]}
    assert audit == Counter({"FIXTURE_MATCH": 1, "MISSING_LISTING": 1}), audit
    assert result["candidateCount"] == 1 and result["recovery"] == "UNKNOWN"
    assert cap["status"] == "CURRENT" and cap["actualPct"] == 85 and cap["projectedLevel"] == "WARN_80"
    return result

if __name__ == "__main__":
    d = build()
    safe = json.dumps(d, ensure_ascii=True, separators=(",", ":"), sort_keys=True).replace("<", "\\u003c")
    html = HTML.read_text(encoding="utf8")
    # Anchored structural marker; its contents are never executable.
    out, count = re.subn(r'(<script id="engine-view" type="application/json">).*?(</script>)',
                         lambda m: m[1] + safe + m[2], html, flags=re.S)
    if count != 1:
        raise SystemExit("expected exactly one public engine-view slot")
    HTML.write_text(out, encoding="utf8")
    print(safe)
