const fs=require('node:fs'),{pathToFileURL}=require('node:url'),path=require('node:path'),assert=require('node:assert/strict');
const pw=require(process.env.PW_MODULE||'../yama-work/repo/node_modules/playwright');
const suite=process.argv[2]||'review';
const names=suite==='review'?['EAM-18-Review-Center.html']:['EAM-18-Mutual-Audit-Demo.html','EAM-18-Failure-Domain-Lab.html'];
(async()=>{let total=0;for(const type of ['chromium','webkit']){
 const b=await pw[type].launch({executablePath:(type==='chromium'?process.env.CHROMIUM_PATH:process.env.WEBKIT_PATH)||path.resolve('../yama-work/run-browser',type==='chromium'?'chromium':'webkit-2336/pw_run.sh'),...(type==='chromium'?{args:['--no-sandbox']}:{})});
 for(const width of [320,390,1280])for(const enabled of [false,true]){
  const p=await b.newPage({viewport:{width,height:790},javaScriptEnabled:enabled});
  p.setDefaultTimeout(6000);
  for(const name of names){
   const errs=[],net=[];const onerr=x=>errs.push(x.message),onreq=x=>{if(!x.url().startsWith('file:'))net.push(x.url())};p.on('pageerror',onerr);p.on('request',onreq);
   await p.goto(pathToFileURL(path.resolve(name)).href);
   assert.ok(await p.getByRole('heading',{level:1}).isVisible());
   const first=p.locator('summary').first();await first.click();assert.equal(await first.evaluate(x=>x.parentNode.open),true);await first.click();assert.equal(await first.evaluate(x=>x.parentNode.open),false);
   assert.ok(await p.locator('html').evaluate(el=>el.scrollWidth<=el.clientWidth+1));
   if(name.includes('Mutual')){
    const has=await p.locator('#enhanced').isVisible(); assert.equal(has,enabled);
    if(has){ for(const key of ['normal','listing','missing','receipt','conflict','offline','denied']){await p.locator('#case').selectOption(key);const out=JSON.parse(await p.locator('#out').textContent());assert.ok(out.rows.length);const wanted={normal:'MATCH',listing:'MISSING_LISTING',missing:'MISSING_ORIGINAL',receipt:'MISSING_RECEIPT',conflict:'CONFLICT',offline:'OFFLINE',denied:'DENIED'}; assert.ok(out.rows.some(r=>r.statuses.includes(wanted[key]))); if(key==='offline'||key==='denied') assert.ok(!out.rows.some(r=>r.statuses.includes('MISSING_ORIGINAL')));total++;}}
   }
   assert.deepEqual(errs,[]);assert.deepEqual(net,[]);p.off('pageerror',onerr);p.off('request',onreq);total++;
   console.log(type,width,enabled?'JS on':'JS off',name,'PASS');
  }await p.close();
 }await b.close();
}console.log('total',total);})().catch(e=>{console.error(e);process.exit(1)});
