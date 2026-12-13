"""Stage 16: pair the exact same synthetic ZIP and source record across two workflows."""
import argparse, hashlib, json, os, platform, re, sys
from datetime import datetime, timezone
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from zipfile import ZIP_STORED, ZipFile

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--eam-dir', type=Path, required=True)
parser.add_argument('--trials', type=int, default=12)
args=parser.parse_args()
if not 1<=args.trials<=50:
    parser.error('trials must be 1..50')
sys.path.insert(0, str(args.eam_dir.resolve()))
import benchmark_intake as v15
import intake, journal
from test_intake import fixture, readback, ON

def digest(data): return hashlib.sha256(data).hexdigest()
def when(): return datetime.now(timezone.utc).isoformat()
def stage(times, key, fn):
    t=perf_counter_ns()
    value=fn()
    times[key]=(perf_counter_ns()-t)/1e6
    return value

def fields(ctx):
    out={f:ctx['evidence'][f] for f in v15.MANUAL_FIELDS}
    out.update(storeId=ctx['store']['id'],objectId=ctx['target']['objectId'],
               retainUntil=ctx['retention']['until'],proof=ctx['certificate']['id'])
    return out

def ensure_fields(doc, reference):
    return {'omissions':sum(k not in doc for k in reference),
            'mismatches':sum(k in doc and doc[k]!=v for k,v in reference.items())}

def manual_verify(source, read, rec):
    b=read.read_bytes()
    if not (v15.verify_equal(source,read) and len(b)==rec['size'] and digest(b)==rec['sha256']):
        raise AssertionError('manual byte/size/SHA/CRC mismatch')

def trial(method, ctx, source, base):
    times={}
    saved=base/'saved.zip'
    read=base/'readback.zip'
    reference=fields(ctx)
    if method=='manual':
        record=stage(times,'metadata_prepare',lambda:fields(ctx))
    else:
        plan=stage(times,'metadata_prepare',lambda:intake.make_plan(ctx,source,ON))
    stage(times,'save',lambda:v15.new_copy(source,saved))
    stage(times,'reacquire',lambda:v15.new_copy(saved,read))
    if method=='manual':
        stage(times,'compare',lambda:manual_verify(source,read,record))
        p=base/'receipt.json'
        def reg():
            record.update(verification='PASS',verificationActor='synthetic-reviewer')
            with p.open('x',encoding='utf-8') as out: json.dump(record,out)
        stage(times,'register',reg)
        resumed=stage(times,'resume_record',lambda:json.loads(p.read_bytes()))
        checks=ensure_fields(resumed,reference)
        assert resumed['verification']=='PASS'
    else:
        receipt=stage(times,'compare',lambda:intake.confirm(ctx,source,read,plan,readback(plan,ctx),ON))
        raw=journal.encode(receipt)
        p=base/'receipt.sqlite'
        key=stage(times,'register',lambda:journal.register(p,raw,journal.digest(raw)))
        resumed=stage(times,'resume_record',lambda:journal.inspect(p,key)['receipt'])
        checks={'omissions':sum(k not in resumed for k in receipt),
                'mismatches':sum(k in resumed and resumed[k]!=v for k,v in receipt.items())}
        assert resumed['verification']['zipStatus']=='PASS'
        assert resumed['formal_preservation']=='NOT_ASSESSED'
    assert checks=={'omissions':0,'mismatches':0}
    return {'ms':times,'total_ms':sum(times.values()),**checks,'rework':0}

def make_zip(data_bytes, p):
    rng=Random(13)
    with ZipFile(p,'x',compression=ZIP_STORED) as arc:
        q,r=divmod(data_bytes,25)
        for i in range(25):
            arc.writestr(f'sample-{i:02d}.bin',rng.randbytes(q+(i<r)) )

begin=when()
results={}
controls={}
with TemporaryDirectory(prefix='gpg16-size-') as d:
    work=Path(d)
    for label,payload in [('small',65_536),('middle',1_048_575),('large',67_108_864)]:
        source=work/f'{label}.zip'
        make_zip(payload,source)
        ctx=fixture(source)
        expected=fields(ctx)
        assert len(expected)==len(set(expected))==19
        rows={'manual':[],'guarded':[]}
        for i in range(args.trials):
            pair=('manual','guarded') if i%2==0 else ('guarded','manual')
            for method in pair:
                with TemporaryDirectory(prefix=f'{label}-{i}-{method}-',dir=work) as w:
                    rows[method].append(trial(method,ctx,source,Path(w)))
        for method,x in list(rows.items()):
            rows[method]=dict(
                successes=len(x), omission=sum(t['omissions'] for t in x),
                mismatch=sum(t['mismatches'] for t in x), rework=sum(t['rework'] for t in x),
                median_ms={k:round(median(t['ms'][k] for t in x),3) for k in x[0]['ms']},
                median_total_ms=round(median(t['total_ms'] for t in x),3), samples=x)
        results[label]={'bytes':source.stat().st_size,'sha256':digest(source.read_bytes()),'entries':25,**rows}
        if label=='small':
            typo=dict(expected,runId='99999')
            omitted=dict(expected)
            omitted.pop('runId')
            controls['typed_wrong_run_detected']=ensure_fields(typo,expected)['mismatches']==1
            controls['omitted_run_detected']=ensure_fields(omitted,expected)['omissions']==1
            # A guarded intake consumes source material as supplied: import is not an oracle for an already-wrong source.
            plan=intake.make_plan(ctx,source,ON)
            with TemporaryDirectory(prefix='badbytes-',dir=work) as bad:
                changed=Path(bad)/'changed.zip'
                make_zip(payload+1,changed)
                for method in ('manual','guarded'):
                    try:
                        if method=='manual':
                            manual_verify(source,changed,expected)
                        else:
                            intake.confirm(ctx,source,changed,plan,readback(plan,ctx),ON)
                    except (AssertionError, ValueError, intake.Hold) as e:
                        controls[f'{method}_different_valid_zip_detected']=True
                    else:
                        controls[f'{method}_different_valid_zip_detected']=False
        source.unlink()
assert all(controls.values())
print(json.dumps(dict(
    start_utc=begin, end_utc=when(), platform=platform.platform(),
    python=sys.version.split()[0], eam_module_sha256={k:digest((args.eam_dir/k).read_bytes()) for k in ('benchmark_intake.py','intake.py','journal.py','test_intake.py')},
    notes='Paired AB/BA on same host. Roles simulated, not independently authenticated. No cloud/physical device. Aggregate processing stages counted by script, not clicks or human durations.',
    trial_count_per_size_per_method=args.trials,
    synthetic_per_trial=dict(repeated_fields_manual=19,repeated_fields_guarded=0,
                              timed_workflow_milestones_each=6, physical_handoffs='NOT_TESTED',
                              operator_actions_and_times='NOT_TESTED', owner_time='NOT_TESTED',
                              downtime='NOT_TESTED', cloud_wait='NOT_TESTED'),
    cases=results, negative_controls=controls),indent=2,ensure_ascii=False))
