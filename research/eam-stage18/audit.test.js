'use strict';
(function(run){
 if(typeof module==='object'&&module.exports){module.exports=run;if(require.main===module)console.log(JSON.stringify(run(require('./audit.js')),null,2));}
 else globalThis.testEAM18Audit=run;
})(function run(A){
 const results=[];
 function test(name,fn){try{fn();results.push({name,ok:true});}catch(e){results.push({name,ok:false,error:e.message});}}
 const eq=(a,b)=>{if(JSON.stringify(a)!==JSON.stringify(b))throw Error('expected '+JSON.stringify(b)+' got '+JSON.stringify(a));};
 const has=(row,v)=>eq(row.statuses.includes(v),true);
 const no=(row,v)=>eq(row.statuses.includes(v),false);
 const x=k=>A.scenario(k);
 const runCase=k=>A.audit(x(k));
 const row=k=>runCase(k).rows[0];
 const h=n=>String(n).repeat(64);
 function candidate(){const input=x('listing'),c=A.audit(input).candidates[0]; return [c,{...c.snapshot,asOf:input.asOf,readback:'VERIFIED',provenance:'VERIFIED',recognitionVerified:true,stillLegacyOnly:true,independentFreshness:'VERIFIED'}];}
 test('normal, specific byte match',()=>eq(row('normal').statuses,['MATCH']));
 test('reverse scan from inventory alone',()=>{const v=x('normal');v.ledger=[];has(A.audit(v).rows[0],'MISSING_LISTING');eq(A.audit(v).candidates.length,0)});
 test('legacy only and verified candidate',()=>{has(row('listing'),'MISSING_LISTING');eq(runCase('listing').candidates[0].status,'REVIEW_ONLY')});
 test('confirmed complete accessible absence',()=>has(row('missing'),'MISSING_ORIGINAL'));
 test('limited inventory never missing',()=>{has(row('unknown'),'UNKNOWN');no(row('unknown'),'MISSING_ORIGINAL')});
 test('offline never missing',()=>{has(row('offline'),'OFFLINE');no(row('offline'),'MISSING_ORIGINAL')});
 test('denied never missing',()=>{has(row('denied'),'DENIED');no(row('denied'),'MISSING_ORIGINAL')});
 test('unknown receipt coverage not receipt loss',()=>{const v=x('receipt');v.receiptsComplete=false;has(A.audit(v).rows[0],'UNKNOWN');no(A.audit(v).rows[0],'MISSING_RECEIPT')});
 test('confirmed receipt missing',()=>has(row('receipt'),'MISSING_RECEIPT'));
 test('conflict both content and generation',()=>['CONTENT','CONFLICT','GENERATION'].forEach(v=>has(row('conflict'),v)));
 test('conflict evidence observations are separate and content is not reconciled',()=>{const a=row('conflict');eq(a.observations.map(x=>[x.source,x.sha]),[['primary',h(1)],['inventory',h(4)],['receipt',h(1)]]);eq(a.observations[0].generation,'G1')});
 test('duplicate records not normal',()=>{has(row('duplicate'),'DUPLICATE');no(row('duplicate'),'MATCH')});
 test('distinct provenance survives hash equality',()=>{const r=runCase('sameHash').rows;eq(r.length,2);eq(r[0].identity===r[1].identity,false)});
 test('identical locations, distinct provenance refused',()=>{const v=x('sameHash');v.inventory[1].key=v.inventory[0].key;v.ledger[1].key=v.inventory[0].key;v.receipts[1].key=v.inventory[0].key;for(const r of A.audit(v).rows)has(r,'CONFLICT')});
 test('identity attempts are distinct',()=>{const v=x('normal');for(const key of ['ledger','inventory','receipts'])v[key].push({...v[key][0],attempt:'2',key:'attempt-2.zip'});eq(A.audit(v).rowCount,2)});
 test('classification outside recognition and unknown retention',()=>{has(row('classified'),'CLASSIFICATION');has(row('classified'),'DEADLINE')});
 test('expired retention distinct from missing',()=>{const v=x('normal');v.asOf=v.receipts[0].retainUntil;has(A.audit(v).rows[0],'EXPIRED');no(A.audit(v).rows[0],'MISSING_ORIGINAL')});
 test('unverified reported bytes cannot be match',()=>{const v=x('normal');v.inventory[0].readback='UNKNOWN';has(A.audit(v).rows[0],'UNKNOWN');no(A.audit(v).rows[0],'MATCH')});
 test('malformed inventory cannot be treated as complete',()=>{const v=x('missing');v.inventory=[{}];const a=A.audit(v);eq(a.invalid.length,1);no(a.rows[0],'MISSING_ORIGINAL')});
 test('ambiguous store observation never missing',()=>{const v=x('missing');v.stores.push({...v.stores[0]});has(A.audit(v).rows[0],'UNKNOWN');no(A.audit(v).rows[0],'MISSING_ORIGINAL')});
 test('conflicting remote copy blocks candidate',()=>{const v=x('listing');v.stores.push({...v.stores[0],id:'second'});v.inventory.push({...v.inventory[0],store:'second',sha:h(5)});const a=A.audit(v);eq(a.candidates.length,0);a.rows.forEach(r=>has(r,'CONFLICT'))});
 test('same identity listed elsewhere is only a copy-location listing candidate',()=>{const v=x('listing');v.stores.push({...v.stores[0],id:'second'});for(const key of ['ledger','inventory','receipts'])v[key].push({...v[key][0],store:'second',...(key==='ledger'?{section:'primary'}:{})});const a=A.audit(v);eq(a.candidates.length,1);eq(a.candidates[0].kind,'COPY_LISTING');eq(a.rows[0].sameIdentityPrimaryAtOtherLocus,true)});
 test('matching independently observed remote copies',()=>{const v=x('normal');v.stores.push({...v.stores[0],id:'second'});for(const key of ['ledger','inventory','receipts'])v[key].push({...v[key][0],store:'second'});const a=A.audit(v);eq(a.rows.map(r=>r.crossStoreBytes),['MATCH','MATCH'])});
 test('no mutation / adding counterpart is hypothetical only',()=>{const v=x('listing'),b=JSON.stringify(v);const a=A.audit(v);eq(JSON.stringify(v),b);const post={...v,ledger:[...v.ledger,{...v.ledger[0],section:'primary'}]};eq(A.audit(post).rows[0].statuses,['MATCH']);eq(a.rows[0].statuses,['MISSING_LISTING']);eq(JSON.stringify(v),b)});
 test('candidate identical readback remains review-only',()=>{const [c,r]=candidate();eq(A.checkCandidate(c,r),{status:'ELIGIBLE_FOR_OWNER_REVIEW',writes:0})});
 test('changed current content holds',()=>{const [c,r]=candidate();eq(A.checkCandidate(c,{...r,evidenceSha:h(9)}).status,'HOLD')});
 test('old collection was already applied holds',()=>{const [c,r]=candidate();eq(A.checkCandidate(c,{...r,stillLegacyOnly:false}).status,'HOLD')});
 test('mutated observation ticket cannot be repaired by changing asserted current',()=>{const [c,r]=candidate();c.snapshot.location='elsewhere';eq(A.checkCandidate(c,{...r,location:'elsewhere'}).status,'HOLD')});
 test('cloned/fabricated serialized ticket must be reissued',()=>{const [c,r]=candidate();eq(A.checkCandidate(JSON.parse(JSON.stringify(c)),r).status,'HOLD')});
 test('freshness not asserted holds despite same candidate',()=>{const [c,r]=candidate();eq(A.checkCandidate(c,{...r,independentFreshness:'UNKNOWN'}).status,'HOLD')});
 const dom=(group,basis='VERIFIED')=>Object.fromEntries(A.axes.map(k=>[k,{group,basis}]));
 test('shared account across services is shared risk',()=>{const l=dom('a'),r=dom('b');r.account=l.account;const o=A.compareDomains(l,r);eq(o.status,'SHARED_RISK');eq(o.independenceProven,false)});
 test('different services plus other claimed distinctions not proof',()=>{const o=A.compareDomains(dom('a'),dom('b'));eq(o.status,'INDEPENDENCE_UNPROVEN');eq(o.rows.length,12)});
 test('unknown and inferred axis do not count verified',()=>{const o=A.compareDomains(dom('x','INFERRED'),dom('x'));eq(o.rows.every(x=>x.status==='UNKNOWN'),true)});
 function fresh(){const l={generation:'G2',sha:h(2),parentSha:h(1),sequence:2};return {ledger:l,receipt:{...l},verification:{...l},anchors:[{...l,authority:'mock-trust-root',authentication:'VERIFIED',currentReadback:'VERIFIED'}],policy:{trustedAuthority:'mock-trust-root',independentBoundaryVerified:true,minimumSequence:2},expectedRequest:'intent-2',observedRequest:'intent-2',readbackSha:l.sha};}
 const old={generation:'G1',sha:h(1),parentSha:null,sequence:1};
 test('fresh baseline is conditional and never authorizes finalizing',()=>{const f=A.assessFreshness(fresh());eq(f.status,'CONDITIONAL_MATCH');eq(f.finalizationAllowed,false)});
 for(const [name,keys] of [['ledger only',['ledger']],['ledger+receipt',['ledger','receipt']],['ledger+verification',['ledger','verification']],['ledger and both side records',['ledger','receipt','verification']]])
  test('rollback: '+name,()=>{const f=fresh();for(const key of keys)f[key]=old;f.readbackSha=old.sha;eq(A.assessFreshness(f).status,'HOLD')});
 test('missing anchor is unknown, not fault-free',()=>{const f=fresh();f.anchors=[];eq(A.assessFreshness(f).status,'UNKNOWN')});
 test('conflicting independent anchor rejects',()=>{const f=fresh();f.anchors.push({...f.anchors[0],sha:h(9)});eq(A.assessFreshness(f).status,'HOLD')});
 test('modified invalid anchor rejects',()=>{const f=fresh();f.anchors[0].authentication='UNKNOWN';eq(A.assessFreshness(f).status,'HOLD')});
 test('wrong authority rejects',()=>{const f=fresh();f.anchors[0].authority='imposter';eq(A.assessFreshness(f).status,'HOLD')});
 test('changed readback digest rejects',()=>{const f=fresh();f.readbackSha=h(8);eq(A.assessFreshness(f).status,'HOLD')});
 test('stale asynchronous request rejects',()=>{const f=fresh();f.observedRequest='intent-1';eq(A.assessFreshness(f).status,'HOLD')});
 test('interruption stops',()=>{const f=fresh();f.interrupted=true;eq(A.assessFreshness(f).status,'HOLD')});
 test('same rollback including latest anchor with external floor left intact',()=>{const f=fresh();for(const k of ['ledger','receipt','verification'])f[k]=old;f.anchors=[{...f.anchors[0],...old}];f.readbackSha=old.sha;eq(A.assessFreshness(f).status,'HOLD')});
 test('expected impossibility: all witnesses AND external floor rollback',()=>{const f=fresh();for(const k of ['ledger','receipt','verification'])f[k]=old;f.anchors=[{...f.anchors[0],...old}];f.readbackSha=old.sha;f.policy.minimumSequence=1;eq(A.assessFreshness(f).status,'CONDITIONAL_MATCH');eq(A.assessFreshness(f).finalizationAllowed,false)});
 const fails=results.filter(x=>!x.ok);
 return {passed:results.length-fails.length,failed:fails.length,results};
});
