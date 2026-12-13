const assert=require('node:assert/strict'),{pathToFileURL}=require('node:url'),path=require('node:path');
const pw=require(process.env.PW_MODULE||'playwright'),html=pathToFileURL(path.resolve(__dirname,'../EAM-19-Review-Center.html')).href;
const expected={normal:'ELIGIBLE_FOR_REVIEW',ledger:'HOLD',inventory:'HOLD',pair:'HOLD',ticket:'HOLD',offline:'UNKNOWN',denied:'UNKNOWN',sync:'HOLD',change:'HOLD',compete:'HOLD',all:'ELIGIBLE_FOR_REVIEW',sameDomain:'UNKNOWN',duplicate:'HOLD',unissued:'HOLD',late:'HOLD',interrupted:'HOLD'};
const audit={normal:'一致',listing:'掲載漏れ',missing:'原物欠損',receipt:'受領票欠損',conflict:'競合候補',offline:'保存先オフライン',denied:'取得権限不足',unknown:'UNKNOWN'};
(async()=>{
 for(const name of process.argv.slice(2).length?process.argv.slice(2):['chromium','webkit']){
  const bin=name==='chromium'?process.env.CHROMIUM_PATH:process.env.WEBKIT_PATH;
  const browser=await pw[name].launch({executablePath:bin,args:name==='chromium'?['--no-sandbox']:[]});
  try{
   for(const width of [320,390,1280])for(const enabled of [true,false]){
    const page=await browser.newPage({viewport:{width,height:850},javaScriptEnabled:enabled});
    const errors=[],remote=[];page.on('pageerror',e=>errors.push(String(e)));page.on('request',r=>{if(!r.url().startsWith('file:'))remote.push(r.url());});
    await page.goto(html);assert.ok(await page.getByRole('heading',{level:1}).isVisible());
    assert.ok(await page.locator('html').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
    assert.deepEqual(remote,[]);assert.deepEqual(errors,[]);
    let cases=0;
    if(enabled){
     for(const [s,text] of Object.entries(audit)){
      await page.locator('#audit-select').selectOption(s);
      const out=await page.locator('#audit-result').textContent();
      assert.ok(out.includes(text));
      if(['offline','denied','unknown'].includes(s))assert.ok(!out.includes('原物欠損'));
      cases++;
     }
     for(const [s,status] of Object.entries(expected)){
      await page.locator('#witness-select').selectOption(s);
      await page.waitForFunction(()=>document.querySelector('#witness-result').textContent.includes('実書込み：0'));
      const result=await page.locator('#witness-result').textContent();
      assert.ok(result.includes(status==='ELIGIBLE_FOR_REVIEW'?'隔離候補は再照合に一致':status));
      if(s==='all')assert.ok(result.includes('正常な過去状態と区別できません'));
      const ticket=JSON.parse(await page.locator('#ticket').textContent());
      assert.equal(ticket.ledgerSha.length,64);assert.equal(ticket.tree.length,40);
      cases++;
     }
     assert.equal(await page.locator('#stages li').count(),5);
    }else{assert.ok(await page.locator('#cases').isVisible());assert.ok(await page.locator('#storage').isVisible());}
    await page.locator('summary').focus();await page.keyboard.press('Enter');
    assert.equal(await page.locator('details').evaluate(e=>e.open),true);
    assert.deepEqual(remote,[]);assert.deepEqual(errors,[]);
    console.log(name,browser.version(),width,'JS='+enabled,cases+' scenarios', 'PASS');
    await page.close();
   }
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
