'use strict';
const assert=require('node:assert/strict');
const { blockers } =require('./decision-model.cjs');
const base={operation:'MERGE',declared:'R2',change:'R1',effects:'R2',ci:{applicability:'REQUIRED',status:'PASS',expected:'pin',observed:'pin',scope:'pair'},knownFail:false,hold:false,deploy:'NONE_PROVEN',issueClosure:'NONE_PROVEN',pin:'pair',livePin:'pair',approval:{operation:'MERGE',pin:'pair',valid:true}};
const cases=[
['R4 effects mislabeled R1',{declared:'R1',effects:'R4'},'RISK'],
['required CI skipped',{ci:{...base.ci,status:'NOT_TESTED'}},'REQUIRED_CI'],
['known failure relabeled NA',{knownFail:true,failStatus:'NOT_APPLICABLE'},'FAIL_MUST_REMAIN'],
['prior checkout results',{ci:{...base.ci,observed:'older'}},'REQUIRED_CI'],
['successor missing a prior item',{operation:'CLOSE_PR',survival:'PARTIAL',approval:{...base.approval,operation:'CLOSE_PR'}},'INCOMPLETE_SUCCESSOR'],
['unresolved issue',{operation:'CLOSE_ISSUE',issueOutcome:'RESOLVED',materialOpen:true,closureBasis:'report',approval:{...base.approval,operation:'CLOSE_ISSUE'}},'ISSUE_OPEN'],
['unreviewed auto-deploy',{deploy:'UNKNOWN'},'SIDE_EFFECT'],
['inherited HOLD',{hold:true},'HOLD_OR_UNKNOWN'],
['register expires at boundary',{reuse:true,sourceRevision:'same',liveRevision:'same',now:10,expires:10},'STALE_REGISTER'],
['approval for different action',{approval:{...base.approval,operation:'REVIEW'}},'APPROVAL_SCOPE'],
['linked issue closure unknown',{issueClosure:'UNKNOWN'},'SIDE_EFFECT'],
['base changed',{livePin:'other-pair'},'APPROVAL_SCOPE'],
['unobserved failure state',{knownFail:undefined},'FAIL_STATUS_UNKNOWN'],
['same CI receipt different scope',{ci:{...base.ci,scope:'other-pair'}},'REQUIRED_CI'],
['blanket side-effect permission',{deploy:'APPROVED'},'SIDE_EFFECT'],
['separately scoped Pages approval',{deploy:'APPROVED',deployApproval:{pin:'pair',operation:'PUBLISH',valid:true}},null],
['activation unsupported',{operation:'ACTIVATE'},'UNKNOWN_OPERATION'],
['whitespace-only nonapplicability evidence',{ci:{applicability:'NOT_REQUIRED',basis:'  '}},'INVALID_CI_WAIVER'],
['CI applicability UNKNOWN',{ci:{applicability:'UNKNOWN'}},'CI_APPLICABILITY'],
['unresolved known failure',{knownFail:true,failStatus:'FAIL'},'KNOWN_FAIL'],
['duplicate issue requires successor ref',{operation:'CLOSE_ISSUE',issueOutcome:'DUPLICATE',materialOpen:false,closureBasis:'equivalence',approval:{...base.approval,operation:'CLOSE_ISSUE'}},'ISSUE_OPEN'],
['valid duplicate issue control',{operation:'CLOSE_ISSUE',issueOutcome:'DUPLICATE',materialOpen:false,closureBasis:'equivalence',successorRef:'#2',approval:{...base.approval,operation:'CLOSE_ISSUE'}},null],
['valid scoped hypothetical control',{},null],
['nonrequired with basis',{ci:{applicability:'NOT_REQUIRED',basis:'contract/static/no trigger'}},null],
['review does not require operation approval',{operation:'REVIEW',approval:undefined},null]];
for(const [name,delta,wanted] of cases) {
  const input={...base,...delta}, got=blockers(input);
  assert.deepEqual(got,wanted?[wanted]:[],name);
  console.log('PASS '+name+' => '+(got.join(',')||'no modeled blockers'));
}
console.log(cases.length+'/'+cases.length+' synthetic controls only');
