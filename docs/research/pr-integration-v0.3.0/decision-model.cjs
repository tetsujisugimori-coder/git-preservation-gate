'use strict';
// Read-only policy simulation. No network, filesystem, state mutation or operational authority.
function blockers(x) {
  const b=[];
  const risks=['R1','R2','R3','R4'];
  const kind=['REVIEW','MERGE','CLOSE_PR','CLOSE_ISSUE'];
  if(!x || !kind.includes(x.operation)) return ['UNKNOWN_OPERATION'];
  if(!risks.includes(x.declared) || !risks.includes(x.change) || !risks.includes(x.effects) ||
      risks.indexOf(x.declared)<Math.max(risks.indexOf(x.change),risks.indexOf(x.effects))) b.push('RISK');
  if(!['REQUIRED','NOT_REQUIRED'].includes(x.ci?.applicability)) b.push('CI_APPLICABILITY');
  if(x.ci?.applicability==='REQUIRED' && (x.ci.status!=='PASS' || x.ci.expected!==x.ci.observed || !x.ci.expected || x.ci.scope!==x.pin)) b.push('REQUIRED_CI');
  if(x.ci?.applicability==='NOT_REQUIRED' && (typeof x.ci.basis!=='string' || !x.ci.basis.trim() || x.ci.historicalStatus==='FAIL')) b.push('INVALID_CI_WAIVER');
  if(typeof x.knownFail!=='boolean') b.push('FAIL_STATUS_UNKNOWN');
  if(x.knownFail===true) b.push(x.failStatus==='NOT_APPLICABLE'?'FAIL_MUST_REMAIN':'KNOWN_FAIL');
  if(x.operation==='CLOSE_PR' && !['EXACT','INCLUDED_AND_REFERENCES_VERIFIED'].includes(x.survival)) b.push('INCOMPLETE_SUCCESSOR');
  if(x.operation==='CLOSE_ISSUE' && (!['RESOLVED','DUPLICATE','SUCCESSOR','OUT_OF_SCOPE','DECLINED'].includes(x.issueOutcome) || x.materialOpen!==false || !x.closureBasis || (['DUPLICATE','SUCCESSOR'].includes(x.issueOutcome) && !x.successorRef))) b.push('ISSUE_OPEN');
  const side=(value,scope,operation)=>value==='NONE_PROVEN' || (value==='APPROVED' && !!x.pin && scope?.pin===x.pin && scope?.operation===operation && scope?.valid===true);
  if(x.operation==='MERGE' && (!side(x.deploy,x.deployApproval,'PUBLISH') || !side(x.issueClosure,x.closureApproval,'AUTO_CLOSE_ISSUE'))) b.push('SIDE_EFFECT');
  if(x.hold!==false) b.push('HOLD_OR_UNKNOWN');
  if(x.reuse===true && (x.sourceRevision!==x.liveRevision || !x.sourceRevision || !Number.isFinite(x.now) || !Number.isFinite(x.expires) || x.now>=x.expires)) b.push('STALE_REGISTER');
  if(x.operation!=='REVIEW' && (!x.pin || x.pin!==x.livePin || x.approval?.pin!==x.pin || x.approval?.operation!==x.operation || x.approval?.valid!==true)) b.push('APPROVAL_SCOPE');
  return b;
}
module.exports={blockers};
