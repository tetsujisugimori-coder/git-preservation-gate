'use strict';
// Read-only synthetic review; no permission or automatic execution.
// Keep every legacy blocker. Additional fields are synthetic observations, not proof.
const {blockers}=require('./decision-model.cjs');
const nonempty=v=>typeof v==='string'&&v.trim().length>0;
const validDate=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString().slice(0,10)===v;
const states=new Set(['PASS','FAIL','HOLD','UNKNOWN','NOT_TESTED','BLOCKED','PARTIAL']);
function assess(x){
 const legacy=blockers(x);
 if(x?.operation!=='MERGE') return {modeledBlockers:legacy,approvalBlockers:[],residuals:[],warnings:[],conditionRecords:[],disposition:'OUTSIDE_MERGE_PROTOTYPE'};
 const b=legacy.filter(v=>v!=='APPROVAL_SCOPE'), approval=legacy.filter(v=>v==='APPROVAL_SCOPE');
 const warning=[], residuals=[], records=[], ids=new Set();
 if(!nonempty(x.pin)||x.livePin!==x.pin) b.push('FIXED_SCOPE');
 if(x.purpose?.status!=='PASS'||!nonempty(x.purpose?.basis)||!nonempty(x.purpose?.criteria)||x.purpose?.pin!==x.pin) b.push('PURPOSE_UNCONFIRMED');
 if(x.technical?.status!=='PASS'||!nonempty(x.technical?.basis)||x.technical?.pin!==x.pin) b.push('TECHNICAL_UNCONFIRMED');
 if(x.inventory?.status!=='COMPLETE'||!nonempty(x.inventory?.basis)||x.inventory?.pin!==x.pin||!Array.isArray(x.conditions)) b.push('CONDITION_INVENTORY_UNKNOWN');
 if(x.ci?.applicability==='REQUIRED'&&(!nonempty(x.ci.expected)||!nonempty(x.ci.observed))) b.push('REQUIRED_CI');
 if(typeof x.reuse!=='boolean') b.push('REGISTER_REUSE_UNKNOWN');
 if(x.reuse===true&&(!nonempty(x.sourceRevision)||!nonempty(x.liveRevision))) b.push('STALE_REGISTER');
 const actionApproved=x.actions==='APPROVED'&&nonempty(x.pin)&&x.actionsApproval?.pin===x.pin&&x.actionsApproval?.operation==='CI_TRIGGER'&&x.actionsApproval?.valid===true;
 if(x.actions!=='NONE_PROVEN'&&!actionApproved) b.push('ACTIONS_SIDE_EFFECT');
 for(const c of Array.isArray(x.conditions)?x.conditions:[]){
   const record={id:c?.id??null,status:c?.status??null,basis:c?.basis??null,pin:c?.pin??null,mandatoryForMerge:c?.mandatoryForMerge??null,mergeDependency:c?.mergeDependency??null,dependencyBasis:c?.dependencyBasis??null,owner:c?.owner??null,due:c?.due??null,followup:c?.followup??null}; records.push(record);
   if(!c||!nonempty(c.id)||ids.has(c.id)||!states.has(c.status)||!nonempty(c.basis)||c.pin!==x.pin){record.disposition='INVALID';b.push('INVALID_CONDITION');continue;}
   ids.add(c.id);
   if(c.status==='PASS'){record.disposition='PASS';continue;}
   if(c.mandatoryForMerge!==false||c.mergeDependency!=='NONE'||!nonempty(c.dependencyBasis)){record.disposition='BLOCKING';b.push('CONDITION_BLOCKS:'+c.id);continue;}
   // Once non-dependency is evidenced, tracking defects are visible warnings, not artificial merge gates.
   const tracking=[];
   if(!nonempty(c.owner)) tracking.push('OWNER_MISSING');
   if(!validDate(c.due)) tracking.push('DUE_INVALID_OR_UNKNOWN');
   if(!nonempty(c.followup)) tracking.push('FOLLOWUP_MISSING');
   if(!validDate(x.reviewDate)) tracking.push('REVIEW_DATE_UNKNOWN');
   else if(validDate(c.due)&&c.due<x.reviewDate) tracking.push('DUE_OVERDUE');
   for(const issue of tracking) warning.push(issue+':'+c.id);
   record.disposition='NONBLOCKING_RESIDUAL';record.tracking=tracking;
   residuals.push({...record});
 }
 const modeledBlockers=[...new Set(b)];
 return {modeledBlockers,approvalBlockers:approval,residuals,conditionRecords:records,warnings:warning,disposition:modeledBlockers.length?'HOLD':approval.length?'APPROVAL_PENDING':'NO_MODELED_BLOCKERS'};
}
module.exports={assess};
