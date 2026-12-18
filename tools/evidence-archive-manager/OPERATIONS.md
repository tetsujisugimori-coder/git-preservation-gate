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

## 第13次の確認方法

本人用台帳を読み込むと、正式保全票、存在、取得、比較元に対する同一性、形式、来歴、分類、認定、復元、独立審査、自動照合、保持と照合期限を項目別に表示する。自動照合がHOLDなら、確認が必要な識別記録と次の操作を表示する。本人用出力は所有者の管理領域で開く。配布版生成の `--public` には公開用の合成台帳を渡す。

```text
python operations.py ops-example.json EAM-13-Preview.html --as-of 2026-12-13 --public
python -m unittest test_operations test_intake test_media_probe
python benchmark_intake.py --trials 20
```

保全受付の `intake.py` は合成対照で対象決定、保存、別担当受領、状態再照合と重複防止を確認する。事前評価には対象、認定・許可の版、領域、実効権限、容量、保持、原物識別子が必要。正式保全は発効済み規約、運用上の受領票と別担当の確認に基づく。故障領域の比較は事業者、アカウント、端末・媒体、ファイルシステム、同期、資格情報と接続状態を使う。観測が足りない原因はUNKNOWNとして残す。

物理候補の合成試験は、本人が指定した承認済みテスト用親ディレクトリーでのみ実行する。下記の `PROBE` は create が返した新規テストフォルダー、`RECEIPT` は別媒体の承認済みテスト領域に保存した比較用の受領票を指す。対象媒体の識別・接続解除・再接続は実機担当が記録する。OSデバイス番号・アクセスモードのみで実効ACLや別故障領域を推認しない。

```text
python media_probe.py create TEST_PARENT
python media_probe.py check PROBE RECEIPT
```

## 台帳の書き出しと世代の確認

生成時に `--ledger` を指定すると、ブラウザー内で操作中の台帳をJSONとして書き出し、同じ固定記録に対して読み戻せる。`--public --ledger` では、ブラウザーに埋め込む元データも合成版用の検査を通る。受付の読戻し機能は合成原本のバイト・サイズ・SHA-256をその場で確認する。ブラウザー内の受付確定は手動のJSON書き出しと読戻しを前提とする。

同一マシンのローカル領域で継続的に世代を管理する場合は、任意で下記の操作を使う。既存台帳は新規DBに読み込み、新規候補を別ファイルで編集してから確定する。

```text
python ledger.py --db trial.sqlite initialize ops-example.json
python ledger.py --db trial.sqlite checkout candidate.json
python ledger.py --db trial.sqlite commit candidate.json
python ledger.py --db trial.sqlite inspect
python ledger.py --db trial.sqlite export isolated-restore.json --generation 1
```

`checkout` の候補には元の世代番号とSHA-256が入る。`commit` は確定トランザクション内で両方を再確認し、競合時は元の候補ファイルを残す。別DBの旧台帳JSONを読み直す場合は新規DBへ `initialize` する。候補JSONの `catalog` 部分を意図的に書き換えられるため、証拠の由来や承認は受領票と正本で確認する。SQLiteファイルを複数端末で同期した場合の保証は別途検証する。
