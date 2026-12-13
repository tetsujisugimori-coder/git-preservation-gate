'use strict';
(function(scope){
const canon=value=>{
 if(value===null||typeof value==='string'||typeof value==='boolean')return JSON.stringify(value);
 if(Number.isSafeInteger(value))return JSON.stringify(value);
 if(Array.isArray(value))return '['+value.map(canon).join(',')+']';
 if(value&&Object.getPrototypeOf(value)===Object.prototype)return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canon(value[k])).join(',')+'}';
 throw new TypeError('Unsupported JSON value');
};
const bytes=v=>new TextEncoder().encode(canon(v));
const cryptoAPI=typeof module==='object'&&module.exports?require('node:crypto').webcrypto:scope.crypto;
const hex=(v,n=64)=>typeof v==='string'&&v.length===n&&/^[0-9a-f]+$/.test(v);
async function hash(v){return [...new Uint8Array(await cryptoAPI.subtle.digest('SHA-256',bytes(v)))].map(x=>x.toString(16).padStart(2,'0')).join('');}
const seq=v=>Number.isSafeInteger(v)&&v>0;
const label=v=>typeof v==='string'&&v.length>0&&v.length<=128&&!/[\u0000-\u001f]/.test(v);
const instant=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v).toISOString()===v;
const clone=v=>JSON.parse(canon(v));
const equal=(a,b)=>canon(a)===canon(b);
const fail=(status,reason)=>({status,reason,writes:0,operational:false});
const fid=v=>[v.ledgerId,v.generation,v.sequence,v.ledgerSha,v.inventorySha,v.head,v.tree,v.schemaVersion];
const domains=['media','credentials','admin','sync','recovery'];
const fieldNames=['ledgerId','generation','sequence','ledgerSha','inventorySha','head','tree','schemaVersion'];
function ledgerShape(x){
 return !!(x&&label(x.ledgerId)&&label(x.generation)&&seq(x.sequence)&&label(x.schemaVersion)&&hex(x.head,40)&&hex(x.tree,40)&&Array.isArray(x.records)&&x.records.every(r=>r&&label(r.evidenceId)&&hex(r.sha)&&Number.isSafeInteger(r.size)&&r.size>=0)&&new Set(x.records.map(r=>r.evidenceId)).size===x.records.length&&
 (x.sequence===1?x.parent===null:x.parent&&label(x.parent.generation)&&x.parent.generation!==x.generation&&hex(x.parent.sha)));
}
async function ticketFor(ledger,inventory,issuance){
 if(!ledgerShape(ledger)||!Array.isArray(inventory)||!issuance||!label(issuance.createdBy)||!label(issuance.confirmedBy)||issuance.createdBy===issuance.confirmedBy||!instant(issuance.confirmedAt)||issuance.independentReview!=='VERIFIED_SYNTHETIC'||!label(issuance.witnessLocation)||!['LINEAR','CONFLICT'].includes(issuance.branch))throw new TypeError('Invalid generation ticket input');
 return {
  ledgerId:ledger.ledgerId,generation:ledger.generation,sequence:ledger.sequence,
  parent:clone(ledger.parent),ledgerSha:await hash(ledger),inventorySha:await hash(inventory),
  schemaVersion:ledger.schemaVersion,head:ledger.head,tree:ledger.tree,records:ledger.records.length,
  createdBy:issuance.createdBy,confirmedBy:issuance.confirmedBy,confirmedAt:issuance.confirmedAt,
  independentReview:issuance.independentReview,witnessLocation:issuance.witnessLocation,branch:issuance.branch
 };
}
function compareDomains(primary,witness){
 return domains.every(d=>label(primary?.[d])&&label(witness?.[d])&&primary[d]!==witness[d]);
}
// Test-only observation provider. In production this boundary needs real authentication,
// validated independence, and direct current reads; caller labels cannot satisfy this.
function makeSyntheticSource(profiles, policy){
 const receipts=new WeakMap(), candidates=new WeakMap();
 const registry=clone(profiles), trust=clone(policy);
 async function observe(source,ticket,request,channel='ONLINE'){
  const observed=Object.freeze({});
  if(Object.hasOwn(registry,source))receipts.set(observed,{source,ticket:clone(ticket),request,channel});
  return observed;
 }
 async function assess(input){
  try{
  const {ledger,inventory,ticket,witnesses,request,returnedRequest,primaryDomain,floor,interrupted}=cloneExceptWitnesses(input);
  if(interrupted)return fail('HOLD','確定中断');
  if(!label(request)||request!==returnedRequest)return fail('HOLD','照合要求不一致・遅着');
  if(!ledgerShape(ledger)||!Array.isArray(inventory)||!ticket)return fail('UNKNOWN','台帳・棚卸し・確定票不足');
  const rebuilt=await ticketFor(ledger,inventory,{
   createdBy:ticket.createdBy,confirmedBy:ticket.confirmedBy,confirmedAt:ticket.confirmedAt,
   independentReview:ticket.independentReview,witnessLocation:ticket.witnessLocation,branch:ticket.branch
  });
  if(!equal(ticket,rebuilt)||ticket.branch!=='LINEAR')return fail('HOLD','確定票と台帳／保存先の不一致、または分岐');
  if(!Array.isArray(witnesses)||!witnesses.length||!seq(floor)||!seq(trust.floor))return fail('UNKNOWN','最新基準または独立下限が未取得');
  if(floor!==trust.floor||!equal(primaryDomain,trust.primaryDomain))return fail('HOLD','独立照合に使用する方針の同一性を確認できない');
  const observations=witnesses.map(w=>receipts.get(w));
  if(observations.some(x=>!x))return fail('HOLD','未認証の証票入力');
  const sources=new Set(observations.map(x=>x.source));
  if(sources.size!==observations.length)return fail('HOLD','同じ取得元の二重計上');
  if(observations.some(x=>x.request!==request))return fail('HOLD','独立基準の照合要求不一致');
  if(observations.some(x=>!compareDomains(trust.primaryDomain,registry[x.source])))return fail('UNKNOWN','独立した障害領域の検証不足');
  for(const d of domains)if(new Set(observations.map(x=>registry[x.source][d])).size!==sources.size)return fail('UNKNOWN','独立基準同士の障害領域重複');
  const present=observations.filter(x=>x.channel==='ONLINE');
  if(!present.length)return fail('UNKNOWN','独立基準のオフライン・権限不足');
  if(present.some(x=>x.ticket&&(!seq(x.ticket.sequence)||!hex(x.ticket.ledgerSha)||!hex(x.ticket.inventorySha))))return fail('HOLD','独立基準の形式不正');
  if(new Set(present.map(x=>canon(x.ticket))).size>1)return fail('HOLD','独立基準が競合');
  if(!equal(present[0].ticket,ticket)||ticket.sequence<floor)return fail('HOLD','独立基準に対する世代・内容の不一致または巻き戻り');
  if(present.length!==observations.length)return fail('UNKNOWN','一部の独立基準は未観測');
  return fail('CONDITIONAL_MATCH','観測できた独立基準に一致。すべてが同時に戻る場合は検出不能');
  }catch{return fail('UNKNOWN','入力形式または暗号APIを検証できない');}
 }
 async function prepare(input){
  let capture;
  try{capture=cloneExceptWitnesses(input);}catch{return fail('UNKNOWN','入力形式を検証できない');}
  const verdict=await assess(capture);
  if(verdict.status!=='CONDITIONAL_MATCH')return verdict;
  const gate=Object.freeze({});
  candidates.set(gate,{binding:canon({request:capture.request,floor:capture.floor,primaryDomain:capture.primaryDomain,ticket:capture.ticket}),sources:capture.witnesses.map(w=>receipts.get(w).source).sort()});
  return {status:'REVIEW_ONLY',gate,writes:0,operational:false};
 }
 async function evaluate(gate,input){
  const saved=candidates.get(gate);
  if(!saved)return fail('HOLD','未発行または使用済み候補');
  candidates.delete(gate);
  let capture;
  try{capture=cloneExceptWitnesses(input);}catch{return fail('UNKNOWN','入力形式を検証できない');}
  const verdict=await assess(capture);
  if(verdict.status!=='CONDITIONAL_MATCH')return verdict;
  const sources=capture.witnesses.map(w=>receipts.get(w).source).sort();
  if(!equal(saved.sources,sources)||saved.binding!==canon({request:capture.request,floor:capture.floor,primaryDomain:capture.primaryDomain,ticket:capture.ticket}))return fail('HOLD','確認対象の世代・内容・条件が変更');
  return fail('ELIGIBLE_FOR_REVIEW','固定入力が再照合に一致。実台帳への確定は行わない');
 }
 return {observe,assess,prepare,evaluate};
}
function cloneExceptWitnesses(input){
 const {witnesses,...rest}=input;
 return {...clone(rest),witnesses:Array.isArray(witnesses)?[...witnesses]:witnesses};
}
const scenarios=Object.freeze({
 normal:'正常対照',ledger:'台帳のみ旧世代',inventory:'保存先のみ旧世代',pair:'台帳と保存先が同時に旧世代',
 ticket:'台帳・保存先・確定票も旧世代',offline:'一部基準オフライン',denied:'基準の取得権限失効',
 sync:'同期で旧世代が伝播',change:'照合後・確定直前に変更',compete:'同時更新で分岐',
 all:'全基準と独立下限も巻き戻り',sameDomain:'観測基準が同じ障害領域',duplicate:'同じ取得元を二重計上',
 unissued:'未発行の証票',late:'遅着した照合要求',interrupted:'確定中断'
});
async function fixture(name){
 if(!Object.hasOwn(scenarios,name))throw new RangeError('Unknown synthetic scenario');
 const domain=id=>Object.fromEntries(domains.map(d=>[d,id+'/'+d]));
 const primaryDomain=domain('primary');
 const source=makeSyntheticSource({w1:domain('witness-one'),w2:domain('witness-two'),shared:primaryDomain},{primaryDomain,floor:name==='all'?1:2});
 const mk=n=>({evidenceId:'SYNTH-01',sha:String(n).repeat(64),size:25});
 const l1={ledgerId:'SYNTH-LEDGER',generation:'G1',sequence:1,parent:null,schemaVersion:'demo-v1',head:'a'.repeat(40),tree:'b'.repeat(40),records:[mk(1)]};
 const l2={...l1,generation:'G2',sequence:2,parent:{generation:'G1',sha:await hash(l1)},records:[mk(2)]};
 const l3={...l2,generation:'G2b',tree:'d'.repeat(40),records:[mk(3)]};
 const i1=[mk(1)],i2=[mk(2)],i3=[mk(3)];
 const forTicket=(ledger,inventory)=>ticketFor(ledger,inventory,{createdBy:'model-writer',confirmedBy:'model-reviewer',confirmedAt:'2026-12-14T00:00:00.000Z',independentReview:'VERIFIED_SYNTHETIC',witnessLocation:'SYNTHETIC-ONLY',branch:'LINEAR'});
 const t1=await forTicket(l1,i1),t2=await forTicket(l2,i2),t3=await forTicket(l3,i3);
 const request='demo-001';
 const first=await source.observe('w1',t2,request);
 const second=await source.observe('w2',t2,request);
 const input={ledger:l2,inventory:i2,ticket:t2,witnesses:[first,second],request,returnedRequest:request,primaryDomain,floor:2,interrupted:false};
 const older={ledger:l1,inventory:i1,ticket:t1};
 if(name==='ledger')input.ledger=l1;
 if(name==='inventory')input.inventory=i1;
 if(name==='pair')Object.assign(input,{ledger:l1,inventory:i1});
 if(['ticket','sync','all'].includes(name))Object.assign(input,older);
 if(name==='offline')input.witnesses=[first,await source.observe('w2',t2,request,'OFFLINE')];
 if(name==='denied')input.witnesses=[await source.observe('w1',t2,request,'DENIED')];
 if(name==='compete')input.witnesses=[first,await source.observe('w2',t3,request)];
 if(name==='all'){
  input.witnesses=[await source.observe('w1',t1,request),await source.observe('w2',t1,request)];
  input.floor=1;
 }
 if(name==='sameDomain')input.witnesses=[await source.observe('shared',t2,request)];
 if(name==='duplicate')input.witnesses=[first,first];
 if(name==='unissued')input.witnesses=[{verified:true,ticket:t2}];
 if(name==='late')input.returnedRequest='demo-000';
 if(name==='interrupted')input.interrupted=true;
 return {source,input,changed:{...input,ledger:l3,inventory:i3,ticket:t3,witnesses:[await source.observe('w1',t3,request),await source.observe('w2',t3,request)]}};
}
async function run(name){
 const {source,input,changed}=await fixture(name);
 const prepared=await source.prepare(input);
 const result=prepared.gate?await source.evaluate(prepared.gate,name==='change'?changed:input):prepared;
 return {scenario:name,prepared:prepared.status,result,ticket:input.ticket};
}
const api=Object.freeze({hash,ticketFor,makeSyntheticSource,fixture,run,scenarios,fieldNames});
if(typeof module==='object'&&module.exports)module.exports=api;
else scope.EAM19=api;
})(typeof globalThis==='object'?globalThis:this);
