const assert=require('node:assert/strict');
const m=require('./model.js');
let pass=0;
const check=(id,a,b)=>{assert.deepEqual(a,b,id);console.log('PASS',id);pass++};
(async()=>{
 const states={normal:'ELIGIBLE_FOR_REVIEW',ledger:'HOLD',inventory:'HOLD',pair:'HOLD',ticket:'HOLD',offline:'UNKNOWN',denied:'UNKNOWN',sync:'HOLD',change:'HOLD',compete:'HOLD',all:'ELIGIBLE_FOR_REVIEW',sameDomain:'UNKNOWN',duplicate:'HOLD',unissued:'HOLD',late:'HOLD',interrupted:'HOLD'};
 for(const [name,status] of Object.entries(states)){
  const r=(await m.run(name)).result;
  check(name,[r.status,r.writes,r.operational],[status,0,false]);
 }
 let {source,input,changed}=await m.fixture('normal');
 const p=await source.prepare(input),str=JSON.stringify(input);
 const checks=await Promise.all([source.evaluate(p.gate,input),source.evaluate(p.gate,input)]);
 check('one shot parallel replay',checks.map(x=>x.status).sort(),['ELIGIBLE_FOR_REVIEW','HOLD']);
 check('immutable external input',JSON.stringify(input),str);
 check('different provider capability', (await (await m.fixture('normal')).source.assess(input)).status,'HOLD');
 for(const field of ['head','tree','schemaVersion','records','ledgerId','ledgerSha','inventorySha','generation','sequence']){
  const bad={...input,ticket:{...input.ticket,[field]:null}};
  check('mismatched ticket '+field,(await source.assess(bad)).status,'HOLD');
 }
 ({source,input}=await m.fixture('sameDomain'));
 const forged={...input,primaryDomain:Object.fromEntries(Object.keys(input.primaryDomain).map(k=>[k,'bogus-'+k]))};
 check('caller cannot forge physical independence',(await source.assess(forged)).status,'HOLD');
 check('caller cannot lower policy floor',(await source.assess({...input,floor:1})).status,'HOLD');
 ({source,input}=await m.fixture('normal'));
 const generated=await m.ticketFor(input.ledger,input.inventory,{...input.ticket,ledgerSha:'f'.repeat(64),head:'e'.repeat(40),records:99});
 check('issuance cannot replace payload digest and identity',[generated.ledgerSha,generated.head,generated.records],[input.ticket.ledgerSha,input.ticket.head,1]);
 const before=await source.prepare(input);
 check('same bytes with changed review request',(await source.evaluate(before.gate,{...input,request:'next',returnedRequest:'next'})).status,'HOLD');
 console.log(pass,'checks');
})().catch(e=>{console.error(e);process.exitCode=1});
