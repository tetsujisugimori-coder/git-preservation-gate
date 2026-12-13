const assert=require('node:assert/strict'), {pathToFileURL}=require('node:url'), fs=require('node:fs');
const base=process.env.BROWSER_TOOL_ROOT||process.cwd(), PW=base+'/yama-work/repo/node_modules/playwright';
const {chromium,webkit}=require(PW); const widths=[320,375,390,430,768,1280]; const results=[];
const server=require('node:http').createServer((req,res)=>{
 const n=req.url.slice(1);
 if(!['EAM-17-Reconstruction-Demo.html','EAM-17-Review-Center.html'].includes(n)){res.writeHead(404);res.end();return;}
 res.setHeader('Content-Type','text/html; charset=utf-8'); res.end(fs.readFileSync(__dirname+'/../portal/'+n));
});
const names=['正常状態','台帳消失','台帳破損','保存先からの再構築','台帳巻き戻り','同時巻き戻り','独立最新基準の消失','競合候補','確定直前の対象変更','保存先オフライン'];
(async()=>{
await new Promise(r=>server.listen(0,"127.0.0.1",r));
const source="http://127.0.0.1:"+server.address().port;
for(const [engine,client,path] of [['Chromium',chromium,base+'/yama-work/run-browser/chromium'],['WPE',webkit,base+'/yama-work/run-browser/webkit-2336/pw_run.sh']]){
let browser;try{browser=await client.launch({headless:true,executablePath:path,timeout:20000});}
catch(e){results.push({engine,status:'NOT_TESTED',error:String(e)});continue}
for (const width of widths){
const ctx=await browser.newContext({viewport:{width,height:880},offline:engine!=="WPE"});
const page=await ctx.newPage(), row={engine,width,route:engine==='WPE'?'loopback served same bytes':'offline file',version:browser.version(),checks:[],faults:[]};results.push(row);
const check=async(name,fn)=>{try{await fn();row.checks.push(name)}catch(err){row.faults.push({name,error:String(err)})}};
const runtime=[],remote=[];
page.on('pageerror',e=>runtime.push(String(e))); page.on('request',r=>{if(/^https?:/.test(r.url())&&!r.url().startsWith(source+'/'))remote.push(r.url())});
const open=async name=>{if(engine==='WPE')await page.goto(source+'/'+name);else await page.goto(pathToFileURL(__dirname+'/../portal/'+name).href)};
const value=async id=>await page.locator(id).textContent();
const noOverflow=()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth);
try{
await open('EAM-17-Reconstruction-Demo.html');
for(let i=0;i<names.length;i++)await check('scenario '+i,async()=>{await page.selectOption('#scenario',String(i));assert.equal(await value('#case-name'),names[i]);assert.ok(await value('#recovery'));assert.ok(await value('#freshness'));assert.ok(await value('#reason'));if(i>=2)assert.match(await value('#decision'),/確定停止/);assert.equal(await noOverflow(),true)});
await check('back/next',async()=>{assert.equal(await page.locator('#next').isDisabled(),true);await page.click('#prev');assert.equal(await value('#case-name'),names[8]);await page.click('#next');assert.equal(await value('#case-name'),names[9]);});
await check('same rollback limitation',async()=>{await page.selectOption('#scenario','5');assert.match(await value('#reason'),/検出できません/)});
await open('EAM-17-Review-Center.html');
await check('full count',async()=>assert.equal(await page.locator('#results article').count(),6));
for(const [selector,option,count] of [['#project','合成研究A',2],['#deadline','期限接近',2],['#store','保全先未確定',2],['#status','UNKNOWN',2]])await check('filter '+selector,async()=>{await page.click('#reset');await page.selectOption(selector,option);assert.equal(await page.locator('#results article').count(),count);assert.equal(await noOverflow(),true)});
await check('combined no-match and reset',async()=>{await page.click('#reset');await page.selectOption('#status','UNKNOWN');await page.selectOption('#deadline','期限接近');assert.equal(await page.locator('#results article').count(),0);assert.match(await value('#results'),/ありません/);await page.click('#reset');assert.equal(await page.locator('#results article').count(),6);});
await check('distinct evidence/recovery',async()=>{assert.match(await value('#results'),/正式長期保全（例）/);assert.match(await value('#results'),/オフライン/);assert.match(await value('#results'),/次回照合予定/)});
await check('offline resources and runtime',async()=>{assert.deepEqual(remote,[]);assert.deepEqual(runtime,[])});
}catch(e){row.faults.push({name:'runner',error:String(e)})}await ctx.close();row.status=row.faults.length?'FAIL':'PASS';}
await browser.close();}
server.close();
const json={executionUtc:new Date().toISOString(),node:process.version,playwright:require(PW+'/package.json').version,widths,results};fs.writeFileSync(__dirname+'/ui-loopback-results.json',JSON.stringify(json,null,2));console.log(JSON.stringify(results.map(({engine,width,version,status,checks,error,faults})=>({engine,width,version,status,n:checks?.length,error,faults})),null,2));
if(results.some(r=>r.status!=='PASS'))process.exitCode=1;
})().catch(e=>{console.error(e);process.exit(1)});
