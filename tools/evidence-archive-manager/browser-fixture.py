"""Build a non-sensitive volume fixture with deterministic expected UI states."""
import json
from pathlib import Path
import sys
import tempfile

import catalog
import journal

root = Path(__file__).resolve().parent
data = json.loads((root / "example.catalog.json").read_text(encoding="utf-8"))
data["build"] = {"version": "CE–CR browser fixture", "updated_on": "2026-12-11"}
data["copies"][0].update(name="長い" + "filename" * 50 + ".zip",
                         retrieve_by="2026-12-28T12:00:00+09:00",
                         url="https://drive.google.com/", receipt_url="https://chatgpt.com/library",
                         last_verified_at="2026-12-01T08:00:00Z", next_action="指定IDを直接取得")
for index in range(240):
    data["copies"].append({"copy_id": f"load-{index}", "evidence_id": f"load-e-{index}",
                           "object_id": f"load-o-{index}", "store_id": "drive", "role": "TEMPORARY",
                           "name": f"file-{index}.zip", "project": "大規模合成",
                           "retrieve_by": "2026-12-28T12:00:00+09:00"})
copy = data["copies"][2]
copy.update(name="latest-failed.zip", repository="example/fixture", contract="browser-check",
            head="a"*40, tree="b"*40, size=7, sha256=journal.digest(b"fixture"),
            retrieval="RETRIEVED", readback_ref="previous direct retrieval",
            last_verified_at="2026-12-01T08:00:00Z")
with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    db, source, restored = (work / n for n in ("journal", "source", "restored"))
    source.write_bytes(b"fixture")
    restored.write_bytes(b"fixture")
    keys = ("copy_id", "evidence_id", "repository", "contract", "store_id", "object_id",
            "head", "tree", "name", "size", "sha256")
    receipt = {key: copy[key] for key in keys}
    receipt.update(schema="eam-receipt-1", route="fixture", policy_version="0.5.0", recorded_by="fixture")
    payload = journal.encode(receipt)
    pin = journal.digest(payload)
    journal.register(db, payload, pin)
    for generation, bytes_ in enumerate((b"fixture", b"damaged")):
        restored.write_bytes(bytes_)
        journal.append(db, copy["copy_id"], f"operation-{generation}", generation, pin,
                       "verifier", "session", copy["store_id"], copy["object_id"], "fixture", source, restored)
    catalog.write_catalog(data, Path(sys.argv[1]), journal_path=db)
