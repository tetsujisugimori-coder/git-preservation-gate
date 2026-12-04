import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.level2 import receipt as r
from tools.stage1b2 import adapter as a
from datetime import datetime, timezone, timedelta

class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); self.src = self.root/'src'; self.dst = self.root/'dst'
        self.src.mkdir(); self.dst.mkdir()
        self.meta = dict(repository='example/synthetic', issue_pr='1', artifact_id='123', head='1'*40,
                         tree='2'*40, environment='synthetic-test', policy_version='v0.2.0',
                         policy_commit='3'*40, approval_id='synthetic', destination_id='synthetic-local',
                         acquisition_route='generated-synthetic-fixture', acquired_at=a.timestamp())
        self.makezip()
        self.q = dict(synthetic_only=True, risk=dict(confidential=False, destructive=False, strong_authenticity=False),
                      level=2, object_kind='synthetic-evidence', archive_required=True, attempt_id='test',
                      object_id='synthetic-zip', mode='direct', actor='test', source_root=str(self.src),
                      destination=str(self.dst), receipt_metadata=self.meta, files=[])
        self.bindfile()
        now = datetime.now(timezone.utc)
        self.ap = dict(authorization_verified=True, synthetic_only=True, production_permit=False,
                       **{k:self.q[k] for k in ('object_id','actor','source_root','destination','mode')},
                       valid_from=(now-timedelta(days=1)).isoformat(), valid_until=(now+timedelta(days=1)).isoformat(),
                       retention_until=(now+timedelta(days=365)).isoformat(), operations=['create','read'],
                       delete_move_overwrite='prohibited', acl_status='PASS')
        self.bind()
    def makezip(self, files=None):
        files = files or {'payload.txt': b'original synthetic bytes'}
        manifest = dict(head=self.meta['head'], tree=self.meta['tree'], files=[dict(path=k,size=len(v),sha256=a.digest(v)) for k,v in files.items()])
        with zipfile.ZipFile(self.src/'original.zip','w') as z:
            for k,v in files.items(): z.writestr(k,v)
            z.writestr('manifest.json',a.encoded(manifest))
    def bindfile(self):
        b=(self.src/'original.zip').read_bytes(); self.q['files']=[dict(path='original.zip',size=len(b),sha256=a.digest(b))]
    def bind(self): self.ap['request_sha256']=a.digest(a.encoded(self.q))
    def save(self): return r.save(self.q,self.ap,self.root/'journal')
    def verify(self):
        return r.verify(self.q,self.root/'journal',a.digest((self.root/'journal/save.json').read_bytes()),self.root/'verify')
    def test_normal_history(self):
        old=self.save(); self.assertEqual(old['kind'],'save-receipt')
        before=(self.root/'journal/save.json').read_bytes(); v=self.verify()
        self.assertEqual(v['VERIFICATION_STATUS'],'PASS'); self.assertEqual(v['INDEPENDENCE_STATUS'],'NOT_TESTED')
        self.assertEqual(before,(self.root/'journal/save.json').read_bytes()); self.assertFalse(v['production_permit'])
    def test_bad_hash(self):
        self.q['files'][0]['sha256']='0'*64; self.bind()
        self.assertEqual(self.save()['kind'],'save-failure'); self.assertFalse(list(self.dst.iterdir()))
    def test_missing_source(self):
        (self.src/'original.zip').unlink(); self.assertEqual(self.save()['kind'],'save-failure')
    def test_unapproved(self):
        self.ap['authorization_verified']=False
        self.assertEqual(self.save()['CUSTODY_STATUS'],'BLOCKED'); self.assertFalse(list(self.dst.iterdir()))
    def test_acl(self):
        self.ap['acl_status']='UNKNOWN'
        self.assertEqual(self.save()['CUSTODY_STATUS'],'BLOCKED')
    def test_non_synthetic(self):
        self.q['synthetic_only']=False; self.bind()
        self.assertEqual(self.save()['CUSTODY_STATUS'],'BLOCKED')
    def test_save_io_failure(self):
        with patch.object(a,'save',return_value=dict(status='BLOCKED',reason='INJECTED_WRITE_DENIED')):
            self.assertEqual(self.save()['kind'],'save-failure')
    def test_receipt_mismatch(self):
        self.save(); v=r.verify(self.q,self.root/'journal','0'*64,self.root/'verify')
        self.assertEqual(v['VERIFICATION_STATUS'],'FAIL')
    def test_actual_mismatch(self):
        self.save(); p=self.dst/'test/data/original.zip'; p.write_bytes(b'fault-copy')
        self.assertEqual(self.verify()['VERIFICATION_STATUS'],'FAIL')
    def test_retrieval_missing(self):
        self.save(); (self.dst/'test/data/original.zip').unlink()
        self.assertNotEqual(self.verify()['VERIFICATION_STATUS'],'PASS')
    def test_repeat_non_destructive(self):
        self.save(); snapshot={str(p):p.read_bytes() for p in self.dst.rglob('*') if p.is_file()}
        v=r.save(self.q,self.ap,self.root/'journal2'); self.assertEqual(v['kind'],'save-failure')
        self.assertEqual(snapshot,{str(p):p.read_bytes() for p in self.dst.rglob('*') if p.is_file()})
    def test_concurrent(self):
        with ThreadPoolExecutor(2) as pool:
            fs=[pool.submit(r.save,self.q,self.ap,self.root/('journal'+str(i))) for i in range(2)]
            self.assertEqual(sorted(f.result()['kind'] for f in fs),['save-failure','save-receipt'])
    def test_journal_collision(self):
        self.save(); before=(self.root/'journal/save.json').read_bytes()
        with self.assertRaises(FileExistsError): self.save()
        self.assertEqual(before,(self.root/'journal/save.json').read_bytes())
    def test_dangerous_zip_path(self):
        self.makezip({'../escape':b'x'}); self.bindfile(); self.bind()
        self.assertEqual(self.save()['kind'],'save-failure')
    def test_duplicate_zip(self):
        with zipfile.ZipFile(self.src/'original.zip','a') as z:z.writestr('payload.txt',b'duplicate')
        self.bindfile(); self.bind(); self.assertEqual(self.save()['kind'],'save-failure')
    def test_head_mismatch(self):
        self.meta['head']='4'*40; self.bind(); self.assertEqual(self.save()['kind'],'save-failure')
    def test_missing_manifest(self):
        with zipfile.ZipFile(self.src/'original.zip','w') as z:z.writestr('x',b'x')
        self.bindfile(); self.bind(); self.assertEqual(self.save()['kind'],'save-failure')
    def test_crc_corruption(self):
        p=self.src/'original.zip'; b=p.read_bytes(); p.write_bytes(b.replace(b'original synthetic bytes',b'corrupted synthetic byt',1))
        self.bindfile(); self.bind(); self.assertEqual(self.save()['kind'],'save-failure')
    def test_manifest_mismatch(self):
        with zipfile.ZipFile(self.src/'original.zip','w') as z:
            z.writestr('payload.txt',b'wrong content with valid CRC')
            z.writestr('manifest.json',a.encoded(dict(head=self.meta['head'],tree=self.meta['tree'],files=[dict(path='payload.txt',size=28,sha256='0'*64)])))
        self.bindfile(); self.bind(); self.assertEqual(self.save()['kind'],'save-failure')
    def test_compression_unsupported(self):
        p=self.src/'original.zip'; b=p.read_bytes()
        b=b.replace(b'PK\x03\x04\x14\x00\x00\x00\x00\x00',b'PK\x03\x04\x14\x00\x00\x00\x63\x00')
        # Central directory compression field is offset 10.
        b=bytearray(b); start=0
        while True:
            i=b.find(b'PK\x01\x02',start)
            if i<0: break
            b[i+10:i+12]=b'\x63\x00'; start=i+4
        p.write_bytes(b); self.bindfile(); self.bind()
        self.assertEqual(self.save()['kind'],'save-failure')
    def test_overlapping_area_non_destructive(self):
        self.save(); before={str(p):p.read_bytes() for p in self.dst.rglob('*') if p.is_file()}
        area=self.dst/'test/unexpected-area'
        with self.assertRaises(a.Rejected):
            r.verify(self.q,self.root/'journal',a.digest((self.root/'journal/save.json').read_bytes()),area)
        self.assertFalse(area.exists())
        self.assertEqual(before,{str(p):p.read_bytes() for p in self.dst.rglob('*') if p.is_file()})
    def test_receipt_array(self):
        j=self.root/'journal'; j.mkdir(); (j/'save.json').write_bytes(b'[1]')
        v=r.verify(self.q,j,a.digest(b'[1]'),self.root/'verify')
        self.assertEqual(v['kind'],'verification-failure')
        self.assertEqual(v['reason'],'RECEIPT_SCHEMA')
if __name__=='__main__': unittest.main(verbosity=2)
