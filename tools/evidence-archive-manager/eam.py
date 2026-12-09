"""Evidence Archive Manager N1. Only the local index/report are writable."""
import argparse
import hashlib
import html
import json
import os
import re
import sqlite3
import stat
import sys
import tempfile
import webbrowser
from collections import Counter
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath

import snapshots

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans(
 id INTEGER PRIMARY KEY, store TEXT NOT NULL, root TEXT NOT NULL,
 observed TEXT NOT NULL, result TEXT NOT NULL, errors TEXT NOT NULL,
 root_identity TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS files(
 scan INTEGER NOT NULL REFERENCES scans(id), rel TEXT NOT NULL, name TEXT NOT NULL,
 size INTEGER NOT NULL, mtime_ns INTEGER NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(scan,rel)
);
"""
REGISTRY = (
    ("ARCHIVE", "Dev-Artifact-Archive", "開発成果物・配布ZIP", "運用登録 HOLD（原証拠用）"),
    ("VAULT", "Hachibei-Evidence-Vault", "重要原物・実験原票", "運用登録 HOLD（原証拠用）"),
    ("LIBRARY", "ChatGPT Library", "本人への成果物受け渡し", "TRANSFER_ONLY（原証拠の運用登録とは別）"),
    ("SPACE", "ChatGPT Space", "管理台帳・研究文書", "DOCUMENT_READ_ONLY（確認済み対象のみ）"),
)
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
PENDING = {"UNREVIEWED", "NEEDS_RECHECK", "REGISTERED_FOR_USE"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def linked(s):
    # FILE_ATTRIBUTE_REPARSE_POINT / OFFLINE / RECALL_ON_OPEN / RECALL_ON_DATA_ACCESS.
    # Avoid opening matching objects: a provider may fetch remote bytes on read.
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 0x441400)


def clear_chain(path, missing_allowed=False):
    for part in (*reversed(path.parents), path):
        try:
            s = part.lstat()
        except FileNotFoundError:
            if missing_allowed:
                continue
            raise
        if linked(s):
            raise ValueError(f"リンク・再解析点・オンライン専用等は対象外: {part}")


def absolute(p):
    return Path(os.path.abspath(os.path.expanduser(p)))


def inside(a, b):
    try:
        a.relative_to(b)
        return True
    except ValueError:
        return False


def data_hash(path):
    # On POSIX do not open the final component if replaced with a symlink.
    clear_chain(path)
    pre = path.lstat()
    if linked(pre) or not stat.S_ISREG(pre.st_mode):
        raise ValueError("通常ファイルではありません")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) |
                 getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    def identity(s):
        return (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)

    # On Windows lstat and fstat can report different ctime values for one
    # stable file. Compare ctime only between observations using the same API.
    def unchanged(before, after):
        return identity(before) == identity(after) and before.st_ctime_ns == after.st_ctime_ns
    h = hashlib.sha256()
    with os.fdopen(fd, "rb") as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (identity(pre) != identity(opened) or
                (os.name != "nt" and pre.st_ctime_ns != opened.st_ctime_ns)):
            raise ValueError("検査直前に変更")
        bytes_read = 0
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            bytes_read += len(chunk)
            if bytes_read > opened.st_size:
                raise ValueError("ハッシュ計算中に容量変更")
            h.update(chunk)
        if bytes_read != opened.st_size or not unchanged(opened, os.fstat(stream.fileno())):
            raise ValueError("ハッシュ計算中に変更")
    clear_chain(path)
    if not unchanged(pre, path.lstat()):
        raise ValueError("検査中に置換")
    return h.hexdigest(), opened.st_size, opened.st_mtime_ns


def root_token(root):
    try:
        clear_chain(root)
        s = root.lstat()
        if not stat.S_ISDIR(s.st_mode) or not s.st_ino:
            return ""
        return f"{s.st_dev:x}:{s.st_ino:x}"
    except (OSError, ValueError):
        return ""


def directory_identity(path):
    clear_chain(path)
    s = path.lstat()
    return s.st_dev, s.st_ino, s.st_mtime_ns, s.st_ctime_ns


def inventory(root):
    files, errors, seen = {}, [], {}
    try:
        seen[root] = directory_identity(root)
        with os.scandir(root) as iterator:
            first = list(iterator)
    except (OSError, ValueError) as e:
        return "OFFLINE", {}, [str(e)]
    directories = [(root, first)]
    while directories:
        current, entries = directories.pop()
        for entry in sorted(entries, key=lambda e: e.name.casefold()):
            p = current / entry.name
            rel = p.relative_to(root).as_posix()
            try:
                clear_chain(p)
                s = p.lstat()
                if stat.S_ISDIR(s.st_mode):
                    seen[p] = directory_identity(p)
                    with os.scandir(p) as it:
                        directories.append((p, list(it)))
                elif stat.S_ISREG(s.st_mode):
                    digest, size, mtime = data_hash(p)
                    files[rel] = (entry.name, size, mtime, digest)
                else:
                    errors.append(f"{rel}: 未対応種別")
            except (ValueError, OSError) as e:
                errors.append(f"{rel}: {e}")
    for directory, before in seen.items():
        try:
            if directory_identity(directory) != before:
                errors.append(f"{directory.relative_to(root)}: 列挙中にディレクトリが変更")
        except (ValueError, OSError) as e:
            errors.append(f"{directory.relative_to(root)}: {e}")
    return ("PARTIAL" if errors else "COMPLETE"), files, errors


def validate(conf):
    if not isinstance(conf, dict) or not {"stores", "evidence"} <= conf.keys() <= {"stores", "evidence", "snapshots"}:
        raise ValueError("設定は stores / evidence が必要です")
    if not isinstance(conf["stores"], list) or not isinstance(conf["evidence"], list):
        raise ValueError("stores / evidence は配列にしてください")
    stores = {}
    for row in conf["stores"]:
        if not isinstance(row, dict) or not set(row) <= {"id","root","registration","registry_ref"}:
            raise ValueError("保存先の設定が不正です")
        sid = row["id"]
        if not re.fullmatch(r"[A-Z0-9_-]{1,32}", sid) or sid in stores:
            raise ValueError("保存先IDが重複または不正")
        if row.get("registration","UNREVIEWED") not in PENDING:
            raise ValueError("保存先の登録区分が不正です")
        if row.get("registration") == "REGISTERED_FOR_USE" and not row.get("registry_ref","").strip():
            raise ValueError("登録済み表示には中央台帳参照が必要")
        if row["root"]:
            absolute(row["root"])
        stores[sid] = row
    ids = set()
    for e in conf["evidence"]:
        if not isinstance(e, dict) or not {"id","store","path","repo","pr","head","tree","sha256","retain_until"} <= set(e):
            raise ValueError("証拠の設定に必須項目が不足")
        if not set(e) <= {"id","store","path","repo","pr","head","tree","sha256","retain_until","approval","receipt","verification"}:
            raise ValueError("証拠の設定に未知の項目")
        if not all(isinstance(v,str) for v in e.values()):
            raise ValueError("証拠の設定は文字列が必要")
        if not e["id"] or e["id"] in ids or e["store"] not in stores:
            raise ValueError("証拠IDが空・重複、または保存先が不明")
        ids.add(e["id"])
        p = PurePosixPath(e["path"])
        if p.is_absolute() or not p.parts or ".." in p.parts or "\\" in e["path"] or ":" in e["path"] or p.as_posix() != e["path"]:
            raise ValueError("証拠パスは保存先相対・POSIX区切りのみ")
        if e["sha256"] and not HEX64.fullmatch(e["sha256"]):
            raise ValueError("SHA-256は64桁の小文字16進数")
        if not HEX40.fullmatch(e["head"]) or not HEX40.fullmatch(e["tree"]):
            raise ValueError("HEAD/treeは各40桁の小文字16進数")
        if e["retain_until"]:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}",e["retain_until"]):
                raise ValueError("保持期限は YYYY-MM-DD")
            date.fromisoformat(e["retain_until"])
        if e.get("verification") and not e.get("receipt"):
            raise ValueError("再取得確認には受領票と検証記録が必要")
    return stores, conf["evidence"]


def compare(current, previous):
    return [(rel, "新規" if rel not in previous else "欠損" if rel not in current
             else "内容変更" if current[rel][3] != previous[rel][3]
             else "日時変更")
            for rel in sorted(current.keys() | previous.keys())
            if current.get(rel) != previous.get(rel)]


def status(e, observed, today):
    result, files, consecutive = observed
    row = files.get(e["path"])
    flags = ["保持期限到達"] if e["retain_until"] and date.fromisoformat(e["retain_until"]) <= today else []
    if result == "UNCONFIGURED":
        return "未確認", flags
    if result == "RECHECK":
        return "再確認が必要", flags
    if result == "OFFLINE":
        return "接続不能", flags
    if not row:
        if os.name == "nt" and any(rel.casefold() == e["path"].casefold() for rel in files):
            return "相対パスの大文字・小文字を再確認", flags
        return ("ファイル欠損" if result == "COMPLETE" and consecutive else "再確認が必要"), flags
    if not e["sha256"]:
        base = "未確認"
    elif row[3] != e["sha256"]:
        base = "内容不一致"
    else:
        # The tool does not perform an independent re-fetch; evidence references
        # are supplied by the operator and receive their own clearly scoped label.
        base = "再取得確認済み（外部記録）" if e.get("verification") else "保存済み（観測）"
    if result != "COMPLETE" or not consecutive:
        flags.append("再確認が必要")
    return base, flags


def collect(conf, state, source_config=None):
    stores, evidence = validate(conf)
    imported = snapshots.validate(conf.get("snapshots", []))
    state = absolute(state)
    clear_chain(state, True)
    roots = [absolute(x["root"]) for x in stores.values() if x["root"]]
    if any(inside(state, root) or inside(state.resolve(), root.resolve()) for root in roots):
        raise ValueError("台帳の保存先を棚卸し対象から分離してください")
    if source_config and (inside(absolute(source_config), state) or inside(absolute(source_config).resolve(), state.resolve())):
        raise ValueError("設定ファイルと生成物のディレクトリを分離してください")
    state.mkdir(parents=True, exist_ok=True)
    db = state/"inventory.sqlite"
    report = state/"index.html"
    marker = state/"EAM-N1.state"
    for path in (marker, db, report, state/"inventory.sqlite-journal", state/"inventory.sqlite-wal", state/"inventory.sqlite-shm"):
        clear_chain(path, True)
        if path.exists():
            s = path.lstat()
            if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                raise ValueError("台帳ファイルのリンク・特殊ファイルを拒否")
    if not marker.exists():
        if any(state.iterdir()):
            raise ValueError("初回の生成先には専用の空フォルダーを指定してください")
        with marker.open("xb") as f:
            f.write(b"EAM-N1\n")
    if marker.read_bytes() != b"EAM-N1\n":
        raise ValueError("生成先の識別情報が一致しません")
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript(SCHEMA)
        con.execute("BEGIN IMMEDIATE")
        result, diffs, allfiles, history = {}, [], [], []
        for sid, store in stores.items():
            if not store["root"]:
                result[sid] = ("UNCONFIGURED", {}, False)
                con.execute("INSERT INTO scans(store,root,observed,result,errors,root_identity) VALUES(?,?,?,?,?,?)",
                            (sid,"",now(),"UNCONFIGURED",'["接続試行なし／保存先を未設定"]',""))
                continue
            root = absolute(store["root"])
            previous = con.execute("SELECT id,root,result,root_identity FROM scans WHERE store=? ORDER BY id DESC LIMIT 1",(sid,)).fetchone()
            baseline = con.execute("SELECT root_identity FROM scans WHERE store=? AND root=? AND result='COMPLETE' ORDER BY id LIMIT 1",(sid,str(root))).fetchone()
            token = root_token(root)
            if token and baseline and baseline[0] != token:
                result_code, files, errors = "RECHECK", {}, ["同じパスの保存先の識別子が初回と異なる"]
            else:
                result_code, files, errors = inventory(root)
                if result_code != "OFFLINE" and (not token or token != root_token(root)):
                    result_code, files, errors = "RECHECK", {}, [*errors,"保存先の同一性を確かめられない"]
            observed = now()
            complete_same = bool(previous and previous[1] == str(root) and previous[2] == "COMPLETE"
                                 and token and previous[3] == token and result_code == "COMPLETE")
            if complete_same:
                was = {r[0]:tuple(r[1:]) for r in con.execute("SELECT rel,name,size,mtime_ns,sha256 FROM files WHERE scan=?",(previous[0],))}
                diffs.extend((sid, rel, code) for rel,code in compare(files,was))
            else:
                diffs.append((sid, "—", "比較なし（初回・対象変更・未完走）"))
            result[sid] = (result_code, files, complete_same)
            scan = con.execute("INSERT INTO scans(store,root,observed,result,errors,root_identity) VALUES(?,?,?,?,?,?)",(sid,str(root),observed,result_code,json.dumps(errors,ensure_ascii=False),token)).lastrowid
            con.executemany("INSERT INTO files VALUES(?,?,?,?,?,?)", ((scan,rel,*row) for rel,row in files.items()))
            allfiles.extend((sid,rel,*row) for rel,row in sorted(files.items()))
        history.extend(con.execute("SELECT s.store,s.observed,s.result,COUNT(f.rel),s.errors FROM scans s LEFT JOIN files f ON s.id=f.scan GROUP BY s.id ORDER BY s.id DESC LIMIT 100"))
    doc = render(stores,evidence,result,diffs,allfiles,history,imported)
    with tempfile.NamedTemporaryFile(dir=state,prefix="eam-report-",suffix=".tmp",delete=False) as fp:
        fp.write(doc.encode("utf-8"))
        name = fp.name
    os.replace(name,report)
    return report


def render(stores, evidence, observed, diffs, files, history, imported=()):
    esc = lambda x: html.escape(str(x), quote=True)
    def tab(headers, rows):
        return '<div class="scroll" tabindex="0" aria-label="表、横スクロール可"><table><thead><tr>'+''.join(f"<th>{esc(h)}</th>" for h in headers)+"</tr></thead><tbody>"+(''.join("<tr>"+''.join(f"<td>{esc(x)}</td>" for x in row)+"</tr>" for row in rows) or f'<tr><td colspan="{len(headers)}">該当なし</td></tr>')+"</tbody></table></div>"
    current = date.today()
    records = []
    deadlines = []
    for e in evidence:
        base, flags = status(e,observed[e["store"]],current)
        display = " / ".join([base,*flags])
        records.append((e["id"],e["repo"],e["pr"],e["store"],e["path"],display,e["head"],e["tree"],e.get("approval",""),e.get("receipt",""),e.get("verification","")))
        if e["retain_until"]:
            deadlines.append((e["retain_until"],e["id"],e["repo"],display))
    sha_n = Counter(f[-1] for f in files)
    names = {}
    for f in files:
        names.setdefault(f[2].casefold(),set()).add(f[-1])
    duplicates = [(f[0],f[1]," / ".join(([f"同一内容 {sha_n[f[-1]]}件"] if sha_n[f[-1]]>1 else []) + (["同名異内容"] if len(names[f[2].casefold()])>1 else [])),f[-1]) for f in files if sha_n[f[-1]]>1 or len(names[f[2].casefold()])>1]
    reg = [(sid,name,use,stores.get(sid,{}).get("registration","UNREVIEWED"),observed.get(sid,("未設定",))[0],note,stores.get(sid,{}).get("registry_ref","")) for sid,name,use,note in REGISTRY]
    listed={r[0] for r in reg}
    reg += [(sid,sid,"ローカル設定",row.get("registration","UNREVIEWED"),observed[sid][0],"—",row.get("registry_ref","参照未入力")) for sid,row in stores.items() if sid not in listed]
    filters = ('<div class="filters"><label>保存先 <select id="source-filter">'
               + '<option value="">すべて</option>'
               + ''.join(f'<option>{esc(sid)}</option>' for sid in sorted(stores))
               + '</select></label><label>ファイル名・相対パス <input id="file-filter" type="search" placeholder="例：議事録"></label>'
               + '<output id="filter-result" aria-live="polite"></output></div>')
    parts = [
        ("stores","保存先",tab(("ID","名称","用途","登録値（入力）","走査結果","中央の公開観測（2026-12-09）","入力した中央台帳参照"),reg)+'<p><a href="https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/29#issuecomment-7547870063">中央台帳の用途別確認記録</a></p>'),
        ("cases","案件別証拠",tab(("ID","リポジトリ","PR","保存先","相対パス","判定","HEAD","tree","承認参照","受領票","検証履歴"),records)),
        ("files","保存物",filters+tab(("保存先","相対パス","サイズ B","更新日時 UTC","SHA-256"),((sid,rel,size,datetime.fromtimestamp(mt/1e9,timezone.utc).isoformat(timespec="seconds"),sha) for sid,rel,_,size,mt,sha in files))),
        ("diffs","差分・異常","<h3>直前の棚卸しと比較</h3>"+tab(("保存先","相対パス","変化"),diffs)+"<h3>重複・名前衝突</h3>"+tab(("保存先","相対パス","観測","SHA-256"),duplicates)),
        ("retention","保持期限",tab(("期限（PC現地日付）","証拠ID","リポジトリ","観測"),sorted(deadlines))),
        ("history","棚卸し・検証履歴","<h3>外部検証参照</h3>"+tab(("証拠ID","受領票","検証履歴"),((e["id"],e.get("receipt",""),e.get("verification","")) for e in evidence if e.get("receipt")))+"<h3>棚卸し履歴（最新100回）</h3>"+tab(("保存先","日時 UTC","観測","項目数","読取エラー"),history)),
    ]
    if imported:
        parts.append((
            "snapshots", "Drive・Space一覧",
            "<p>入力した外部一覧の観測です。原バイトの再取得は別途確認します。候補は移行や削除を許可しません。</p>"
            + tab(("保存先","一覧状態","観測日時","一覧の既知サイズ B","使用量 B","上限 B"),
                  snapshots.capacity_rows(imported, files))
            + tab(("保存先","オブジェクトID","名前","サイズ B","一覧の SHA-256","証拠ID","案件","PR",
                   "保存日時","保持期限","受領票参照","外部検証記録参照","候補"),
                  snapshots.external_rows(imported, files)),
        ))
    nav=''.join(f'<a href="#{key}">{title}</a>' for key,title,_ in parts)
    summary = ''.join(f'<div class="metric"><strong>{n}</strong><span>{esc(label)}</span></div>' for label,n in [("走査ファイル",len(files)),("案件証拠",len(records)),("期限到達",sum(row[0]<=current.isoformat() for row in deadlines)),("差分・比較不可",len(diffs))])
    sections = ''.join(f'<section id="{key}"><h2>{title}</h2>{body}</section>' for key,title,body in parts)
    # Stage 0 operator flow: source selector and case-insensitive path query.
    # Data already lives in escaped static cells; no API or local server needed.
    script = """
const storeFilter = document.getElementById("source-filter");
const fileFilter = document.getElementById("file-filter");
const fileRows = Array.from(document.querySelectorAll("#files tbody tr")).filter(row => row.cells.length > 1);
function renderFiles() {
  const source = storeFilter.value;
  const query = fileFilter.value.trim().toLowerCase();
  let shown = 0;
  for (const row of fileRows) {
    const match = (!source || source === row.cells[0].textContent)
      && row.cells[1].textContent.toLowerCase().includes(query);
    row.hidden = !match;
    if (match) shown++;
  }
  document.getElementById("filter-result").textContent = shown + " / " + fileRows.length + " 件";
}
storeFilter.addEventListener("change", renderFiles);
fileFilter.addEventListener("input", renderFiles);
renderFiles();
"""
    return f"""<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Evidence Archive Manager｜中央保全台帳</title><style>
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:#eeeae0;color:#151f28;font:16px/1.65 system-ui,sans-serif}}
header{{background:#122637;color:#fff;padding:36px max(calc((100vw - 1160px)/2),24px) 26px;border-bottom:4px solid #c88a42}}h1{{font:700 clamp(1.65rem,4vw,3rem)/1.15 Georgia,serif;margin:12px 0}} header span{{color:#f2bc78;font-size:.89rem;letter-spacing:.08em}} header p{{color:#d5e3ed;margin:8px 0 0}}
main{{max-width:1208px;margin:auto;padding:22px 24px 48px}}nav{{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 16px}}a{{color:#234761;background:white;border:1px solid #c7c2b6;padding:8px 14px;border-radius:4px;text-decoration:none}}a:focus-visible,div:focus-visible{{outline:3px solid #c28239;outline-offset:2px}}
.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}}.metric{{background:#fff;border:1px solid #d1c9b8;padding:12px 16px;border-left:3px solid #967038}}.metric strong,.metric span{{display:block}}.metric strong{{font:700 2rem Georgia,serif}}
aside{{padding:12px 16px;background:#faf4e3;border:1px solid #d8cba7;margin-bottom:16px}}section{{background:#fff;border:1px solid #d1c9b8;padding:18px;margin:16px 0;scroll-margin-top:12px}}h2,h3{{margin:0 0 10px}}h3{{margin-top:10px}}.scroll{{overflow-x:auto;max-width:100%}}
.filters{{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin-bottom:10px}}.filters input,.filters select{{font:inherit;padding:4px 8px;max-width:100%;border:1px solid #9cabae;border-radius:3px}}.filters output{{color:#334d5f}}
table{{border-collapse:collapse;width:100%;font-size:.89rem}}th,td{{padding:8px 10px;text-align:left;vertical-align:top;overflow-wrap:anywhere;min-width:90px}}th{{background:#edf1f3;white-space:nowrap}}td{{border-bottom:1px solid #e9e9e4;max-width:230px}}
@media(max-width:560px){{header{{padding:22px 12px 18px}}main{{padding:14px 12px}}section{{padding:10px}}.metrics{{grid-template-columns:repeat(2,1fr)}}.metric{{padding:8px 10px}}nav a{{padding:6px 9px}}}}@media(prefers-reduced-motion:reduce){{html{{scroll-behavior:auto}}}}
</style><header><span>保全台帳 / 第1次試作・読取専用</span><h1>Evidence Archive Manager</h1><p>保存物・来歴・保持期限を一画面で確認。最後の表示更新: {esc(now())}</p></header>
<main><nav aria-label="台帳内の移動">{nav}</nav><div class="metrics">{summary}</div>
<aside><strong>ここで分かるのは棚卸し時の観測です。</strong> 保存先登録・承認・独立再取得は入力した根拠への参照であり、この画面は認定しません。接続不能・部分走査・初回・同一性未確認では「欠損」にしません。ローカル専用・機密。共有前に別資料へ必要項目だけ転記してください。</aside>{sections}</main><script id="operator-ui">{script}</script></html>"""


def demo():
    root = Path(tempfile.mkdtemp(prefix="eam-demo-"))
    a, b = root/"archive", root/"vault"
    a.mkdir(); b.mkdir()
    (a/"議事録.txt").write_text("Synthetic evidence\n",encoding="utf-8")
    (a/"同内容.txt").write_bytes((a/"議事録.txt").read_bytes())
    (b/"議事録.txt").write_text("Different synthetic evidence\n",encoding="utf-8")
    (a/"差分対照.txt").write_text("旧版\n",encoding="utf-8")
    sha = hashlib.sha256((a/"議事録.txt").read_bytes()).hexdigest()
    def e(eid, store, path, digest, **extras):
        return dict(id=eid,store=store,path=path,repo="synthetic/demo",pr="#1",head="a"*40,tree="b"*40,sha256=digest,retain_until="2027-12-09",**extras)
    conf = {"stores":[{"id":"ARCHIVE","root":str(a)},{"id":"VAULT","root":str(b)},{"id":"DETACHED","root":str(root/"not-mounted")}],
            "evidence":[e("D-001","ARCHIVE","議事録.txt",sha,receipt="demo-receipt-01",verification="demo-independent-readback-01"),e("D-002","VAULT","議事録.txt",sha),e("D-003","DETACHED","no.txt",sha)]}
    collect(conf,root/"state")
    (a/"差分対照.txt").write_text("新版\n",encoding="utf-8")
    return collect(conf,root/"state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo",action="store_true"); group.add_argument("--config",type=Path)
    parser.add_argument("--state",type=Path); parser.add_argument("--no-open",action="store_true")
    a = parser.parse_args()
    try:
        if a.demo and a.state:
            raise ValueError("デモは独立した一時領域を使用します")
        if a.demo:
            report=demo()
        else:
            if not a.state:
                raise ValueError("--config には --state が必要です")
            report=collect(json.loads(a.config.read_text(encoding="utf-8-sig")),a.state,a.config)
        print(report)
        if not a.no_open and not webbrowser.open(report.as_uri()):
            print("EAM: ブラウザーを自動で開けませんでした。上に表示したHTMLを開いてください。", file=sys.stderr)
            return 3
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as e:
        print(f"EAM: {e}",file=sys.stderr); return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
