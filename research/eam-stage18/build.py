import json, pathlib, hashlib, html, sys
here=pathlib.Path(__file__).resolve().parent
load=lambda n:json.loads((here/n).read_text())
e=html.escape
meta=load('completion-register.json')
fallback=load('scenarios.json')
style="""*{box-sizing:border-box}html{color-scheme:light dark}body{margin:0;font:1rem/1.65 system-ui,sans-serif;background:#eef3f1;color:#172b27}main{max-width:70rem;padding:1rem 1rem 4rem;margin:auto}header{border-top:.5rem solid #276a58;padding-top:1rem}h1{font-size:clamp(1.65rem,6vw,2.7rem);line-height:1.15;margin:.4rem 0 1rem}h2,h3{line-height:1.25}section,article,details{background:#fff;border:1px solid #bacac3;padding:1rem;border-radius:.7rem;margin:1rem 0;min-width:0}details{padding:.65rem .8rem}details p:last-child{margin-bottom:.15rem}summary{cursor:pointer;font-weight:650;min-height:2.25rem;display:list-item;align-content:center}small,.muted{color:#48615a}code,pre{overflow-wrap:anywhere;white-space:pre-wrap}pre{background:#eaf3ee;color:#20332d;padding:.7rem;border-radius:.4rem;max-height:24rem;overflow:auto}button,select{font:inherit;color:inherit;background:transparent;border:1px solid currentColor;border-radius:.4rem;min-height:44px;padding:.4rem;max-width:100%}a{color:#155944}a:focus-visible,summary:focus-visible,button:focus-visible,select:focus-visible{outline:3px solid #a0481b;outline-offset:3px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,20rem),1fr));gap:1rem}.grid article{margin:0}.pill{display:inline-block;padding:.15rem .45rem;border:1px solid currentColor;border-radius:.35rem;font-weight:700}.lead{font-size:1.12rem}.notice{border-inline-start:.3rem solid #a56c23;padding-inline-start:.75rem}strong{overflow-wrap:anywhere}[hidden]{display:none!important}@media(prefers-color-scheme:dark){body{background:#13211e;color:#e7f3ed}section,article,details{background:#1c302a;border-color:#4f6b61}small,.muted,a{color:#b4dece}}"""
def document(title, body, script=""):
    import base64
    csp="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'"
    if script:
        assert '</script' not in script.lower()
        csp+="; script-src 'sha256-"+base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()+"'"
    return f'<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="{html.escape(csp,quote=True)}"><title>{e(title)}</title><style>{style}</style><body><main><header><small>git-preservation-gate ／ 第18次・研究確認用</small><h1>{e(title)}</h1></header>{body}</main>'+('<script>'+script+'</script>' if script else '')+'</body></html>'
def details(x): return ''.join(f'<details><summary>{e(k)}</summary><p>{e(v)}</p></details>' for k,v in x)
def write(name, title, body, script=""):
    (here/name).write_text(document(title,body,script))
audit_html='<section><h2>正常と異常を比べる</h2><p>項目をタップすると判定理由を表示します。下の詳細は、プレビューでスクリプトが動かなくても読めます。</p>'+details(fallback)+'</section><section id="enhanced" hidden><h2>同じケースを監査エンジンで実行</h2><label>ケース <select id="case"></select></label><p id="verdict" role="status"></p><details><summary>読取り専用の監査出力</summary><pre id="out"></pre></details></section>'
js=""";(()=>{
const m=globalThis.EAM18Audit;
if(!m||typeof m.audit!=='function')return;
const p=document.getElementById('case'),s=document.getElementById('verdict'),o=document.getElementById('out');
for(const [k,v] of Object.entries(m.scenarios))p.add(new Option(typeof v==='string'?v:k,k));
function update(){const r=m.audit(m.scenario(p.value));s.textContent=r.rows.flatMap(x=>(x.statuses||[]).map(k=>m.statusLabels[k]||k)).join(' ／ ')+' ｜ 修正候補 '+r.candidates.length+'件（未反映）';o.textContent=JSON.stringify(r,null,2);}
p.addEventListener('change',update);update();document.getElementById('enhanced').hidden=false;
})();"""
if (here/'audit.js').exists(): js=(here/'audit.js').read_text()+'\n'+js
else: js=''
write('EAM-18-Mutual-Audit-Demo.html','台帳と保存先を相互監査', '<p class="lead">台帳にないことと、原物がないことを分けます。</p><p class="notice">すべて合成データ。保存先への接続、台帳の書込み、認定の変更はありません。</p>'+audit_html, js)
domains=[('別サービス・同じアカウント回復経路','サービスが別でも、同じ認証や回復手段の停止で両方を失うことがあります。独立性は未証明。'),('同じ端末・別フォルダー','外見上の保存先は別でも、同じ端末や媒体の故障に対して独立ではありません。'),('別媒体・同じ同期経路','媒体故障は分離できても、同期削除や改変が伝播し得ます。'),('異なる管理・同期・回復経路','対象の障害ごとに根拠を記録します。管理権限の違いだけで、実際に独立復元できるとは限りません。'),('独立最新基準も同じ古さに戻る','比較できる新しい証拠が残らない場合、巻き戻りを検出できません。')]
write('EAM-18-Failure-Domain-Lab.html','保存先の障害領域', '<p class="notice">合成比較・認定候補の設計。保存先を認定したり設定を変更したりしません。</p><section><h2>どの障害を別々に受けるか</h2>'+details(domains)+'</section><section><h2>認定票の12項目</h2><p>物理媒体、端末、保存サービス、アカウント、認証情報、管理権限、削除権限、同期経路、回復経路、ネットワーク、管理主体、共通障害の可能性。各項目を確認済み・推定・UNKNOWNに分けます。</p></section>')
cards=''.join(f'<article><span class="pill">{e(x["tech"])}</span><h3>{x["n"]}. {e(x["name"])}</h3><p>{e(x["done"])}</p><p><b>残条件：</b>{e(x["gate"])}</p><p><b>運用：</b>{e(x["operate"])}</p></article>' for x in meta['stages'])
real=[
('正式長期保全・容量・保持期限','既存正式保全6件の認定は維持。第18次の新規正式保全なし。最新容量や保持期限をこの合成画面で保証しません。'),
('期限接近・未救済・UNKNOWN','Calculator #147は21:35 JSTに失効後確認の予定。IUM #124の原ログ一括ZIPは取得・期限ともUNKNOWN。Artifact期限とは別。'),
('Loading Museumの掲載漏れ','第17次の履歴固定版では3件が旧コピー欄にあり、主一覧にはなし。原物欠損とは別。正本変更なし。'),
('一括原ログと正式CI','一括原ログZIP、Jobログ本文、Artifact ZIP、実行メタデータは別物です。一括原ログ経路未成立のため、新規CIは起動しません。'),
('次の作業','既存Runの認可済み取得経路を実証し、台帳候補と現用世代を独立基準で比較。物理実機の作業や本人の操作は今は不要。')]
write('EAM-18-Review-Center.html','EAM 第18次 統合確認室','<p class="lead">まず「掲載漏れ」と「保存先オフライン」を開いてください。</p><p class="notice">非機密の集計と合成例のみ。表示は固定時点で、自動更新・書込み・認定はありません。</p><section><h2>保全状況と未完了事項</h2>'+details(real)+'</section><section><h2>相互監査で区別できること</h2>'+details(fallback)+'</section><section><h2>障害領域の比較</h2>'+details(domains)+'</section><section><h2>5段階の到達点</h2><div class="grid">'+cards+'</div></section>')

