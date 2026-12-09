import copy
import ctypes
import errno
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tools.evidence_handoff import handoff as h
from tools.stage1b2 import adapter as a


class HandoffTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.q, self.ap = h.demo_inputs(self.root)
        self.storage = self.root/'storage'/'demo'
        self.receipt = self.root/'journal'/'demo'/'save.json'

    def go(self, name='one', pin=None):
        return h.run(self.q, self.ap, self.root/'journal', self.root/'verification',
                     name, pinned_receipt_hash=pin)

    def original(self):
        return self.root/'source'/'fixture.zip'

    def stored(self):
        return self.storage/'data'/'fixture.zip'

    def test_normal(self):
        b = self.original().read_bytes()
        out = self.go()
        self.assertEqual(out['status'], 'PASS')
        self.assertEqual(out['verification']['INDEPENDENCE_STATUS'], 'NOT_TESTED')
        self.assertFalse(out['production_permit'])
        self.assertEqual((self.root/'verification'/'one'/'retrieved.zip').read_bytes(), b)
        self.assertEqual(self.stored().read_bytes(), b)

    def test_offline_destination(self):
        # A missing mount cannot be distinguished from offline via this probe.
        (self.root/'storage').rename(self.root/'storage-offline')
        self.assertEqual(self.go()['status'], 'BLOCKED')
        self.assertFalse(self.receipt.exists())

    def test_abrupt_exit_after_save_before_receipt(self):
        code = """import os, sys
from pathlib import Path
from tools.evidence_handoff import handoff as h
root = Path(sys.argv[1])
# The child receives the ephemeral synthetic request and approval on stdin.
import json
q, ap = json.load(sys.stdin)
publish = h.a.publish_new
def interrupted(p,b):
    if p.name == 'save.json':
        os._exit(91)
    return publish(p,b)
h.a.publish_new = interrupted
h.run(q,ap,root/'journal',root/'verification','child')
"""
        child = subprocess.run([sys.executable, '-c', code, str(self.root)],
                               input=json.dumps([self.q, self.ap]), text=True, timeout=30)
        self.assertEqual(child.returncode, 91)
        b = self.stored().read_bytes()
        self.assertFalse(self.receipt.exists())
        self.assertEqual(self.go('new')['reason'], 'PIN_REQUIRED_NO_REWRITE')
        self.assertEqual(self.stored().read_bytes(), b)

    def test_same_name_different_content(self):
        self.storage.mkdir()
        (self.storage/'data').mkdir()
        self.stored().write_bytes(b'previous bytes')
        self.assertEqual(self.go()['reason'], 'JOURNAL_MISSING_NO_REWRITE')
        self.assertEqual(self.stored().read_bytes(), b'previous bytes')

    def test_same_bytes_existing_skip_duplicate(self):
        first = self.go()
        before = self.receipt.read_bytes()
        self.assertEqual(self.go('new')['reason'], 'PIN_REQUIRED_NO_REWRITE')
        second = self.go('new', first['receipt_sha256'])
        self.assertEqual(second['reason'], 'RESUME_VERIFY_ONLY')
        self.assertEqual(second['status'], 'PASS')
        self.assertEqual(self.receipt.read_bytes(), before)
        self.assertEqual(len(list((self.root/'storage').iterdir())), 1)

    def test_injected_enospc(self):
        real = a.publish_new
        def full(p,b):
            if p.name == 'fixture.zip':
                raise OSError(errno.ENOSPC,'injected')
            return real(p,b)
        with patch.object(a,'publish_new',side_effect=full):
            self.assertEqual(self.go()['reason'], 'SAVE_DID_NOT_COMPLETE')
        self.assertEqual(json.loads(self.receipt.read_bytes())['kind'], 'save-failure')
        self.assertFalse(self.stored().exists())

    def test_wrong_input_hash(self):
        self.q['files'][0]['sha256'] = '0'*64
        self.ap['request_sha256'] = a.digest(a.encoded(self.q))
        self.assertEqual(self.go()['reason'],'SAVE_DID_NOT_COMPLETE')
        self.assertFalse(self.stored().exists())

    def test_receipt_publish_failure(self):
        real = a.publish_new
        def fail(p,b):
            if p.name == 'save.json':
                raise OSError(errno.EIO,'injected')
            return real(p,b)
        with patch.object(a,'publish_new',side_effect=fail):
            self.assertEqual(self.go()['status'],'BLOCKED')
        self.assertFalse(self.receipt.exists())
        self.assertTrue(self.stored().is_file())
        self.assertEqual(self.go('new')['reason'],'PIN_REQUIRED_NO_REWRITE')

    def test_verification_publish_failure_retains_durable_save_pin(self):
        real = a.publish_new
        def full(p,b):
            if p.name == 'verification.json':
                raise OSError(errno.ENOSPC,'injected')
            return real(p,b)
        with patch.object(a,'publish_new',side_effect=full):
            failed = self.go()
        self.assertEqual(failed['status'], 'BLOCKED')
        self.assertEqual(failed['save']['kind'], 'save-receipt')
        self.assertEqual(failed['receipt_sha256'], a.digest(self.receipt.read_bytes()))
        self.assertEqual(failed['verification']['event_recorded'], 'UNKNOWN')
        self.assertFalse((self.root/'verification'/'one'/'verification.json').exists())
        self.assertEqual(self.go('fresh', failed['receipt_sha256'])['status'], 'PASS')

    def test_retrieval_failure(self):
        pin = self.go()['receipt_sha256']
        self.stored().unlink()  # fault in synthetic test area only
        self.assertNotEqual(self.go('new', pin)['status'],'PASS')
        self.assertTrue(self.receipt.is_file())

    def test_readback_failure_after_receipt_can_resume_in_fresh_process(self):
        save = h.r.save
        with patch.object(a, 'regular_bytes', wraps=a.regular_bytes) as read:
            def save_then_block_readback(*args):
                saved = save(*args)
                read.side_effect = OSError(errno.EIO, 'receipt readback temporarily unavailable')
                return saved

            with patch.object(h.r, 'save', side_effect=save_then_block_readback):
                failed = self.go()
        self.assertEqual(failed['reason'], 'IMMEDIATE_RECEIPT_READBACK_UNAVAILABLE')
        self.assertEqual(failed['save']['kind'], 'save-receipt')
        receipt = self.receipt.read_bytes()
        self.assertEqual(failed['receipt_sha256'], a.digest(receipt))
        self.assertFalse((self.root/'verification'/'one').exists())
        code = '''import json, sys
from pathlib import Path
from tools.evidence_handoff import handoff as h
root = Path(sys.argv[1])
request, approval, pin = json.load(sys.stdin)
result = h.run(request, approval, root/'journal', root/'verification',
               'fresh', pinned_receipt_hash=pin)
print(json.dumps(result))
'''
        child = subprocess.run([sys.executable, '-c', code, str(self.root)],
                               input=json.dumps([self.q, self.ap, failed['receipt_sha256']]),
                               text=True, capture_output=True, check=True, timeout=30)
        outcome = json.loads(child.stdout)
        self.assertEqual((outcome['status'], outcome['reason']), ('PASS', 'RESUME_VERIFY_ONLY'))
        self.assertEqual(self.receipt.read_bytes(), receipt)
        self.assertEqual(self.stored().read_bytes(), self.original().read_bytes())

    def test_same_length_mutation(self):
        pin = self.go()['receipt_sha256']
        b = self.stored().read_bytes()
        self.stored().write_bytes(bytes([b[0]^1])+b[1:])
        self.assertNotEqual(self.go('new',pin)['status'],'PASS')

    def test_wrong_pin(self):
        self.go()
        self.assertEqual(self.go('new','0'*64)['reason'],'RECEIPT_DIGEST_MISMATCH')

    def test_rebound_environment_refused(self):
        pin = self.go()['receipt_sha256']
        alt = copy.deepcopy(self.q)
        alt['receipt_metadata']['environment'] = 'other-context'
        self.q = alt
        self.ap['request_sha256'] = a.digest(a.encoded(alt))
        self.assertEqual(self.go('new',pin)['reason'],'NOT_A_BOUND_SUCCESS_RECEIPT')

    def test_real_off_contract(self):
        self.q['synthetic_only'] = False
        self.assertEqual(self.go()['status'],'BLOCKED')
        self.assertFalse(self.storage.exists())

@unittest.skipUnless(os.name == 'nt' and ctypes.windll.shell32.IsUserAnAdmin(),
                     'requires an elevated Windows token')
class ElevatedWindowsTest(unittest.TestCase):
    def test_elevated_token_cannot_store_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            request, approval = h.demo_inputs(root)
            outcome = h.run(request, approval, root/'journal', root/'verification', 'elevated')
            self.assertEqual(outcome['status'], 'BLOCKED')
            self.assertEqual(outcome['save']['kind'], 'save-failure')
            self.assertEqual(outcome['save']['operation']['reason'], 'ELEVATED_WINDOWS_TOKEN')
            self.assertFalse(outcome['production_permit'])
            self.assertEqual(list((root/'storage').iterdir()), [])


if __name__ == '__main__':
    unittest.main()
