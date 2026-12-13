'use strict';
(function(scope){
const hex=/^[a-f0-9]{64}$/;
const str=v=>typeof v==='string'&&v.length>0&&v.length<=512&&!/[\u0000-\u001f]/.test(v);
const hash=v=>typeof v==='string'&&hex.test(v);
const bytes=v=>Number.isSafeInteger(v)&&v>=0;
const date=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(v)&&(()=>{const t=Date.parse(v);return Number.isFinite(t)&&new Date(t).toISOString()===v})();
const validId=v=>str(v.repo)&&/^[A-Za-z0-9._-]+\/[A-Za-z0-9._-]+$/.test(v.repo)&&[v.run,v.attempt,v.objectId].every(x=>typeof x==='string'&&/^[1-9]\d{0,31}$/.test(x))&&['artifact','run-log','job-log'].includes(v.kind);
const id=v=>JSON.stringify([v.repo.toLowerCase(),v.run,v.attempt,v.kind,v.objectId]);
const locus=v=>JSON.stringify([v.store,v.key]);
const statuses=Object.freeze({MATCH:'一致',MISSING_LISTING:'掲載漏れ',MISSING_ORIGINAL:'原物欠損',MISSING_RECEIPT:'受領票欠損',DUPLICATE:'重複候補',CONTENT:'内容不一致',GENERATION:'世代不一致',CLASSIFICATION:'分類不整合',DEADLINE:'期限不明',OFFLINE:'保存先オフライン',DENIED:'取得権限不足',UNKNOWN:'UNKNOWN',EXPIRED:'保持期限到達',CONFLICT:'競合候補'});
const labels=Object.freeze({normal:'正常一致',listing:'旧コピー欄のみ（掲載漏れ）',missing:'原物欠損',receipt:'受領票欠損',conflict:'内容・世代の競合',offline:'保存先オフライン',denied:'取得権限不足',duplicate:'同じ所在への重複登録',sameHash:'異なる来歴でSHA-256が同じ',unknown:'棚卸し不完全',classified:'分類と期限の不整合',drift:'受領票欠損と取得権限不足'});
const issuedCandidates=new WeakMap();
const stateTags=['ONLINE','OFFLINE','DENIED','UNKNOWN'];
const ADIM=Object.freeze(['physical','device','service','account','credential','admin','delete','sync','recovery','network','operator','common']);
function index(arr,make){
 const out=new Map();
 for(const x of arr){ const k=make(x);if(!out.has(k))out.set(k,[]);out.get(k).push(x); }
 return out;
}
function audit(input){
 if(!input||!['ledger','inventory','receipts','stores'].every(k=>Array.isArray(input[k])))throw TypeError('監査入力が不正');
 const {ledger,inventory,receipts,stores}=input;
 const issue=[];
 const base=x=>x&&typeof x==='object'&&validId(x)&&str(x.store)&&str(x.key);
 const vals=(a,test,label)=>a.filter((x,i)=>{if(test(x))return true;issue.push({label,index:i,status:'UNKNOWN'});return false;});
 const L=vals(ledger,x=>base(x)&&['primary','legacy'].includes(x.section),'ledger');
 const I=vals(inventory,base,'inventory');
 const R=vals(receipts,base,'receipts');
 const S=index(vals(stores,x=>x&&str(x.id)&&stateTags.includes(x.state),'stores'),x=>x.id);
 const LI=index(L,id),II=index(I,id),RI=index(R,id), byLocus=index([...L,...I,...R],locus);
 const allIds=new Set([...LI.keys(),...II.keys(),...RI.keys()]);
 const rows=[],candidates=[];
 const problems=(a,b)=>hash(a.sha)&&hash(b.sha)&&bytes(a.size)&&bytes(b.size)&&(a.sha!==b.sha||a.size!==b.size);
 for(const identity of allIds){
  const l=LI.get(identity)||[],i=II.get(identity)||[],r=RI.get(identity)||[];
  const touched=new Set([...l,...i,...r].map(locus));
  const identityRows=[];
  for(const where of touched){
   const ll=l.filter(x=>locus(x)===where),ii=i.filter(x=>locus(x)===where),rr=r.filter(x=>locus(x)===where);
   const p=ll.filter(x=>x.section==='primary'),old=ll.filter(x=>x.section==='legacy');
   const first=ll[0]||ii[0]||rr[0];
   const st=S.get(first.store)||[];
   const scope=st.length===1?st[0]:null;
   const items=[...ll,...ii,...rr];
   const out=new Set();
   const tag=k=>out.add(k);
   if(issue.length||!scope||scope.state==='UNKNOWN')tag('UNKNOWN');
   if(scope?.state==='OFFLINE')tag('OFFLINE');
   if(scope?.state==='DENIED')tag('DENIED');
   if((byLocus.get(where)||[]).some(x=>id(x)!==identity)){tag('DUPLICATE');tag('CONFLICT');}
   if(p.length>1||old.length>1||ii.length>1||rr.length>1){tag('DUPLICATE');tag('CONFLICT');}
   const validated=ii.length===1&&ii[0].readback==='VERIFIED'&&hash(ii[0].sha)&&bytes(ii[0].size)&&scope?.state==='ONLINE';
   if(ii.length&&!validated&&scope?.state==='ONLINE')tag('UNKNOWN');
   if(!p.length&&(old.length||ii.length||rr.length))tag('MISSING_LISTING');
   if(!ii.length){
    if(scope?.state==='ONLINE'&&scope.inventoryComplete===true&&!issue.some(z=>z.label==='inventory'))tag('MISSING_ORIGINAL');
    else if(scope?.state==='ONLINE')tag('UNKNOWN');
   }
   if(!rr.length){if(input.receiptsComplete===true&&!issue.some(z=>z.label==='receipts'))tag('MISSING_RECEIPT');else tag('UNKNOWN');}
   if(items.some(x=>!hash(x.sha)||!bytes(x.size)))tag('UNKNOWN');
   if(items.some((x,k)=>items.slice(k+1).some(y=>problems(x,y)))){tag('CONTENT');tag('CONFLICT');}
   if(!str(input.generation)||!hash(input.ledgerSha))tag('UNKNOWN');
   if(ll.some(x=>!str(x.generation)))tag('UNKNOWN');
   if(str(input.generation)&&ll.some(x=>str(x.generation)&&x.generation!==input.generation))tag('GENERATION');
   if(rr.length&&rr.some(x=>!hash(x.receiptSha)||x.provenance!=='VERIFIED'))tag('UNKNOWN');
   const classified=scope?.recognitionVerified===true&&Array.isArray(scope.classes)&&scope.classes.every(str)&&scope.classes.length>0;
   if(!classified||items.some(x=>!str(x.classification)))tag('UNKNOWN');
   if((classified&&items.some(x=>str(x.classification)&&!scope.classes.includes(x.classification)))||new Set(items.map(x=>x.classification).filter(str)).size>1)tag('CLASSIFICATION');
   if(!date(input.asOf))tag('UNKNOWN');
   if(!rr.length||rr.some(x=>!date(x.retainUntil)))tag('DEADLINE');
   else if(date(input.asOf)&&rr.some(x=>x.retainUntil<=input.asOf))tag('EXPIRED');
   if(rr.length&&ll.some(x=>!date(x.retainUntil)||!rr.every(y=>y.retainUntil===x.retainUntil)))tag('DEADLINE');
   const row={identity,location:where,primary:p.length,legacy:old.length,inventory:ii.length,receipts:rr.length,statuses:[...out],positiveByteReadback:!!validated};
   if(!out.size&&validated&&p.length===1&&rr.length===1)row.statuses.push('MATCH');
   if(!row.statuses.length)row.statuses.push('UNKNOWN');
   // Evidence remains untouched; review output retains separate normalized observations.
   // In real-data mode the caller must keep report, identity, and location private.
   const describe=(source,collection)=>collection.map((x,n)=>({
    source,occurrence:n+1,sha:hash(x.sha)?x.sha:null,size:bytes(x.size)?x.size:null,
    generation:str(x.generation)?x.generation:null,
    receiptSha:source==='receipt'&&hash(x.receiptSha)?x.receiptSha:null,
    readback:source==='inventory'?(x.readback==='VERIFIED'?'VERIFIED':'UNKNOWN'):null
   }));
   row.observations=[...describe('primary',p),...describe('legacy',old),...describe('inventory',ii),...describe('receipt',rr)];
   row.sameIdentityPrimaryAtOtherLocus=l.some(x=>x.section==='primary'&&locus(x)!==where);
   const realCandidacy=row.statuses.length===1&&row.statuses[0]==='MISSING_LISTING'&&validated&&rr.length===1&&old.length===1;
   const ready=realCandidacy?{identity,location:where,generation:input.generation,ledgerSha:input.ledgerSha,evidenceSha:ii[0].sha,evidenceSize:ii[0].size,receiptSha:rr[0].receiptSha,retainUntil:rr[0].retainUntil,classification:rr[0].classification}:null;
   identityRows.push({row,ready,items,ii});
  }
  const crossConflict=identityRows.some(({items},k)=>items.some(x=>identityRows.slice(k+1).some(y=>y.items.some(other=>problems(x,other)))));
  const verifiedCopies=identityRows.filter(x=>x.row.positiveByteReadback);
  const crossMatch=!crossConflict&&new Set(verifiedCopies.map(x=>x.ii[0].store)).size>1&&verifiedCopies.every(x=>!problems(x.ii[0],verifiedCopies[0].ii[0]));
  for(const {row,ready} of identityRows){
   if(crossConflict){row.statuses=[...new Set([...row.statuses.filter(x=>x!=='MATCH'),'CONTENT','CONFLICT'])];}
   row.crossStoreBytes=crossConflict?'CONFLICT':crossMatch?'MATCH':'NOT_CONFIRMED';
   rows.push(row);
   if(ready&&!crossConflict){
    const candidate={status:'REVIEW_ONLY',kind:row.sameIdentityPrimaryAtOtherLocus?'COPY_LISTING':'IDENTITY_LISTING',snapshot:{...ready},reason:row.sameIdentityPrimaryAtOtherLocus?'この所在の旧コピー欄・原物・受領票が合致し、同じ来歴の主一覧は別の所在に存在する。コピー所在の記載候補。正本へ自動反映しない。':'旧コピー欄・原物・受領票が合致し、同じ来歴の主一覧が確認範囲にない。正本へ自動反映しない。'};
    issuedCandidates.set(candidate,Object.freeze({snapshot:Object.freeze({...ready}),kind:candidate.kind}));
    candidates.push(candidate);
   }
  }
 }
 return {mode:'READ_ONLY',rowCount:rows.length,rows,candidates,invalid:issue,coverage:[...S].map(([k,a])=>({store:k,state:a.length===1?a[0].state:'UNKNOWN',inventoryComplete:a.length===1&&a[0].state==='ONLINE'&&a[0].inventoryComplete===true&&!issue.some(z=>z.label==='inventory')}))};
}
const fields=Object.freeze(['identity','location','generation','ledgerSha','evidenceSha','evidenceSize','receiptSha','retainUntil','classification']);
function checkCandidate(candidate,current){
 const issued=issuedCandidates.get(candidate);
 const snap=issued?.snapshot;
 if(!snap||candidate.kind!==issued.kind||!candidate.snapshot||fields.some(k=>candidate.snapshot[k]!==snap[k]))return {status:'HOLD',reason:'未発行・内容変更済みの候補。固定入力から再生成が必要。',writes:0};
 const valid=v=>v&&str(v.identity)&&str(v.location)&&str(v.generation)&&hash(v.ledgerSha)&&hash(v.evidenceSha)&&bytes(v.evidenceSize)&&hash(v.receiptSha)&&date(v.retainUntil)&&str(v.classification);
 if(candidate?.status!=='REVIEW_ONLY'||!valid(snap)||!valid(current)||current.readback!=='VERIFIED'||current.provenance!=='VERIFIED'||current.recognitionVerified!==true||current.stillLegacyOnly!==true||!date(current.asOf)||current.retainUntil<=current.asOf||current.independentFreshness!=='VERIFIED')return {status:'HOLD',reason:'確定条件の再確認不足',writes:0};
 const different=fields.filter(k=>snap[k]!==current[k]);
 if(different.length)return {status:'HOLD',reason:'照合後変更',different,writes:0};
 return {status:'ELIGIBLE_FOR_OWNER_REVIEW',writes:0};
}
function compareDomains(left,right){
 const rows=ADIM.map(axis=>{
   const l=left?.[axis],r=right?.[axis];
   const recognized=x=>x&&['VERIFIED','INFERRED','UNKNOWN'].includes(x.basis)&&str(x.group);
   const comparable=recognized(l)&&recognized(r)&&l.basis==='VERIFIED'&&r.basis==='VERIFIED';
   return {axis,status:!comparable?'UNKNOWN':l.group===r.group?'SHARED':'DISTINCT_DECLARED'};
 });
 // No comparison of fields proves end-to-end independence; common-cause analysis is separate.
 const status=rows.some(r=>r.status==='SHARED')?'SHARED_RISK':'INDEPENDENCE_UNPROVEN';
 return {status,rows,independenceProven:false};
}
function assessFreshness({ledger,receipt,verification,anchors,policy,expectedRequest,observedRequest,readbackSha,interrupted=false}={}){
 const stop=(status,reason)=>({status,reason,finalizationAllowed:false});
 if(interrupted)return stop('HOLD','確定途中の中断');
 if(!str(expectedRequest)||expectedRequest!==observedRequest)return stop('HOLD','照合要求不一致・遅着');
 const good=v=>v&&str(v.generation)&&hash(v.sha)&&Number.isSafeInteger(v.sequence)&&v.sequence>0&&(v.sequence===1?v.parentSha===null:hash(v.parentSha));
 const key=v=>JSON.stringify([v.generation,v.sha,v.sequence,v.parentSha]);
 if(!good(ledger)||!good(receipt)||!good(verification)||!hash(readbackSha))return stop('UNKNOWN','台帳・受領票・照合履歴・読戻しの不足');
 if(ledger.sha!==readbackSha)return stop('HOLD','照合後に台帳が変更');
 if(key(ledger)!==key(receipt)||key(ledger)!==key(verification))return stop('HOLD','台帳と関連記録の世代が不一致');
 if(!Array.isArray(anchors)||!anchors.length||!str(policy?.trustedAuthority)||policy.independentBoundaryVerified!==true||!Number.isSafeInteger(policy.minimumSequence)||policy.minimumSequence<1)return stop('UNKNOWN','独立最新基準の根拠不足');
 if(anchors.some(a=>!good(a)||a.authority!==policy.trustedAuthority||a.authentication!=='VERIFIED'||a.currentReadback!=='VERIFIED'))return stop('HOLD','未検証・改変・誤った最新基準');
 if(new Set(anchors.map(key)).size!==1)return stop('HOLD','最新基準の競合');
 const a=anchors[0];
 if(a.sequence<policy.minimumSequence||key(a)!==key(ledger))return stop('HOLD','独立基準が古い、または世代・内容に不一致');
 return stop('CONDITIONAL_MATCH','与えられた基準に一致。全基準同時巻き戻り・入力の真正性はここでは保証しない');
}
const H=n=>String(n).repeat(64);
function scenario(name){
 if(!Object.hasOwn(labels,name))throw RangeError('合成条件なし');
 const item={repo:'example/project',run:'101',attempt:'1',kind:'artifact',objectId:'202',store:'mock-store-a',key:'mock-artifact.zip',sha:H(1),size:120,classification:'GENERAL_CI'};
 const retainUntil='2027-12-31T00:00:00.000Z';
 const x={asOf:'2026-12-13T12:00:00.000Z',generation:'G2',ledgerSha:H(2),ledger:[{...item,section:'primary',generation:'G2',retainUntil}],inventory:[{...item,readback:'VERIFIED'}],receipts:[{...item,retainUntil,receiptSha:H(3),provenance:'VERIFIED'}],stores:[{id:item.store,state:'ONLINE',inventoryComplete:true,recognitionVerified:true,classes:['GENERAL_CI']}],receiptsComplete:true};
 if(name==='listing')x.ledger[0].section='legacy';
 if(['missing','offline','denied','unknown','drift'].includes(name))x.inventory=[];
 if(['receipt','drift'].includes(name))x.receipts=[];
 if(name==='offline')x.stores[0].state='OFFLINE';
 if(['denied','drift'].includes(name))x.stores[0].state='DENIED';
 if(name==='unknown')x.stores[0].inventoryComplete=false;
 if(name==='classified'){x.receipts[0].classification='UNKNOWN_CLASS';delete x.receipts[0].retainUntil;}
 if(name==='duplicate')x.ledger.push({...x.ledger[0]});
 if(name==='conflict'){x.inventory[0].sha=H(4);x.ledger[0].generation='G1';}
 if(name==='sameHash'){
  for(const key of ['ledger','inventory','receipts'])x[key].push({...x[key][0],run:'102',objectId:'203',key:'another-artifact.zip'});
 }
 return x;
}
const api=Object.freeze({audit,compareDomains,assessFreshness,checkCandidate,scenario,scenarios:labels,statusLabels:statuses,axes:ADIM});
if(typeof module==='object'&&module.exports)module.exports=api;
else scope.EAM18Audit=api;
})(typeof globalThis==='object'?globalThis:this);
