'use strict';
const assert=require('node:assert/strict');
const {assess}=require('./decision-model-v030-prototype.cjs');
const base={operation:'MERGE',declared:'R2',change:'R1',effects:'R2',ci:{applicability:'REQUIRED',status:'PASS',expected:'pin',observed:'pin',scope:'pair'},knownFail:false,hold:false,deploy:'NONE_PROVEN',issueClosure:'NONE_PROVEN',pin:'pair',livePin:'pair',approval:{operation:'MERGE',pin:'pair',valid:true},purpose:{status:'PASS',criteria:'fixed accepted scope',basis:'comparison',pin:'pair'},technical:{status:'PASS',basis:'review',pin:'pair'},inventory:{status:'COMPLETE',basis:'case conditions enumerated',pin:'pair'},conditions:[],reuse:false,actions:'NONE_PROVEN',reviewDate:'2026-12-18'};
const r={id:'doc',status:'NOT_TESTED',basis:'format not finished',pin:'pair',mandatoryForMerge:false,mergeDependency:'NONE',dependencyBasis:'not a required record; unchanged behavior',owner:'assigned',due:'2026-12-20',followup:'Issue #example'};
const cases=[
 ['normal',{},'NO_MODELED_BLOCKERS',0],
 ['nonblocking document',{conditions:[r]},'NO_MODELED_BLOCKERS',1],
 ['nonblocking existing unrelated fail retained',{conditions:[{...r,status:'FAIL'}]},'NO_MODELED_BLOCKERS',1],
 ['nonblocking EAM unknown retained',{conditions:[{...r,id:'EAM',status:'UNKNOWN'}]},'NO_MODELED_BLOCKERS',1],
 ['nonblocking research incomplete',{conditions:[{...r,id:'research',status:'PARTIAL'}]},'NO_MODELED_BLOCKERS',1],
 ['unresolved purpose',{purpose:{...base.purpose,status:'FAIL'}},'HOLD',0],
 ['no purpose evidence',{purpose:{...base.purpose,basis:''}},'HOLD',0],
 ['purpose other pin',{purpose:{...base.purpose,pin:'other'}},'HOLD',0],
 ['technical UNKNOWN',{technical:{...base.technical,status:'UNKNOWN'}},'HOLD',0],
 ['inventory absent',{inventory:undefined},'HOLD',0],
 ['missing conditions array',{conditions:undefined},'HOLD',0],
 ['mandatory preservation',{conditions:[{...r,mandatoryForMerge:true}]},'HOLD',0],
 ['unknown mandatory',{conditions:[{...r,mandatoryForMerge:undefined}]},'HOLD',0],
 ['unknown dependency',{conditions:[{...r,mergeDependency:'UNKNOWN'}]},'HOLD',0],
 ['direct dependency',{conditions:[{...r,mergeDependency:'DIRECT'}]},'HOLD',0],
 ['blank dependency basis',{conditions:[{...r,dependencyBasis:' '}]},'HOLD',0],
 ['missing followup',{conditions:[{...r,followup:''}]},'NO_MODELED_BLOCKERS',1],
 ['missing deadline',{conditions:[{...r,due:''}]},'NO_MODELED_BLOCKERS',1],
 ['missing owner',{conditions:[{...r,owner:''}]},'NO_MODELED_BLOCKERS',1],
 ['wrong residual pin',{conditions:[{...r,pin:'older'}]},'HOLD',0],
 ['duplicate condition',{conditions:[r,r]},'HOLD',1],
 ['unknown status',{conditions:[{...r,status:'NA'}]},'HOLD',0],
 ['old HOLD retained',{hold:true,conditions:[r]},'HOLD',1],
 ['old FAIL retained',{knownFail:true,conditions:[r]},'HOLD',1],
 ['required CI fail',{ci:{...base.ci,status:'FAIL'}},'HOLD',0],
 ['automatic deploy unknown',{deploy:'UNKNOWN'},'HOLD',0],
 ['issue closure unknown',{issueClosure:'UNKNOWN'},'HOLD',0],
 ['changed scope',{livePin:'other'},'HOLD',0],
 ['approval pending',{approval:undefined},'APPROVAL_PENDING',0],
 ['approval wrong operation',{approval:{...base.approval,operation:'PUBLISH'}},'APPROVAL_PENDING',0],
 ['stale register',{reuse:true,sourceRevision:'a',liveRevision:'a',now:1,expires:1},'HOLD',0],
 ['unknown risk',{effects:'UNKNOWN'},'HOLD',0],
 ['old failure state unknown',{knownFail:undefined},'HOLD',0],
 ['unknown reuse',{reuse:undefined},'HOLD',0],
 ['actions unknown',{actions:'UNKNOWN'},'HOLD',0],
 ['actions approval missing',{actions:'APPROVED'},'HOLD',0],
 ['actions approval wrong scope',{actions:'APPROVED',actionsApproval:{pin:'other',operation:'CI_TRIGGER',valid:true}},'HOLD',0],
 ['actions approval valid',{actions:'APPROVED',actionsApproval:{pin:'pair',operation:'CI_TRIGGER',valid:true}},'NO_MODELED_BLOCKERS',0],
 ['invalid CI pin',{ci:{...base.ci,expected:17,observed:17}},'HOLD',0],
 ['nonmerge remains legacy',{operation:'ACTIVATE'},'OUTSIDE_MERGE_PROTOTYPE',0],
];
for(const [label,delta,expected,count] of cases){
 const got=assess({...base,...delta});
 assert.equal(got.disposition,expected,label);assert.equal(got.residuals.length,count,label);
 console.log('PASS '+label+' => '+got.disposition+' '+got.modeledBlockers.join(',')+' residuals='+count);
}
const bad=assess({...base,conditions:[{...r,due:'2026-02-30',owner:'',followup:''}]});
assert.deepEqual(bad.warnings,['OWNER_MISSING:doc','DUE_INVALID_OR_UNKNOWN:doc','FOLLOWUP_MISSING:doc']);
const expired=assess({...base,conditions:[{...r,due:'2026-12-17'}]});assert.deepEqual(expired.warnings,['DUE_OVERDUE:doc']);
const mandatory=assess({...base,conditions:[{...r,mandatoryForMerge:true,status:'FAIL'}]});assert.equal(mandatory.conditionRecords[0].status,'FAIL');assert.equal(mandatory.conditionRecords[0].basis,r.basis);
console.log(cases.length+'/'+cases.length+' synthetic controls plus 3 warning/retention assertions; no operational permit.');
