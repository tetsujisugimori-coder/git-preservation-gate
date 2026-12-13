const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {pathToFileURL}=require('node:url');
const pw=require(process.env.PW_MODULE||'playwright');
const widths=[320,375,390,430,768,1280];
const files=['EAM-16-Preview.html','EAM-16-Recovery-Demo.html','EAM-16-Reconstruction-Demo.html'];
const initial=['preview','recovery','reconstruction'];
const recovery={clean:'PASS',lost:'HOLD',old:'FAIL',checks:'FAIL',joint:'FAIL',allold:'FAIL',offline:'UNKNOWN',fork:'FAIL'};
const reconstruction={full:'完全復元候補',partial:'部分復元',old:'HOLD',unknown:'同一性未確認',fork:'競合あり',offline:'原物取得不能',missing:'原物取得不能',unregistered:'来歴不明',joint:'HOLD'};
const logs=[];
const stamp=new Date().toISOString();
async function run(engine,executablePath){
 let browser;
 try{browser=await pw[engine].launch({executablePath,headless:true,...(engine==='chromium'?{args:['--no-sandbox']}:{} )});}
 catch(e){logs.push({engine,status:'NOT_TESTED',error:String(e)});return;}
 const version=browser.version();
 for(const width of widths){
  const context=await browser.newContext({viewport:{width,height:850}, offline:engine==='chromium'});
  const page=await context.newPage(),cases=[];
  await context.route(/^https?:/,r=>r.abort());
  page.setDefaultTimeout(3000);
  const errors=[],requests=[];
  page.on('pageerror',e=>errors.push(String(e)));
  page.on('request',r=>{if(!r.url().startsWith('file:'))requests.push(r.url());});
  const check=async(name,fn)=>{try{await fn();cases.push({name,pass:true});}catch(e){cases.push({name,pass:false,error:String(e)});}};
  for(let i=0;i<files.length;i++){
   await check('direct-launch:'+initial[i],async()=>{
    await page.goto(pathToFileURL(path.join(__dirname,files[i])).href);
    assert.equal(await page.locator('main section:visible').count(),1);
    assert.equal(await page.locator('main section:visible').getAttribute('id'),initial[i]);
    assert.equal(await page.locator('button[aria-controls='+initial[i]+']').getAttribute('aria-pressed'),'true');
   });
  }
  const noOverflow=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
  const go=id=>page.locator('[data-view="'+id+'"]').click();
  await go('preview');
  await check('layout:preview',noOverflow);
  const labels={formal:1,temporary:1,urgent:1,hold:2,all:3};
  for(const [f,n] of Object.entries(labels)){
   await check('filter:'+f,async()=>{
    const b=page.locator('[data-filter="'+f+'"]');
    await b.click();
    assert.equal(await b.getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('details:visible').count(),n);
    assert.equal(await page.locator('#count').textContent(),'表示 '+n+' 件');
   });
  }
  await check('keyboard:summary+formal-versus-manual',async()=>{
   for(let i=0;i<2;i++){const s=page.locator('summary').nth(i);await s.focus();await s.press('Enter');assert.equal(await page.locator('details').nth(i).getAttribute('open'),'');}
   assert.match(await page.locator('details').nth(0).textContent(),/正式保全 PASS.*手動復元NOT_TESTED/s);
   assert.match(await page.locator('details').nth(1).textContent(),/手動復元PASS正式保全HOLD/s);
   await noOverflow();
  });
  await check('keyboard:nav',async()=>{const b=page.locator('[data-view=recovery]');await b.focus();await b.press('Enter');assert.equal(await page.locator('#recovery').isVisible(),true);});
  for(const [value,title] of Object.entries(recovery)){
   await check('recovery:'+value,async()=>{await page.locator('#recovery-select').selectOption(value);assert.equal(await page.locator('#recovery-out .state').textContent(),title);assert.match(await page.locator('#recovery-out').textContent(),/現用台帳：不変/);await noOverflow();});
  }
  await go('reconstruction');
  for(const [value,title] of Object.entries(reconstruction)){
   await check('reconstruction:'+value,async()=>{await page.locator('#reconstruction-select').selectOption(value);assert.equal(await page.locator('#reconstruction-out .state').textContent(),title);assert.match(await page.locator('#reconstruction-out').textContent(),/現用台帳：不変/);await noOverflow();});
  }
  await check('reconstruction:offline-vs-confirmed-absent',async()=>{
   const included=async(value,re)=>{await page.locator('#reconstruction-select').selectOption(value);assert.match(await page.locator('#reconstruction-out').textContent(),re)};
   await included('offline',/オフライン・欠損不明/);await included('missing',/保存先・一覧で不在/);
  });
  await check('network/page-errors',async()=>{assert.deepEqual(requests,[]);assert.deepEqual(errors,[]);});
  await context.close();
  logs.push({engine,version,width,status:cases.every(c=>c.pass)?'PASS':'FAIL',cases});
 }
 await browser.close();
}
(async()=>{
 await run('chromium',process.env.CHROMIUM);
 await run('webkit',process.env.WEBKIT);
 const result={startedAt:stamp,finishedAt:new Date().toISOString(),runtime:process.version,playwright:require(path.join(path.dirname(require.resolve(process.env.PW_MODULE||'playwright')),'package.json')).version,logs};
 fs.writeFileSync(path.join(__dirname,'FP-browser-results.json'),JSON.stringify(result,null,2)+'\n',{flag:'w'});
 const counts={};for(const row of logs){const q=counts[row.engine]??={pass:0,fail:0,status:[]};q.status.push(row.status);for(const c of row.cases??[])if(c.pass)q.pass++;else{q.fail++;console.error(row.engine,row.width,c.name,c.error);}}
 console.log(JSON.stringify(counts)); if(logs.some(l=>l.status==='FAIL'))process.exitCode=1;
})().catch(e=>{console.error(e);process.exitCode=1});
