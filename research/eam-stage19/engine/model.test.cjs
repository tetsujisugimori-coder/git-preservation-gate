const {test}=require('node:test'),assert=require('node:assert/strict');
const m=require('./model.js'),a=require('../../eam-stage18/audit.js');
const expected={normal:'ELIGIBLE_FOR_REVIEW',ledger:'HOLD',inventory:'HOLD',pair:'HOLD',ticket:'HOLD',offline:'UNKNOWN',denied:'UNKNOWN',sync:'HOLD',change:'HOLD',compete:'HOLD',all:'ELIGIBLE_FOR_REVIEW',sameDomain:'UNKNOWN',duplicate:'HOLD',unissued:'HOLD',late:'HOLD',interrupted:'HOLD'};
for(const [s,status] of Object.entries(expected))test(s,async()=>{
 const r=await m.run(s);assert.equal(r.result.status,status);assert.equal(r.result.writes,0);assert.equal(r.result.operational,false);
});
test('unissued/cloned/consumed review token stops',async()=>{
 const {source,input}=await m.fixture('normal'),p=await source.prepare(input);
 assert.equal((await source.evaluate({...p.gate},input)).status,'HOLD');
 assert.equal((await source.evaluate(p.gate,input)).status,'ELIGIBLE_FOR_REVIEW');
 assert.equal((await source.evaluate(p.gate,input)).status,'HOLD');
});
test('request target and ticket-bound contents unchanged',async()=>{
 const {source,input}=await m.fixture('normal'),p=await source.prepare(input);
 assert.equal((await source.evaluate(p.gate,{...input,ledger:{...input.ledger,head:'f'.repeat(40)}})).status,'HOLD');
 assert.equal((await source.assess({...input,floor:3})).status,'HOLD');
 assert.equal((await source.assess({...input,floor:undefined})).status,'UNKNOWN');
 assert.equal((await source.assess({...input,ticket:{...input.ticket,parent:{...input.ticket.parent,sha:'f'.repeat(64)}}})).status,'HOLD');
});
test('valid snapshot does not mutate caller inputs',async()=>{
 const {source,input}=await m.fixture('normal'),original=JSON.stringify(input);
 const p=await source.prepare(input);await source.evaluate(p.gate,input);
 assert.equal(JSON.stringify(input),original);
});
test('same generation, different bytes fail with observed witness',async()=>{
 const {source,input}=await m.fixture('normal');
 const altered={...input.ledger,records:[{...input.ledger.records[0],sha:'f'.repeat(64)}]};
 assert.equal((await source.assess({...input,ledger:altered})).status,'HOLD');
});
for(const s of ['normal','listing','missing','denied','offline','unknown','conflict','sameHash'])test('bidirectional '+s,()=>{
 const x=a.audit(a.scenario(s)), all=x.rows.flatMap(r=>r.statuses);
 if(['denied','offline','unknown'].includes(s))assert.ok(!all.includes('MISSING_ORIGINAL'));
 if(s==='sameHash')assert.equal(x.rows.length,2);
 if(s==='listing')assert.equal(x.candidates.length,1);
 assert.ok(all.includes({normal:'MATCH',listing:'MISSING_LISTING',missing:'MISSING_ORIGINAL',denied:'DENIED',offline:'OFFLINE',unknown:'UNKNOWN',conflict:'CONFLICT',sameHash:'MATCH'}[s]));
});
test('changing caller primary labels cannot manufacture independence',async()=>{
 const {source,input}=await m.fixture('sameDomain');
 const spoof=Object.fromEntries(Object.keys(input.primaryDomain).map(k=>[k,'attacker-label-'+k]));
 assert.equal((await source.assess({...input,primaryDomain:spoof})).status,'HOLD');
});
test('untrusted issuance extras cannot overwrite bound fields',async()=>{
 const {input}=await m.fixture('normal');
 const ticket=await m.ticketFor(input.ledger,input.inventory,{...input.ticket,head:'f'.repeat(40),records:999});
 assert.equal(ticket.head,input.ledger.head);assert.equal(ticket.records,input.ledger.records.length);
});
