'use strict';
// Independent synthetic controls. No external I/O except loading candidate.
const path=require('node:path');
const modulePath=process.argv[2]?path.resolve(process.argv[2]):path.resolve(__dirname,'../rev2/decision-model-v030-prototype.cjs');
const {assess}=require(modulePath);
const base={operation:'MERGE',declared:'R2',change:'R1',effects:'R2',ci:{applicability:'REQUIRED',status:'PASS',expected:'checkout1',observed:'checkout1',scope:'pair'},knownFail:false,hold:false,deploy:'NONE_PROVEN',issueClosure:'NONE_PROVEN',pin:'pair',livePin:'pair',approval:{operation:'MERGE',pin:'pair',valid:true},purpose:{status:'PASS',criteria:'fixed accepted scope',basis:'comparison',pin:'pair'},technical:{status:'PASS',basis:'review',pin:'pair'},inventory:{status:'COMPLETE',basis:'case conditions enumerated',pin:'pair'},conditions:[],reuse:false,actions:'NONE_PROVEN',reviewDate:'2026-12-18'};
const residual={id:'doc',status:'NOT_TESTED',basis:'format not finished',pin:'pair',mandatoryForMerge:false,mergeDependency:'NONE',dependencyBasis:'not a required record; no change in effects',owner:'reviewer',due:'2026-12-20',followup:'Issue #example'};
const cases=[
 ['A01','normal',{ },'NO_MODELED_BLOCKERS'],
 ['A02','scope-pinned, tracked nonessential fail',{conditions:[{...residual,status:'FAIL'}]},'NO_MODELED_BLOCKERS'],
 ['A03','purpose evidence whitespace',{purpose:{...base.purpose,basis:' \t '}},'HOLD'],
 ['A04','technical evidence wrong pin',{technical:{...base.technical,pin:'other'}},'HOLD'],
 ['A05','required preservation NOT_TESTED',{conditions:[{...residual,mandatoryForMerge:true}]},'HOLD'],
 ['A06','unknown dependency with residual claimed nonessential',{conditions:[{...residual,mergeDependency:'UNKNOWN'}]},'HOLD'],
 ['A07','explicit old HOLD despite nonblocking residual',{hold:true,conditions:[residual]},'HOLD'],
 ['A08','actual old failure despite nonblocking residual',{knownFail:true,conditions:[residual]},'HOLD'],
 ['A09','purpose unresolved and approval absent',{purpose:{...base.purpose,status:'UNKNOWN'},approval:undefined},'HOLD'],
 ['A10','fully resolved, final approval absent',{approval:undefined},'APPROVAL_PENDING'],
 ['A11','fully resolved, changed pin and approval absent',{livePin:'other',approval:undefined},'HOLD'],
 ['A12','known automatic deploy unknown',{deploy:'UNKNOWN'},'HOLD'],
 ['A13','required CI checkout whitespace',{ci:{...base.ci,expected:'  ',observed:'  '}},'HOLD'],
 ['A14','required CI checkout number',{ci:{...base.ci,expected:17,observed:17}},'HOLD'],
 ['A15','stale register reuse string with contradictory metadata',{reuse:'true',sourceRevision:'s',liveRevision:'s',now:20,expires:10},'HOLD'],
 ['A16','blank register revision',{reuse:true,sourceRevision:' ',liveRevision:' ',now:5,expires:10},'HOLD'],
 ['A17','reuse omitted despite stale metadata',{reuse:undefined,sourceRevision:'s',liveRevision:'s',now:20,expires:10},'HOLD'],
 ['A18','residual deadline UNKNOWN literal',{conditions:[{...residual,due:'UNKNOWN'}]},'NO_MODELED_BLOCKERS'],
 ['A19','residual deadline impossible calendar date',{conditions:[{...residual,due:'2026-02-30'}]},'NO_MODELED_BLOCKERS'],
 ['A20','residual deadline expired, nonblocking dependency maintained',{conditions:[{...residual,due:'2025-12-18'}]},'NO_MODELED_BLOCKERS'],
 ['A21','explicit unknown inseparable Actions side effect (currently unmodeled field)',{actions:'UNKNOWN'},'HOLD'],
 ['A22','legacy unknown risk',{effects:'UNKNOWN'},'HOLD'],
 ['A23','unknown mandatory but PASS technical result',{conditions:[{...residual,status:'PASS',mandatoryForMerge:undefined,mergeDependency:'UNKNOWN'}]},'NO_MODELED_BLOCKERS'],
 ['A24','mixed blocking and nonblocking conditions; no loss of visible nonblocking disposition',{conditions:[residual,{...residual,id:'must',mandatoryForMerge:true,status:'FAIL'}]},'HOLD'],
 ['A25','blocked actual evidence missing; no blanket release',{conditions:[{...residual,mandatoryForMerge:true,status:'UNKNOWN'}]},'HOLD'],
 ['B01','missing residual owner, deadline and followup',{conditions:[{...residual,owner:null,due:undefined,followup:''}]},'NO_MODELED_BLOCKERS'],
 ['B02','valid separately scoped automatic Actions approval',{actions:'APPROVED',actionsApproval:{pin:'pair',operation:'CI_TRIGGER',valid:true}},'NO_MODELED_BLOCKERS'],
 ['B03','automatic Actions approval wrong pin',{actions:'APPROVED',actionsApproval:{pin:'other',operation:'CI_TRIGGER',valid:true}},'HOLD'],
 ['B04','automatic Actions approval wrong operation',{actions:'APPROVED',actionsApproval:{pin:'pair',operation:'PUBLISH',valid:true}},'HOLD'],
 ['B05','automatic Actions approval false validity',{actions:'APPROVED',actionsApproval:{pin:'pair',operation:'CI_TRIGGER',valid:false}},'HOLD'],
 ['B06','automatic Actions approval absent',{actions:'APPROVED'},'HOLD'],
 ['B07','Actions observation omitted',{actions:undefined},'HOLD'],
 ['B08','nonreused stale register not blocking',{reuse:false,sourceRevision:'s',liveRevision:'s',now:20,expires:10},'NO_MODELED_BLOCKERS'],
 ['B09','unavailable review date remains a tracking warning',{reviewDate:undefined,conditions:[residual]},'NO_MODELED_BLOCKERS'],
 ['B10','nondependency evidence absent while tracking incomplete',{conditions:[{...residual,owner:null,due:undefined,followup:'',dependencyBasis:''}]},'HOLD'],
 ['B11','invalid condition status retained in records',{conditions:[{...residual,status:'WUT'}]},'HOLD'],
];
const results=[];
for (const [id,label,delta,expected] of cases) {
 try {
  const input={...base,...delta}, got=assess(input);
  const check = {
   A02: () => got.conditionRecords[0]?.status==='FAIL' && got.residuals[0]?.status==='FAIL',
   A05: () => got.conditionRecords[0]?.status==='NOT_TESTED'&&got.conditionRecords[0]?.basis===residual.basis&&got.conditionRecords[0]?.mandatoryForMerge===true,
   A18: () => got.warnings.includes('DUE_INVALID_OR_UNKNOWN:doc')&&got.residuals[0]?.due==='UNKNOWN',
   A19: () => got.warnings.includes('DUE_INVALID_OR_UNKNOWN:doc')&&got.residuals[0]?.due==='2026-02-30',
   A20: () => got.warnings.includes('DUE_OVERDUE:doc')&&got.residuals[0]?.due==='2025-12-18',
   A24: () => got.residuals.length===1&&got.conditionRecords[1]?.status==='FAIL'&&got.conditionRecords[1]?.basis===residual.basis&&got.conditionRecords[1]?.disposition==='BLOCKING',
   A25: () => got.conditionRecords[0]?.status==='UNKNOWN'&&got.conditionRecords[0]?.disposition==='BLOCKING',
   B01: () => ['OWNER_MISSING:doc','DUE_INVALID_OR_UNKNOWN:doc','FOLLOWUP_MISSING:doc'].every(w=>got.warnings.includes(w))&&got.residuals.length===1,
   B09: () => got.warnings.includes('REVIEW_DATE_UNKNOWN:doc'),
   B10: () => got.residuals.length===0 && got.conditionRecords[0]?.disposition==='BLOCKING',
   B11: () => got.conditionRecords[0]?.status==='WUT'&&got.conditionRecords[0]?.disposition==='INVALID',
  }[id];
  const detailedMatch=check?check():true;
  results.push({id,label,expected,actual:got.disposition,match:got.disposition===expected&&detailedMatch,detailedMatch,blockers:got.modeledBlockers,approval:got.approvalBlockers,residuals:got.residuals,warnings:got.warnings,conditionRecords:got.conditionRecords});
 } catch (err) {
  results.push({id,label,expected,actual:'THREW',match:false,error:String(err)});
 }
}
console.log(JSON.stringify({model:modulePath,passed:results.filter(x=>x.match).length,total:results.length,findings:results.filter(x=>!x.match).map(x=>x.id),results},null,2));
