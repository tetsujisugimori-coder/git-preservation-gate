const {chromium,webkit}=require("playwright"),assert=require("node:assert/strict"),{pathToFileURL}=require("node:url"),path=require("node:path");
const uri=n=>pathToFileURL(path.join(__dirname,n)).href;
(async()=>{for(const [name,type,option] of [["Chromium",chromium,{executablePath:"/usr/bin/chromium",args:["--no-sandbox"]}],["Playwright WebKit",webkit,{}]]){
 let b;try{b=await type.launch(option)}catch(e){console.log("NOT_TESTED",name,e.message.split("\n").slice(0,2).join(" "));continue;}
 for(const width of [320,390,1280]){const p=await b.newPage({viewport:{width,height:850}});await p.goto(uri("PRIM.html"));
 assert.match(await p.locator("#kind").innerText(),/合成データ/);await p.getByRole("checkbox",{name:"synthetic/research#1",exact:true}).check();
 await p.locator("#sort").check();assert.equal(await p.getByRole("checkbox",{name:"synthetic/research#1",exact:true}).isChecked(),true);
 assert.equal(await p.getByRole("checkbox",{name:"synthetic/research#2",exact:true}).isChecked(),false);
 assert.match(await p.locator("#approval").inputValue(),/未承認・実行権限なし/);await p.locator("#impact").fill("synthetic/research#1");assert.match(await p.locator("#affected").innerText(),/#5/);
 await p.locator("#load").setInputFiles({name:"bad.json",mimeType:"application/json",buffer:Buffer.from("{}")});await p.locator("#status").getByText(/読込み拒否/).waitFor();assert.equal(await p.getByRole("checkbox",{name:"synthetic/research#1",exact:true}).isChecked(),true);
 const s=require("./synthetic.json");s.kind="snapshot";s.rows[0].head="f".repeat(40);await p.locator("#load").setInputFiles({name:"valid.json",mimeType:"application/json",buffer:Buffer.from(JSON.stringify(s))});await p.locator("#kind").getByText(/固定スナップショット/).waitFor();assert.match(await p.locator("#count").innerText(),/^0件/);
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await p.close(); console.log("PASS",name,width,"10 assertions");
 }
 const c=await b.newContext({javaScriptEnabled:false}); const p=await c.newPage();await p.goto(uri("PRIM-Static.html"));assert.ok(await p.getByRole("heading",{name:"最初に見るところ"}).isVisible());console.log("PASS",name,"JS-off static");await b.close();
}})().catch(e=>{console.error(e);process.exitCode=1});
