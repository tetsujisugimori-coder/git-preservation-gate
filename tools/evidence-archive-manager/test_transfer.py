from datetime import date
import json
from pathlib import Path
import tempfile
import unittest

import journal
import transfer


class TransferTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "preview.zip"
        self.file.write_bytes(b"demo")
        self.metadata = dict(recognition_id=transfer.RECOGNITION, store_id="DRIVE-TRANSFER-01",
                             classification="NONCONFIDENTIAL_GENERAL", shared=False,
                             provider="DRIVE", save_route="DRIVE_CONNECTOR", parent_id="region-01",
                             created_at="2026-12-10T15:00:00Z", receive_by="2026-12-25", retain_until=None,
                             copy_id="copy", evidence_id="evidence", repository="example/project",
                             contract="transfer contract", object_id="fixture-id",
                             policy_version="0.5.0", recorded_by="fixture", head="a"*40, tree="b"*40,
                             size=4, sha256=journal.digest(b"demo"))
        self.region = dict(recognition_id=transfer.RECOGNITION, folder_id="region-01")

    def test_local_receipt_does_not_claim_retrieval(self):
        receipt = json.loads(transfer.prepare(self.file, self.metadata, self.region, date(2026, 12, 11)))
        self.assertIsNone(receipt["retain_until"])
        self.assertEqual(receipt["receive_by"], "2026-12-25")
        self.assertEqual(receipt["retrieval"], "NOT_TESTED")

    def test_reject_wrong_scope_or_provider_observations(self):
        for update in ({"recognition_id": "unrecognized"}, {"classification": "CONFIDENTIAL"},
                       {"shared": True}, {"size": 5}, {"sha256": "c"*64},
                       {"receive_by": "2027-02-01"}, {"retain_until": "2026-12-12"},
                       {"parent_id": "different"}, {"provider": "LOCAL"}, {"save_route": "BROWSER"},
                       {"created_at": "2026-12-10T14:59:59Z"}, {"created_at": "2026-12-11T15:00:00Z"}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                transfer.prepare(self.file, self.metadata | update, self.region, date(2026, 12, 11))
