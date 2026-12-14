import hashlib, hmac, tempfile, unittest, shutil, sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import integrated as I, journal
from test_ledger import snapshot

class Review(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.clock=datetime(2026,12,14,tzinfo=timezone.utc)
        self.trial=I.Trial(self.tmp.name,clock=lambda:self.clock)
        self.raw=snapshot('初期')
        self.first=self.trial.initialize(self.raw,'test-cat')
        self.state=self.first
        self.sources=[{'id':'evidence','sha256':'a'*64}]
        def sign(name, raw):
            return hmac.new(name.encode(),raw,hashlib.sha256).hexdigest()
        def read(name, request):
            p=dict(source=name,request=request,observedAt=I.tstamp(self.clock),floor=self.state['seq'],ticketSha=I.digest(self.state))
            return dict(payload=p,signature=sign(name,journal.encode(p)))
        self.w=I.Witnesses(['one','two'],read,lambda n,b,s:hmac.compare_digest(sign(n,b),s),independent_domain=lambda _: True)
    def install(self, data):
        proposal=self.trial.prepare(data,self.sources,self.w,lambda:self.sources)
        self.state=self.trial.commit(proposal['id'],proposal['sha256'],self.w,lambda:data,lambda:self.sources)['ticket']
    def test_reject_old_logical_generation_even_after_reformat(self):
        self.install(snapshot('新しい'))
        with self.assertRaises(I.Stopped):
            self.install(b'\n  '+self.raw)
    def test_commit_rejects_observations_expired_while_rereading(self):
        data=snapshot('新しい')
        p=self.trial.prepare(data,self.sources,self.w,lambda:self.sources)
        def slow_read():
            self.clock+=timedelta(seconds=20)
            return data
        with self.assertRaises(I.Stopped):
            self.trial.commit(p['id'],p['sha256'],self.w,slow_read,lambda:self.sources)
    def test_readonly_export_refuses_to_write_outside_isolated_path(self):
        with tempfile.TemporaryDirectory() as other_directory:
            out=Path(other_directory)/'outside.json'
            with self.assertRaises(I.Stopped):
                self.trial.export_generation(out,1)
            self.assertFalse(out.exists())
    def request(self, id="one", expires=2):
        return dict(id=id,service='drive',account='account',store='trial',object='original',
                    project='trial',actor='trial',size=8,expiresAt=I.tstamp(self.clock+timedelta(seconds=expires)))
    def seed_capacity(self):
        self.trial.observe_capacity(dict(service='drive',account='account',source='provider-report',
                    observedAt=I.tstamp(self.clock),basis='PROVIDER',total=100,used=75))
    def test_auth_delays_past_reservation_expiry_stop_start(self):
        self.seed_capacity()
        request=self.request()
        self.trial.reserve(request,admit=lambda *_:True)
        def delayed(*_):
            self.clock+=timedelta(seconds=5)
            return True
        with self.assertRaises(I.Stopped):
            self.trial.start(request['id'],admit=delayed)
    def test_expired_unstarted_reservation_object_can_be_reserved_again(self):
        self.seed_capacity()
        self.trial.reserve(self.request(),admit=lambda *_:True)
        self.clock+=timedelta(seconds=3)
        r=self.trial.reserve(self.request(id='different'),admit=lambda *_:True)
        self.assertEqual(r['state'],'HELD')
        self.assertEqual(self.trial.account('drive','account')['outstandingBytes'],8)
    def test_pending_uncertain_reservation_after_expiry_remains_counted(self):
        self.seed_capacity()
        self.trial.reserve(self.request(),admit=lambda *_:True)
        self.trial.start('one',admit=lambda *_:True)
        self.clock+=timedelta(seconds=3)
        self.trial.record_result('one',dict(outcome='UNCERTAIN'))
        self.assertEqual(self.trial.account('drive','account')['outstandingBytes'],8)
        with self.assertRaises(I.Stopped):
            self.trial.reserve(self.request(id='different'),admit=lambda *_:True)
    def test_independent_binding_survives_local_bytewise_database_rollback(self):
        old=self.trial.path.with_suffix('.saved')
        shutil.copyfile(self.trial.path, old)
        self.install(snapshot('新しい'))
        shutil.copyfile(old,self.trial.path)
        self.assertEqual(self.trial.head(),self.first)
        with self.assertRaises(I.Stopped):
            self.trial.prepare(snapshot('次の候補'),self.sources,self.w,lambda:self.sources)
        # If all trusted sources ALSO yield old values, isolated matching cannot be latestness.
        self.state=self.first
        raw=snapshot('次の候補')
        p=self.trial.prepare(raw,self.sources,self.w,lambda:self.sources)
        r=self.trial.commit(p['id'],p['sha256'],self.w,lambda:raw,lambda:self.sources)
        self.assertFalse(r['allSourcesRollbackDetectable'])
        self.assertFalse(r['formalAcceptance'])
    def test_account_settlement_proof_not_transferrable_to_different_account(self):
        self.seed_capacity()
        request=self.request()
        self.trial.reserve(request,admit=lambda *_:True)
        self.trial.start('one',admit=lambda *_:True)
        self.trial.record_result('one',dict(outcome='COMMITTED',receiptSha='a'*64,
                     actualSize=8,requestSha=I.digest(request)),authenticate=lambda *_:True)
        self.clock+=timedelta(seconds=1)
        with self.assertRaises(I.Stopped):
            self.trial.observe_capacity(dict(service='drive',account='other',source='provider',
                    observedAt=I.tstamp(self.clock),basis='PROVIDER',total=100,used=90),
                    reconciliation={'one':'a'*64}, authenticate=lambda *_:True)
        self.assertEqual(self.trial.account('drive','account')['outstandingBytes'],8)
    def test_tampered_head_bytes_rejected_even_if_external_source_agrees(self):
        self.install(snapshot('新しい'))
        with closing(sqlite3.connect(self.trial.path)) as db, db:
            db.execute('UPDATE generations SET raw=? WHERE seq=2',(self.raw,))
        with self.assertRaises(I.Stopped):
            self.trial.prepare(snapshot('次の候補'),self.sources,self.w,lambda:self.sources)
    def test_audit_complete_without_coverage_provenance_not_release_match(self):
        primary=dict(identity='one',store='drive',copy='one.zip',sha256='a'*64,size=10,
                     classification='GENERAL_CI',generation=1,role='primary',retainUntil='2027-12-31T23:59:59+09:00')
        actual=dict(primary,readback='VERIFIED')
        receipt=dict(primary,receiptSha='b'*64,provenance='VERIFIED')
        result=I.audit(dict(index=[primary],inventory=[actual],receipts=[receipt],generation=1,
                   receiptsComplete=True,coverage=[dict(store='drive',state='ONLINE',inventoryComplete=True,
                   classes=['GENERAL_CI'],recognition='VERIFIED')]),self.clock)
        self.assertNotIn('MATCH', result['rows'][0]['status'])
if __name__=='__main__': unittest.main(verbosity=2)
