const {pathToFileURL}=require('url'), {resolve}=require('path'), assert=require('node:assert/strict');
const base=process.env.BROWSER_TOOL_ROOT || process.cwd();
const {chromium,webkit}=require(base+'/yama-work/repo/node_modules/playwright');
const folder=process.argv[2] || resolve(__dirname,'../portal');
const t=[];
(async()=>{
for(const [name,engine,bin] of [['Chromium',chromium,base+'/yama-work/run-browser/chromium'],['WPE WebKit',webkit,base+'/yama-work/run-browser/webkit-2336/minibrowser-wpe/MiniBrowser']]){
 let browser;
 try{
 browser=await engine.launch({executablePath:bin,headless:true});
 for(const width of [320,390,1280]){
  const page=await browser.newPage({viewport:{width,height:780}});
  const faults=[], outbound=[];
  page.on('pageerror',e=>faults.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url())) outbound.push(r.url())});
  const mark=(id,fn)=>t.push({engine:name,version:browser.version(),width,id,pass:!!fn});
  await page.goto(pathToFileURL(resolve(folder,'EAM-17-Reconstruction-Demo.html')).href);
  mark('No browser width overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  mark('Both readouts exist',await page.locator('#recovery').count()===1 && await page.locator('#freshness').count()===1);
  const want=['候補を審査へ','候補を審査へ','確定停止','候補のみ／確定停止','確定停止','確定停止','確定停止','確定停止','確定停止','確定停止'];
  for(let i=0;i<want.length;i++){
   await page.selectOption('#scenario',String(i)); mark('Decision independently interpreted '+i,await page.locator('#decision').textContent()===want[i]);
  }
  mark('End navigation disabled',await page.locator('#next').isDisabled());
  await page.locator('#prev').click(); mark('Prev really selects target change',await page.locator('#case-name').textContent()==='確定直前の対象変更');
  await page.selectOption('#scenario','5');mark('All rollback limitation visible',(await page.locator('#reason').textContent()).includes('検出できません'));
  await page.goto(pathToFileURL(resolve(folder,'EAM-17-Review-Center.html')).href);
  mark('Review has no width overflow',await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  mark('Review lists six synthetic examples',await page.locator('#results article').count()===6);
  await page.selectOption('#status','UNKNOWN');mark('Unknown is separate',await page.locator('#results article').count()===2);
  await page.selectOption('#deadline','期限接近');mark('Intersection supports zero results',await page.locator('#results article').count()===0);
  await page.locator('#reset').click();mark('Reset restores all examples',await page.locator('#results article').count()===6);
  mark('No external network requests or exceptions',!faults.length&&!outbound.length);
  await page.close();
 }
 }catch(err){t.push({engine:name,error:err.message.slice(0,1800)})}
 finally {if(browser)await browser.close()}
}
console.log(JSON.stringify(t,null,2));
process.exitCode=t.every(r=>r.pass===true)?0:1;
})();
