(()=>{
"use strict";
const K=["observed","snapshot","synthetic"], S=/^[a-f0-9]{40}$/, R=/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const id=r=>r.repo+"#"+r.number;
const clean=d=>{
 if(!d||!K.includes(d.kind)||!Array.isArray(d.rows)||d.rows.length>5000||!Array.isArray(d.edges)||d.edges.length>10000)throw Error("データ形式が不正");
 if(d.kind!=="synthetic"&&!(typeof d.observedAt==="string"&&!isNaN(Date.parse(d.observedAt))))throw Error("観測日時が必要");
 const seen=new Set(), rows=d.rows.map(r=>{
 if(!r||typeof r.repo!=="string"||!R.test(r.repo)||r.repo.split("/").some(s=>s==="."||s==="..")||!Number.isSafeInteger(r.number)||r.number<1||seen.has(id(r)))throw Error("PR ID が不正・重複");
 seen.add(id(r)); const out={repo:r.repo,number:r.number};
 for(const k of ["head","base","tree"]){if(r[k]!=null&&(typeof r[k]!=="string"||!S.test(r[k])))throw Error("固定 SHA が不正");out[k]=r[k]??null;}
 for(const k of ["title","classification","risk","ci","review","protection","next","createdAt","hold"])out[k]=typeof r[k]==="string"?r[k].slice(0,500):"UNKNOWN";
 out.draft=typeof r.draft==="boolean"?r.draft:null; out.merged=typeof r.merged==="boolean"?r.merged:null;
 out.blockers=Array.isArray(r.blockers)?r.blockers.filter(v=>typeof v==="string").slice(0,40).map(v=>v.slice(0,300)):[];
 return out;
 });
 const keys=new Set();const edges=d.edges.map(e=>{
 if(!e||!seen.has(e.from)||!seen.has(e.to)||!["dependency","conflict","successor","unknown"].includes(e.kind))throw Error("依存関係の参照が不正");
 let key=[e.from,e.to,e.kind].join("|");if(keys.has(key))throw Error("依存辺が重複");keys.add(key);
 const ev=typeof e.evidence==="string"?e.evidence.trim().slice(0,500):"";
 return {from:e.from,to:e.to,kind:ev?e.kind:"unknown",evidence:ev||"根拠なし"};
 });
 return {kind:d.kind,observedAt:d.observedAt??null,rows,edges};};
function graph(d){const deps=d.edges.filter(e=>e.kind==="dependency"); const indeg=new Map(d.rows.map(r=>[id(r),0]));const out=new Map(d.rows.map(r=>[id(r),[]]));for(const e of deps){indeg.set(e.to,indeg.get(e.to)+1);out.get(e.from).push(e.to);}
 const impact=start=>{if(!out.has(start))return [];const seen=new Set([start]),q=[start]; for(let i=0;i<q.length;i++)for(const b of out.get(q[i]))if(!seen.has(b)){seen.add(b);q.push(b)}return q.slice(1);};
 const order=[...indeg].filter(([,n])=>n===0).map(([k])=>k).sort();for(let i=0;i<order.length;i++)for(const b of out.get(order[i]))if(indeg.set(b,indeg.get(b)-1).get(b)===0)order.push(b);
 const remaining=[...indeg.keys()].filter(k=>indeg.get(k)>0);const cycle=remaining.filter(k=>out.get(k).some(b=>b===k||impact(b).includes(k)));return {order,remaining,cycle,impact}; }
const key=r=>[id(r),r.head,r.base,r.tree].join("@");
const pinned=r=>[r.head,r.base,r.tree].every(s=>S.test(s??""));
if(typeof module!=="undefined"){module.exports={clean,graph,key,pinned};return;}
const $=x=>document.getElementById(x), el=(tag,s)=>Object.assign(document.createElement(tag),{textContent:s??""});let d=clean(JSON.parse($("sample").textContent)),prior=null,picks=new Set();
function show(){ $("kind").textContent=({synthetic:"合成データ：実案件ではありません",snapshot:"固定スナップショット：現状未確認",observed:"観測記録：現在のGitHub状態や承認を保証しません"})[d.kind]+" ／ "+(d.observedAt??"観測日時なし")+" ／ "+d.rows.length+"件";
 const q=$("q").value.toLowerCase(), cat=$("cat").value,risk=$("risk").value;
 const rows=d.rows.filter(r=>([id(r),r.title,r.ci,r.review,r.protection,...r.blockers].join(" ").toLowerCase().includes(q))&&(!cat||r.classification===cat)&&(!risk||r.risk===risk)).sort((a,b)=>id(a).localeCompare(id(b),"ja",{numeric:true})*($("sort").checked?-1:1));
 $("repo").textContent=[...new Set(d.rows.map(r=>r.repo))].sort().join(" / ");$("rows").replaceChildren();
 for(const r of rows){const tr=el("tr"), td=()=>tr.appendChild(el("td"));const box=Object.assign(el("input"),{type:"checkbox",checked:picks.has(key(r)),disabled:!pinned(r)});box.setAttribute("aria-label",id(r));box.onchange=()=>{box.checked?picks.add(key(r)):picks.delete(key(r));show()};td().append(box);
 const a=el("a",id(r)); a.href="https://github.com/"+r.repo+"/pull/"+r.number; a.rel="noreferrer noopener";const cell=td();if(d.kind==="synthetic")cell.append(el("strong",id(r)));else cell.append(a);cell.append(el("div",r.title));
 td().textContent=r.classification+" / "+r.risk;const age=isNaN(Date.parse(r.createdAt))||!d.observedAt?"UNKNOWN":String(Math.floor((Date.parse(d.observedAt)-Date.parse(r.createdAt))/86400000))+"日";
 td().textContent="CI "+r.ci+" / 審査 "+r.review+" / 保護 "+r.protection+" / "+age+" / Draft "+(r.draft??"UNKNOWN")+" / マージ "+(r.merged??"UNKNOWN");
 td().textContent=[...r.blockers,r.hold,"次: "+r.next].join(" / ");const details=el("details");details.append(el("summary","固定SHA"),el("pre","HEAD "+(r.head??"UNKNOWN")+"\nBASE "+(r.base??"UNKNOWN")+"\nTREE "+(r.tree??"UNKNOWN")));td().append(details);$("rows").append(tr);}
 $("count").textContent=picks.size+"件選択（絞り込み外も保持）"; $("all").onclick=()=>{for(const r of rows)if(pinned(r))picks.add(key(r));show()};
 const selected=d.rows.filter(r=>picks.has(key(r)));$("approval").value=selected.length?"【審査対象メモ：未承認・実行権限なし】 "+d.kind+"\n"+selected.map(r=>[id(r),"HEAD "+r.head,"BASE "+r.base,"TREE "+r.tree,"未達="+[...r.blockers,r.hold].join(" / "),"条件・指示=（所有者が個別記載）"].join("\n")).join("\n\n"):"";
 $("copymsg").textContent="";
 const g=graph(d);$("graph").textContent=d.edges.map(e=>e.from+" → "+e.to+" ["+e.kind+"] "+e.evidence).join("\n")||"根拠付き依存なし。独立を意味しません。";
 $("order").textContent="仮想順序（確認済み依存のみ、統合可否ではない）: "+g.order.join(" → ")+"\n循環を構成するPR: "+(g.cycle.join(", ")||"なし")+"\n循環のため順序未確定: "+(g.remaining.join(", ")||"なし");
 const start=$("impact").value.trim();$("affected").textContent=g.impact(start).join(", ")||"確認済み経路なし";
 $("delta").textContent=prior?(()=>{const old=new Map(prior.rows.map(r=>[id(r),r]));const now=new Map(d.rows.map(r=>[id(r),r]));return "追加 "+[...now.keys()].filter(k=>!old.has(k)).length+" / 今回未収録 "+[...old.keys()].filter(k=>!now.has(k)).length+" / 確認済みSHA変更 "+[...now].filter(([k,r])=>old.has(k)&&["head","base","tree"].some(f=>old.get(k)[f]&&r[f]&&old.get(k)[f]!==r[f])).length+" / SHA比較不能を含む "+[...now].filter(([k,r])=>old.has(k)&&["head","base","tree"].some(f=>!old.get(k)[f]||!r[f])).length+"（未収録＝終了ではない。変更件数とは重複可）";})():"比較元なし";
}
for(const k of ["q","cat","risk","sort","impact"])$(k).oninput=show;
$("none").onclick=()=>{picks.clear();show()};
$("load").onchange=async e=>{const file=e.target.files[0]; if(!file)return;try{if(file.size>5000000)throw Error("ファイル上限 5 MB");const next=clean(JSON.parse(await file.text()));const old=picks.size;const sameScope=d.kind===next.kind&&next.kind!=="synthetic"&&d.observedAt===next.observedAt;const valid=new Set(next.rows.filter(pinned).map(key));picks=new Set(sameScope?[...picks].filter(k=>valid.has(k)):[]);prior=(d.kind===next.kind || (d.kind!=="synthetic"&&next.kind!=="synthetic"))?d:null;d=next;$("status").textContent="形式検証済み（真正性未検証）。失効選択 "+(old-picks.size)+"件";show();}catch(err){$("status").textContent="読込み拒否、既存状態を維持: "+err.message;}e.target.value="";};
$("export").onclick=()=>{const u=URL.createObjectURL(new Blob([JSON.stringify(d,null,2)],{type:"application/json"})),a=el("a");a.href=u;a.download="PRIM-Audit.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)};
$("copy").onclick=async()=>{const t=$("approval");if(!t.value)return;try{await navigator.clipboard.writeText(t.value);$("copymsg").textContent="クリップボードへの書込み成功（未送信）";}catch{t.focus();t.select();$("copymsg").textContent="自動コピー不可。選択された文を手動コピーしてください。";}};
show();
})();
