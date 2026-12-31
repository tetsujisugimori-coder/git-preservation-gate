# 中央EAM・SRL 第49次の隔離移管 API

SRL [Draft #50 の固定契約](https://github.com/tetsujisugimori-coder/storage-reliability-lab/blob/c7f5b35b6bdaff7faeb3d6f3e700a7924c7ecc27/research/eam-transfer-preflight/TRANSFER-CONTRACT.md) で、既存N3隔離Registryの移管処理に接続するためのWindows用実装です。中央N3カタログは schema 3、開始時に固定版 `97b67bc5d6638701168fb7302b1a1b7342284e0f` の12ファイルを照合します。

## 既存部品との接続

| 資産 | 今回の接続 |
| --- | --- |
| N3固定カタログと第45次配信契約 | 無改変のN3 CLIでカタログを検証。第45次の配信票検証を使い、現行版・配信内容の指紋・期限・案件HOLDを中央取引中に照合 |
| 第42〜46次の隔離Registryと状態遷移 | 元のSQLiteファイル形式、要求表、世代加算、5段階の遷移、既存受領票を使用。同じSQLite内に第49次の資格・制御・採用・観測の各表を追加し、確定要求行にSRL確定票を添付 |
| 第47次隔離N3 | 既存Registryを優先。必要な書込み検証は読取り専用SQLiteバックアップから作る隔離スナップショット上で行う。スナップショットに合成試行用の宛先・epoch・資格を設定 |
| SRL第48次 | 固定候補の要求検証・確定票検証・連鎖照合と送信前ジャーナルを使用。中央のHTTP経路でそのクライアントを実行 |
| 中央の外部照合研究 | 世代・epoch・確定票の外部照合、単独・部分巻戻りと同時巻戻りの区別を継承。初回FAILを別に保管。 [#66](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/66) · [#70](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/70) · [#83](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/83) |

旧台帳の物理copy状態は受領・復元中もSTAGEDです。応答の宛先状態は、そのcopy行と移管行、担当主体、確定票を照合した状態です。ACTIVATEDは元RETAINED・先ACTIVEを同時確定します。通常の合成試行と既存Registry由来のスナップショットは元ACTIVE維持です。専用合成プロファイルの `--promote` のみ5段階目を許可します。

## 接続契約 v1

| 操作 | HTTP | 入力・資格 | 結果 |
| --- | --- | --- | --- |
| execute | `POST /v1/execute` | SRL固定 `command`、操作資格 | 200 `{"status":"COMMITTED","receipt":{...}}` |
| lookup | `POST /v1/lookup` | 同一 `command`、試行内有効資格 | 200 確定票、または `{"status":"UNKNOWN"}` |
| readback | `GET /v1/readback` | 監査資格 | 200 履歴、世代、epoch、確定票指紋、採用票、両コピー状態、SQLite整合性、外部照合状態 |

`127.0.0.1` に限定します。Bearerは本人限定領域にある該当資格ファイルの値です。POST は `Content-Type: application/json`、BOMなしUTF-8推奨、上限16 KiB。URL・ヘッダー・値は公開Issueへ記録しません。401は資格が欠ける場合、403は不適格・失効、400は形式不正、409は新規確定の停止・競合です。JSONの拒否は `{"status":"HOLD","reason":"..."}`。503や通信途絶で結果が取れない場合は元要求ID・同じ内容でlookupします。

`command` は `request`、`state`、`previous_request`、`previous_receipt`、`expected_generation`、`plan` を持ちます。先行段階の要求ID・指紋、現行世代、採用票の試行・結合項目が一致する場合に次の段階を送ります。同一要求の再送は現在の資格・主体を確認して元の票を返します。照会・再送時に保存済み結果を再発行しません。別内容・別主体の再送は拒否します。送信前にSRLのジャーナルを確定し、後段の送信前に先行段階すべてを直接再照会します。照会がUNKNOWNの要求は業務上停止し、別IDで作り直しません。

| 役割 | 確定または照会 |
| --- | --- |
| custodian | REQUESTED |
| copier | COPIED。既存保存観測の担当 |
| receiver | RECEIVED。保存担当から分離 |
| restorer | RESTORED。保存・受領担当から分離 |
| supervisor | ACTIVATED。先行担当から分離 |
| auditor | 読戻し・照会。遷移担当から分離 |

確定主体IDで分離を検査します。異なる資格を持つ同一主体の後段操作も拒否します。実行資格は中央の同じ取引境界で確認し、最終確定直前に資格、時刻、版、HOLD、観測の鮮度を再検査します。合成資格の標準有効期間は起動準備時から3600秒。設定値は30〜7200秒。管理CLIの `revoke` は資格参照を指定し、`stop` は新規確定を停止します。

## 既存保存版の採用

採用票 `central.n3-adoption/1` は、原物来歴・証拠ID、SHA-256・123 B、旧試行・旧配信版・既存保存作成要求、固定object/revision、保存先認定・保持責任・期限、既存の保存／取得／復元の原票参照を、新試行・現行配信版と指紋・Registry・epoch・担当・採用根拠に結び付けます。旧観測時刻、現在の照合時刻と期限、採用・正規確定の発行時刻を区別します。採用票は固定内容の指紋で参照し、既存の保存観測のIDや主体の差替えを拒否します。既存観測の取得・復元に主体の重複があっても歴史として保持し、後段の確定には別主体の復元と読戻し根拠を要求します。

合成ランタイムは固定された観測・バイトをローカルで検証します。認定Driveの実物を扱う試行はHOLDで、出荷コードは実採用の新規確定を拒否します。工程Dに向けて、認定・保持、版固定と読取り方法、新たな照合の鮮度、操作主体と原票参照を中央の信頼経路で確認する必要があります。第47次の版管理UI観測とDrive APIの原バイト取得は別々に扱います。Drive公式文書では `revisions.get` にobject/revisionを指定でき、blobの旧版原バイト取得には保持指定の要件があります。実版での到達性と提供者保証は別途確認します。 [Driveのリビジョン管理](https://developers.google.com/workspace/drive/api/guides/manage-revisions) · [Driveのダウンロード](https://developers.google.com/workspace/drive/api/guides/manage-downloads)

## 起動と再開

Python 3の標準ライブラリを使用。依存ファイルは `dependencies.json` と全バイト照合します。Windows PowerShellで、本人限定の作業票にある3つの既存依存ディレクトリを `STAGE49_RESEARCH`、`STAGE49_SRL_LOCAL`、`STAGE49_SRL_FIXED` に設定します。固定N3の12ファイルのフォルダーを `$upstream`、新規の隔離作業領域を `$runtime`、既存の別ディレクトリにある未作成ファイルを `$witness` に設定します。既存の隔離Registryから開始する場合は `init` に `--pilot $oldIsolatedRuntime` を追加します。

```powershell
python -X utf8 -B runtime.py init --runtime $runtime --witness $witness --upstream $upstream
$db = Join-Path $runtime 'registry.sqlite'
$audit = Join-Path $runtime 'auditor.token'
python -X utf8 -B http_api.py --registry $db --witness $witness
```

プロセスが出力するループバックポートと `connection.json` の試行planを使います。付属の `srl_http.HttpAuthority(port)` をSRL固定 `TransferClient` に渡し、SRL候補のモジュールフォルダーをPythonの探索パスに含めます。監査担当は初回readbackの世代で最初の要求を作り、段階ごとに実施担当の資格に切り替えます。

```powershell
python -X utf8 -B runtime.py reflect --registry $db --witness $witness --token $audit
python -X utf8 -B runtime.py witness-read --witness $witness
python -X utf8 -B runtime.py stop --registry $db
python -X utf8 -B runtime.py revoke --registry $db --reference $qualificationRef
```

各中央確定後に保管担当が `reflect` を実行し、監査担当は別プロセスで `witness-read` を実行します。最新のreadbackとRegistry、epoch、世代、指紋を照合します。復旧時は同じDBと外部照合点を指定してHTTPプロセスを再起動し、readbackと元要求によるlookupから再開します。合成試行の明示的HOLDは、資格・版・照合点を点検したうえで管理CLIの `resume` を使えます。実試行のHOLD解除には使えません。

## 外部照合点と限界

- 中央確定 → 別ファイルの外部照合点に世代を追記 → 保存先から直接読戻し → 一致確認 → 次段許可。照合点の同世代再送は同一内容に限り冪等です。
- 外部反映未完了でも保存済み中央票を同一要求で照会できます。照合点が後ろなら `PENDING`、読めなければ `UNAVAILABLE`。台帳が外部点より古い場合やepoch・履歴指紋が違う場合は停止。未確認の状態で後段を確定しません。
- 同一ホストで別ファイル・別プロセスの順序と復旧を検証しました。実保管先は、中央DBとSRLジャーナルから独立して復旧でき、保管担当と直接読戻し権限が指定されたものを選びます。独立SSDなら接続・保管・障害時の復旧を点検します。認定Driveなら照合点の新規世代を書ける別領域と、中央復元を経由しない版指定読戻しを点検します。今回の既存試料の保存版に新たな書込みは不要です。
- 台帳とSRL記録が戻って外部点が残る場合は検知できます。三点が同じ古い時点に戻る場合や、新確定が外部に反映される前に確定を含む全記録が失われる場合は、この照合点だけでは判定できません。SQLiteの耐久性は実行環境のストレージと同期処理にも依存します。 [SQLiteの原子的コミット](https://sqlite.org/atomiccommit.html)

## 再実行

`STAGE49_UPSTREAM` に固定N3のフォルダーを指定し、書込み可能な作業ディレクトリを現在位置にして実行します。

```powershell
python -X utf8 -B -m unittest discover -s <eam-stage49 の配置先> -v
```
