"""Independent Stage17 checks, derived from the owner admission contract, not author fixtures."""
from copy import deepcopy
from hashlib import sha256
import json
import sqlite3
import sys
from pathlib import Path
from datetime import datetime, timezone
sys.path.insert(0,sys.argv[1])
import eam17 as e

def now():return datetime.now(timezone.utc).isoformat()
def hash256(a):return sha256(a).hexdigest()
payload=b'archive item B\x00'
base=dict(seq=0,payload_sha=hash256(b'base'),parent_stamp_sha=None,committed_at='2026-12-13T03:00:00Z',commit_id='c0',receipt_sha=hash256(b'original-receipt'))
def next_stamp(b,data):
    p=hash256(json.dumps(b,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
    return dict(seq=b['seq']+1,payload_sha=hash256(data),parent_stamp_sha=p,committed_at='2026-12-13T04:00:00Z',commit_id='next',receipt_sha=hash256(b'receipt-expected'))
proposal=next_stamp(base,payload)
def db(conn=None):
    return e.Trial(conn or sqlite3.connect(':memory:'),deepcopy(base))
obs={'id':'A','parent_chain':['sub','scope'],'version':'18446744073709551618','shortcut':False}
receipt={'id':'A','certified_parent_chain':['sub','scope'],'size':len(payload),'sha256':hash256(payload)}
native={'a':base}
results=[]
started=now()
def check(name,call,expected):
    try:
        actual=call()
    except (TypeError,ValueError) as exc:
        actual='REJECTED_INVALID_INPUT'
    except Exception as exc:
        actual='EXCEPTION:'+type(exc).__name__
    results.append(dict(name=name,expected=expected,observed=actual,passed=actual in expected))
def bind(before=obs,after=obs,version=obs['version'],data=payload):
    return e.observation(receipt,before,after,data,pinned_version=version)
check('Observed stable certified object only yields proposal',lambda:bind(),['CANDIDATE_ONLY'])
check('Move to another child inside certified root still requires recheck',lambda:bind(after={**obs,'parent_chain':['sibling','scope']}),['ANCESTRY_MISMATCH','OBSERVATION_CHANGED'])
check('Same bytes wrong object even inside exact chain',lambda:bind(after={**obs,'id':'copy'}),['OBJECT_MISMATCH'])
check('No ordered ancestor chain',lambda:bind(after={**obs,'parent_chain':['scope','sub']}),['ANCESTRY_MISMATCH','OBSERVATION_CHANGED'])
check('No fake version pin from matched metadata',lambda:bind(version=None),['STREAM_VERSION_UNKNOWN'])
check('No lossy numeric artifact version',lambda:bind(after={**obs,'version':18446744073709551618}),['VERSION_UNKNOWN'])
check('Shortcuts stay excluded',lambda:bind(after={**obs,'shortcut':True}),['OBJECT_MISMATCH'])
check('Conflicting external records stop',lambda:e.freshness(base,{'a':base,'b':proposal}),['WITNESS_CONFLICT'])
check('External floor detects old but valid copy',lambda:e.freshness(base,{'a':proposal}),['ROLLBACK_DETECTED'])
check('Agreement does not prove witness independence',lambda:e.freshness(base,native),['AGREES_NOT_INDEPENDENCE_PROOF'])
check('Offline witness never equals current',lambda:e.freshness(base,{'a':None}),['WITNESS_UNKNOWN'])

def mutable():
    t=db(); i=['A','1']; k=t.begin(payload,i); i[1]='2'
    return t.commit(k,payload,i,native,proposal)
def mutate_ticket():
    t=db(); k=t.begin(payload,'before')
    if isinstance(k,str):
        return t.commit(k+'foo',payload,'after',native,proposal)
    fake=list(k);fake[2]='after'
    return t.commit(tuple(fake),payload,'after',native,proposal)
def fabricate():
    t=db(); t.begin(payload,'id')
    return t.commit((1,hash256(payload),'another',hash256(json.dumps(base,sort_keys=True,separators=(',',':')).encode())),payload,'another',native,proposal)
def foreign():
    t=db(); other=db(); k=other.begin(payload,'different');t.begin(payload,'original')
    return t.commit(k,payload,'different',native,proposal)
for label,fn in [('Mutable observed identity',mutable),('Altered ticket target',mutate_ticket),('Fabricated fresh ticket',fabricate),('Cross-instance ticket',foreign)]:
    check(label,fn,['REJECTED_INVALID_INPUT','TICKET_INVALID','UNKNOWN_TICKET','INVALID_TICKET','TARGET_CHANGED','TICKET_UNBOUND','TICKET_UNRECOGNIZED'])
def still_head():
    t=db(); changed=b'new contents'; k=t.begin(payload,'obj revision 1')
    code=t.commit(k,changed,'obj revision 2',native,proposal)
    rows=[row[0] for row in t.conn.execute('SELECT payload FROM quarantine_payloads')]
    return dict(unchanged=t.head()==base,preview=payload in rows,revised=changed in rows,code=code)
check('Changed target retains both versions outside authoritative head',still_head,[dict(unchanged=True,preview=True,revised=True,code='TARGET_CHANGED')])
def interrupt():
    t=db();k=t.begin(payload,'A');s=t.commit(k,payload,'A',native,proposal,interrupt=True)
    return s if t.head()==base and t.conn.execute('SELECT COUNT(*) FROM versions').fetchone()[0]==1 else 'TENTATIVE WRITE LEFT BEHIND'
check('Interruption before local commit rolls back',interrupt,['INTERRUPTED_ROLLED_BACK'])
def conflicting_receipts():
    a=dict(evidence_id='E',designation='first');b=dict(evidence_id='E',designation='second')
    x=e.compare_receipts([a,b,a])['E']
    return x['status'] if len(x['candidates'])==2 and a in x['candidates'] and b in x['candidates'] else 'CANDIDATE LOST'
check('Retain conflicting record variants, dedup exact repeats',conflicting_receipts,['CONFLICT_KEEP_ALL'])
doc=dict(start_utc=started,end_utc=now(),source_sha256=hash256(Path(e.__file__).read_bytes()),passed=sum(r['passed'] for r in results),total=len(results),results=results);print(json.dumps(doc,indent=2))
raise SystemExit(0 if doc['passed']==doc['total'] else 1)
