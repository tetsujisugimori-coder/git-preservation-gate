'use strict';
// Independently derived acceptance controls, runnable against CommonJS audit module.
function verify(api) {
 const result=[], H=n=>String(n).repeat(64), fc=n=>api.scenario(n);
 const check=(name, pass)=>result.push({name,pass:!!pass});
 const has=(r,...t)=>t.every(x=>r.statuses.includes(x));
 const row=n=>api.audit(fc(n)).rows[0];
 for(const [n,p,absent] of [
 ['normal',['MATCH'],['MISSING_ORIGINAL','UNKNOWN']],['listing',['MISSING_LISTING'],['MISSING_ORIGINAL']],
 ['missing',['MISSING_ORIGINAL'],['OFFLINE','DENIED']],['receipt',['MISSING_RECEIPT','DEADLINE'],['MISSING_ORIGINAL']],
 ['offline',['OFFLINE'],['MISSING_ORIGINAL','MATCH']],['denied',['DENIED'],['MISSING_ORIGINAL','MATCH']],
 ['unknown',['UNKNOWN'],['MISSING_ORIGINAL','MATCH']],['conflict',['CONTENT','GENERATION','CONFLICT'],['MATCH']],
 ['duplicate',['DUPLICATE','CONFLICT'],['MATCH']],['classified',['CLASSIFICATION','DEADLINE'],['MATCH']]])
  check('labels/'+n,has(row(n),...p)&&absent.every(t=>!has(row(n),t)));
 const changed=(n,mutation,ok)=>{
  const x=fc('normal');mutation(x);const before=JSON.stringify(x);const out=api.audit(x);
  check(n,before===JSON.stringify(x)&&ok(out));
 };
 changed('reverse inventory scan',x=>{x.ledger=[];x.receipts=[]},r=>has(r.rows[0],'MISSING_LISTING','MISSING_RECEIPT')&&!has(r.rows[0],'MISSING_ORIGINAL')&&!r.candidates.length);
 changed('same hash / different attempt',x=>{for(const k of ['ledger','inventory','receipts']) x[k].push({...x[k][0],attempt:'2',key:'other.zip'})},r=>r.rows.length===2&&r.rows.every(z=>has(z,'MATCH')));
 changed('attempt collision at same locus',x=>{x.inventory[0].attempt='2'},r=>r.rows.length===2&&r.rows.every(z=>has(z,'CONFLICT'))&&!r.candidates.length);
 changed('invalid inventory cannot prove missing',x=>{x.inventory=[{repo:'example/project',attempt:null}]},r=>r.invalid.length===1&&has(r.rows[0],'UNKNOWN')&&!has(r.rows[0],'MISSING_ORIGINAL'));
 changed('partial receipt coverage',x=>{x.receipts=[];x.receiptsComplete=false},r=>has(r.rows[0],'UNKNOWN')&&!has(r.rows[0],'MISSING_RECEIPT'));
 changed('same store contradictory census',x=>{x.stores.push({...x.stores[0],state:'DENIED'});x.inventory=[]},r=>has(r.rows[0],'UNKNOWN')&&!has(r.rows[0],'MISSING_ORIGINAL')&&!has(r.rows[0],'MATCH'));
 changed('metadata is not observed bytes',x=>{x.inventory[0].readback='UNVERIFIED'},r=>has(r.rows[0],'UNKNOWN')&&!has(r.rows[0],'MATCH')&&!r.rows[0].positiveByteReadback);
 changed('hold cannot extend expired retention',x=>{x.ledger[0].retainUntil=x.receipts[0].retainUntil=x.asOf},r=>has(r.rows[0],'EXPIRED')&&!has(r.rows[0],'MATCH'));
 const addMirror=(x,override={})=>{
  const store='mirror',key='same.zip';x.stores.push({...x.stores[0],id:store});
  for(const k of ['ledger','receipts','inventory'])x[k].push({...x[k][0],store,key,...(override[k]??{})});
 };
 changed('equal bytes in two stores',x=>addMirror(x),r=>r.rows.length===2&&r.rows.every(z=>z.crossStoreBytes==='MATCH'&&has(z,'MATCH')));
 changed('mirrors disagree in bytes',x=>addMirror(x,{inventory:{sha:H(7)}}),r=>r.rows.every(z=>z.crossStoreBytes==='CONFLICT'&&has(z,'CONTENT','CONFLICT')));
 const cd=()=>api.audit(fc('listing')).candidates[0];
 const now=c=>({...c.snapshot,asOf:fc('normal').asOf,readback:'VERIFIED',provenance:'VERIFIED',recognitionVerified:true,stillLegacyOnly:true,independentFreshness:'VERIFIED'});
 for(const [n,expected,op] of [
 ['only ready for owner review','ELIGIBLE_FOR_OWNER_REVIEW',c=>[c,now(c)]],
 ['tampered','HOLD',c=>{c.snapshot.evidenceSha=H(7);return [c,now(c)]}],
 ['fabricated clone','HOLD',c=>[JSON.parse(JSON.stringify(c)),now(c)]],
 ['bytes changed','HOLD',c=>[c,{...now(c),evidenceSha:H(7)}]],
 ['no latest proof','HOLD',c=>[c,{...now(c),independentFreshness:'UNKNOWN'}]],
 ['expired at readback','HOLD',c=>[c,{...now(c),asOf:'2028-01-01T00:00:00.000Z'}]]
 ]){const r=api.checkCandidate(...op(cd()));check('candidate/'+n,r.status===expected&&r.writes===0)}
 const state={generation:'G2',sequence:2,sha:H(2),parentSha:H(1)},old={generation:'G1',sequence:1,sha:H(1),parentSha:null};
 const fresh=()=>({ledger:{...state},receipt:{...state},verification:{...state},readbackSha:state.sha,
 anchors:[{...state,authority:'separate-test',authentication:'VERIFIED',currentReadback:'VERIFIED'}],
 policy:{trustedAuthority:'separate-test',independentBoundaryVerified:true,minimumSequence:2},expectedRequest:'req-2',observedRequest:'req-2'});
 for(const [n,expected,op] of [
 ['match','CONDITIONAL_MATCH',()=>{}],['readback differs','HOLD',s=>{s.readbackSha=H(3)}],
 ['one record stale','HOLD',s=>{s.receipt.generation='G1'}],
 ['joint rollback','HOLD',s=>{for(const k of ['ledger','receipt','verification'])Object.assign(s[k],old);s.readbackSha=old.sha}],
 ['rolled witness with external floor','HOLD',s=>{for(const k of ['ledger','receipt','verification'])Object.assign(s[k],old);Object.assign(s.anchors[0],old);s.readbackSha=old.sha}],
 ['authentication unknown','HOLD',s=>{s.anchors[0].authentication='UNKNOWN'}],
 ['unavailable','UNKNOWN',s=>{s.anchors=[]}],['two anchors','HOLD',s=>{s.anchors.push({...s.anchors[0],sha:H(8)})}],
 ['noncurrent response','HOLD',s=>{s.observedRequest='req-1'}],['interruption','HOLD',s=>{s.interrupted=true}]
 ]){const s=fresh();op(s);const r=api.assessFreshness(s);check('freshness/'+n,r.status===expected&&!r.finalizationAllowed)}
 const l={service:{basis:'VERIFIED',group:'A'},admin:{basis:'VERIFIED',group:'OWNER'},recovery:{basis:'VERIFIED',group:'R'}};
 const r=api.compareDomains(l,{...l,service:{basis:'VERIFIED',group:'B'}});
 check('two services share recovery and admin',r.status==='SHARED_RISK'&&!r.independenceProven&&r.rows.find(z=>z.axis==='service').status==='DISTINCT_DECLARED');
 const i=Object.fromEntries(api.axes.map(k=>[k,{basis:'INFERRED',group:k}]));
 const p=api.compareDomains(i,i);check('inference is not independence',!p.independenceProven&&p.rows.every(z=>z.status==='UNKNOWN'));
 const edge=fc('listing');addMirror(edge,{ledger:{section:'primary'}});const m=api.audit(edge);
 check('evidence already present in primary at another site',m.rows.some(z=>has(z,'MISSING_LISTING'))&&m.rows.some(z=>has(z,'MATCH'))&&(m.candidates.length===0||m.candidates.every(c=>c.kind==='COPY_LISTING'||c.reason.includes('別の保存先'))));
 return result;
}
if(typeof module!=='undefined')module.exports=verify;
