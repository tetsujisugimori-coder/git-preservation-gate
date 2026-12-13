import tempfile, sqlite3
from pathlib import Path
from dataclasses import asdict
from eam16 import Store, Check, Stamp, compare_freshness, digest, inspect_backup, export_history, reconstruct, sha, snapshot

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp); (root/".synthetic-eam16").touch()
    data=b'one'; (root/"E1.bin").write_bytes(data)
    receipt=dict(id='E1',size=len(data),sha256=sha(data),origin='repo@fixed',location='L1',category='CI',receipt_id='R1',retain_until='2027-12-13')
    verified={'E1': dict(sha256=sha(data),location='L1',independent=True,date='2026-12-13',receipt_sha256=digest(receipt))}
    certification={'L1':dict(category='CI',active=True,valid_from='2026-01-01')}
    provenance={'E1':dict(origin='repo@fixed')}
    args=(verified,certification,provenance,{'E1'})
    def run(rr): return reconstruct(root,rr,*args,as_of='2026-12-13')['records'][0]
    assert run([receipt])['state']=='完全復元'
    competing=dict(receipt,receipt_id='R2',retain_until='2028-01-01')
    first=run([receipt,competing]); second=run([competing,receipt])
    assert all('競合あり' in x['findings'] and x['activation']=='HOLD' for x in [first, second])
    assert first == second and first["recorded_retention"] is None
    assert {c["record"]["retain_until"] for c in first["receipt_candidates"]} == {"2027-12-13", "2028-01-01"}
    print("C1 PASS: order-independent HOLD and two retained candidates")
    old=snapshot('synthetic-eam16',0,None,{})
    new=snapshot('synthetic-eam16',1,old.revision,{'E1':1})
    assert compare_freshness(old,old,old,new)=='ROLLBACK_STOP'
    assert compare_freshness(old,old,old,None)=='UNKNOWN_STOP'
    invalid=Stamp('synthetic-eam16',-1,None,'not-a-digest','not-a-digest')
    assert compare_freshness(invalid,invalid,invalid,invalid)=='INVALID_STAMP_STOP'
    print("C2 PASS: valid later witness detects joint rollback; no witness and malformed witness stop")
    s=Store(root)
    p=s.begin('E1'); real=s.verified(p,{},data)
    fake=Check(**asdict(real))
    assert s.commit(fake,lambda:('E1',{},data))=='STALE_REQUEST'
    assert s.commit(real,lambda:('E1',{},data))=='COMMITTED'
    assert s.commit(real,lambda:('E1',{},data))=='STALE_REQUEST'
    print('C3 verified request identity and one-shot replay resistance PASS')
    bdir=root/'backup'; bdir.mkdir(); (bdir/'.synthetic-eam16-backup').touch()
    path,digest0=export_history(s,bdir)
    alias=bdir/('f'*64+'.json'); alias.write_bytes(path.read_bytes())
    result=inspect_backup(s,alias,digest0)
    assert inspect_backup(s,path,digest0) is not None
    assert result is None
    print("C4 PASS: exact original candidate accepted and renamed unrelated revision rejected")
