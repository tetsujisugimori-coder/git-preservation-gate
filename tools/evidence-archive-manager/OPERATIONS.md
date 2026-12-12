# EAM運用画面

容量・定期照合・案件・レビューの受領記録をまとめる、読取専用の単体HTML。Python 3.11以上で合成例を生成できる。

```text
python operations.py ops-example.json EAM-operations.html --as-of 2026-12-12
python operations.py existing-n3.json EAM-owner.html --n3 --as-of 2026-12-12
python operations.py operations-owner.json EAM-owner.html --workbench review-owner.json --as-of 2026-12-12
```

Windowsは `START-EAM-OPERATIONS.cmd` を開くと合成例を生成して既定ブラウザーで開く。本人用の入力・出力は別フォルダーに保管する。iPhoneには生成済みの単体HTMLを渡し、「ファイル」から開いたビューとSafariで開いたビューの結果を試験票に分けて記録する。認証済みの復元リンクを開くときだけ外部サービスへ遷移する。

## データと評価

- 運用入力の `schema` は `eam-operations-1`、`mode` は `owner` または `synthetic`。対象の配列と項目は [合成例](ops-example.json) を参照。出力先は新規パス。古いN3ファイル、受領票、研究用JSONは元のまま保持する。
- 証拠・受領票・独立照合・用途別認定をIDで結ぶ。定期照合、復元、容量、期限、障害は別レコードとして履歴を保持する。端末、媒体と故障領域、論理保存領域を区別する。新しい認定条件の差分は `conditions` の版、影響案件は認定詳細で確認する。
- 正式状態は承認済み台帳由来の状態と根拠参照を必要とする。チェックは受領票・版・範囲の矛盾による降格に使う。CI・技術・独立審査・受入・公開では、ケースのHEAD/treeと同じ版に属する承認済み記録を使う。
- 台帳に記載した原バイトの検査は、各受領票と担当記録で実行する。画面上の「検証記録の状態」は入力に基づく。判定に使う容量観測を日付で絞り、以前の観測は履歴に留める。
- `--n3` は旧記録を参照表示へ取り込む。`--workbench` はPR #55のv1 JSONから案件を追加する。旧台帳の状態だけで認定・長期保全・技術をPASSと推認しない。照合・復元期限の更新は、次に取り込む受領票または新しい運用スナップショットへ記録する。
- 公開配布ZIPには `ops-example.json` 由来の画面だけを入れる。本人用の画面と台帳は承認済み非公開領域に保存する。

## 試験

同じディレクトリで `python -m unittest test_operations` を実行する。ブラウザー試験は既存のPlaywright環境で `node ops-browser.cjs` と `node ops-browser.cjs "" webkit`。出力ファイルの表示を確認する場合は第1引数にHTMLのパスを指定する。規約・運用手順は [標準保全手順の管理Issue](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31) を参照。
