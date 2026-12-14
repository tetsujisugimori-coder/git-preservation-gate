'use strict';
const {readFileSync}=require('node:fs'),{runInNewContext}=require('node:vm'),{strict:a}=require('node:assert');
const html=readFileSync(__dirname+'/EAM-20-Review-Center.html','utf8');
class Elem {
 constructor(){this.children=[];this.value='';this.events={};this.textContent=''}
 append(...xs){for(const x of xs)x.parent=this;this.children.push(...xs)}
 prepend(x){x.parent=this;this.children.unshift(x)}
 replaceChildren(...xs){this.children=[];this.append(...xs)}
 addEventListener(k,fn){this.events[k]=fn}
 get lastElementChild(){return this.children.at(-1)}
 remove(){const ar=this.parent.children;ar.splice(ar.indexOf(this),1)}
}
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(x=>x[1]);
a.equal(new Set(ids).size,ids.length);
const elements=Object.fromEntries(ids.map(id=>[id,new Elem()]));
const el=id=>elements[id];
const get=id=>el(id).textContent;
const set=(id,v)=>{const e=el(id);e.value=v;e.events[id==='q'?'input':'change']()};
for (const [id,value] of Object.entries({extra:'0',fresh:'yes',case:'ok',cand:'same'}))el(id).value=value;
runInNewContext(html.split('<script>').at(-1).split('</script>')[0],{document:{getElementById:el,createElement:()=>new Elem()}});
a.match(get('summary'),/5 \/ 5/);
a.equal(el('deadlines').children[0].children[2].href,'#entry-D-04');
a.equal(el('deadlines').lastElementChild.children[2].href,'#entry-D-02');
set('q','D-03');
a.match(get('summary'),/1 \/ 5/);
set('r','PASS');
a.match(get('summary'),/0 \/ 5/);
el('reset').events.click();
a.match(get('summary'),/5 \/ 5/);
set('extra','8');
a.match(get('cap'),/90% · 個別確認/);
set('extra','20');
a.match(get('cap'),/102% · 容量超過/);
set('fresh','no');
a.match(get('cap'),/UNKNOWN/);
a.match(get('cap'),/実使用 76%/);
set('case','rollback');
a.match(get('generation'),/HOLD/);
set('case','all');
a.match(get('generation'),/UNKNOWN/);
set('case','swap');
a.match(get('generation'),/HOLD/);
set('cand','mismatch');
a.match(el('candidate').lastElementChild.textContent,/HOLD/);
set('cand','dup');
a.match(el('candidate').lastElementChild.textContent,/別来歴/);
a.equal(el('log').children.length,8);
console.log('PASS 17/17 — actual inline JS in Node VM, minimal simulated DOM, not a browser result');
