"""Isolated recovery experiment. The fixture contains synthetic evidence only."""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import integrated as eam
import journal
from test_ledger import snapshot

NAME = "EAM-22-JG-generation-snapshot.zip"
FLOOR = "EAM-22-JG-external-floor.json"
CATALOG = "eam22-isolated-generation"
MEMBERS = {
    "ledger.json", "ticket.json", "prior-ledger.json", "prior-ticket.json",
    "storage-receipt.json", "restore-reference.json", "generation-check.json"
}


def make_snapshot(root):
    current = snapshot("第22次・確定済み隔離世代2")
    previous = snapshot("第22次・隔離世代1")
    sources = []
    old = eam.ticket(CATALOG, 1, previous, None, sources)
    new = eam.ticket(CATALOG, 2, current, old, sources)
    floor = dict(catalog=CATALOG, generation=2, ticketSha=eam.digest(new), scope="SYNTHETIC")
    receipt = {
        "scope": "SYNTHETIC", "ledgerBytes": len(current),
        "ledgerSha": journal.digest(current), "ticketSha": eam.digest(new),
        "floorSha": eam.digest(floor)
    }
    restore = {
        "ledger": "ledger.json", "ticket": "ticket.json", "floor": FLOOR,
        "authorization": "isolated scratch only"
    }
    record = dict(catalog=CATALOG, generation=2, parent=eam.digest(old), latestness="UNKNOWN")
    files = {
        "ledger.json": current, "ticket.json": journal.encode(new),
        "prior-ledger.json": previous, "prior-ticket.json": journal.encode(old),
        "storage-receipt.json": journal.encode(receipt), "restore-reference.json": journal.encode(restore),
        "generation-check.json": journal.encode(record)
    }
    with zipfile.ZipFile(root / NAME, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    (root / FLOOR).write_bytes(journal.encode(floor))


def restore_from_files(raw, ticket, previous, floor):
    """An intact static observation supports a historical reference only."""
    if raw is None:
        return "HOLD_LEDGER_UNAVAILABLE"
    if floor is None:
        return "UNKNOWN_EXTERNAL_FLOOR"
    if floor["catalog"] != ticket["catalog"]:
        return "HOLD_FLOOR_CATALOG"
    if ticket["seq"] < floor["generation"]:
        return "HOLD_ROLLBACK"
    if ticket["ledgerSha"] != journal.digest(raw):
        return "HOLD_LEDGER_DIGEST"
    if ticket["seq"] != floor["generation"] or eam.digest(ticket) != floor["ticketSha"]:
        return "HOLD_FLOOR_TICKET"
    if ticket["parentTicketSha"] != (eam.digest(previous) if previous else None):
        return "HOLD_PARENT"
    return "BYTES_CONSISTENT_LATESTNESS_UNKNOWN"


def verify(snapshot_path, floor_path):
    with zipfile.ZipFile(snapshot_path) as archive:
        assert set(archive.namelist()) == MEMBERS and len(archive.namelist()) == len(MEMBERS)
        assert archive.testzip() is None
        receipt = eam.read_json(archive.read("storage-receipt.json"))
        restore = eam.read_json(archive.read("restore-reference.json"))
        record = eam.read_json(archive.read("generation-check.json"))
        raw = archive.read(restore["ledger"])
        old = archive.read("prior-ledger.json")
        ticket = eam.read_json(archive.read(restore["ticket"]))
        prior = eam.read_json(archive.read("prior-ticket.json"))
    floor_bytes = floor_path.read_bytes()
    floor = eam.read_json(floor_bytes)
    assert restore["floor"] == floor_path.name
    assert receipt["ledgerBytes"] == len(raw)
    assert receipt["ledgerSha"] == journal.digest(raw)
    assert receipt["ticketSha"] == eam.digest(ticket)
    assert receipt["floorSha"] == journal.digest(floor_bytes)
    assert prior["ledgerSha"] == journal.digest(old)
    assert record["parent"] == eam.digest(prior) == ticket["parentTicketSha"]
    assert record["generation"] == ticket["seq"] == floor["generation"]
    historical = "BYTES_CONSISTENT_LATESTNESS_UNKNOWN"
    old_floor = dict(floor, generation=1, ticketSha=eam.digest(prior))

    def fault():
        raise InterruptedError("isolated fault after generation insertion")

    with tempfile.TemporaryDirectory() as work:
        trial = eam.Trial(work)
        first = trial.initialize(old, CATALOG)
        # Test-only witnesses. No authenticated live witness is configured.
        def witness(source, request):
            return dict(payload=dict(source=source, request=request, observedAt=eam.tstamp(trial.clock()),
                                     floor=1, ticketSha=eam.digest(first)), signature=source)
        witness_pair = eam.Witnesses(["mock-a", "mock-b"], witness,
                                     lambda n, _b, s: n == s, independent_domain=lambda _: True)
        proposal = trial.prepare(raw, [], witness_pair, lambda: [])
        interrupted = False
        try:
            trial.commit(proposal["id"], proposal["sha256"], witness_pair, lambda: raw, lambda: [], fault=fault)
        except InterruptedError:
            interrupted = trial.head() == first
        resumed = trial.commit(proposal["id"], proposal["sha256"], witness_pair, lambda: raw, lambda: [])
        target = Path(work) / "restore.json"
        restored = trial.export_generation(target, 2)
        exact_restore = (resumed["ticket"] == ticket and target.read_bytes() == raw
                         and restored["latestness"] == "UNKNOWN")
    cases = [
        ("normal_gen2", restore_from_files(raw, ticket, prior, floor), historical),
        ("ledger_missing", restore_from_files(None, ticket, prior, floor), "HOLD_LEDGER_UNAVAILABLE"),
        ("ledger_rollback", restore_from_files(old, ticket, prior, floor), "HOLD_LEDGER_DIGEST"),
        ("ledger_and_ticket_rollback", restore_from_files(old, prior, None, floor), "HOLD_ROLLBACK"),
        ("all_sources_rollback", restore_from_files(old, prior, None, old_floor), historical),
        ("independent_floor_unavailable", restore_from_files(raw, ticket, prior, None), "UNKNOWN_EXTERNAL_FLOOR"),
        ("stale_candidate_mixed_in", restore_from_files(raw, prior, None, floor), "HOLD_ROLLBACK"),
        ("same_domain_copies_lost", restore_from_files(None, ticket, prior, None), "HOLD_LEDGER_UNAVAILABLE"),
        ("interrupted_restore_then_retry", interrupted and exact_restore, True),
    ]
    result = {
        "scope": "SYNTHETIC", "latestness": "UNKNOWN", "formalPreservation": False,
        "zipEntriesVerified": len(MEMBERS), "generations": [1, 2],
        "cases": [dict(case=n, actual=a, expected=e, pass_=a == e) for n, a, e in cases],
    }
    print(json.dumps(result, indent=2))
    assert all(a == e for _, a, e in cases)


if __name__ == "__main__":
    if sys.argv[1] == "create":
        make_snapshot(Path(sys.argv[2]))
    elif sys.argv[1] == "verify":
        verify(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        raise SystemExit("Expected create or verify")
