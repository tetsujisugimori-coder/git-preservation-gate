# Evidence Archive Manager N1（読取専用試作）

Windows で展開し、Python 3.10+ と `py` ランチャーがある端末で `START-EAM.cmd` を開くと、合成デモの台帳をブラウザーで開きます。Python 以外の依存・インターネット接続・サーバーは不要です。携帯幅の表示は同一HTMLのローカル表示を想定し、配信・第三者共有は行いません。

デモは起動ごとに新しい一時領域を使います。棚卸し履歴を継続するには、指定フォルダーの棚卸しで同じ設定ファイルと `--state` を使用してください。ブラウザーが自動で開かない場合は、コマンド画面に表示した `index.html` を開けます。Windowsでは記録パスの大文字・小文字だけが実際のファイル名と異なる場合、欠損を断定せず表記の再確認を表示します。

## 指定フォルダーの棚卸し

```powershell
py -3 .\eam.py --config .\my-config.json --state "$env:LOCALAPPDATA\EAM-N1"
```

1. `example.config.json` を別名でコピーし、許可された対象フォルダーだけを設定。初回は合成試験用フォルダーで試してください。
2. `--state` に棚卸し対象とは独立した、現在の利用者だけが使う別の空フォルダーを指定してください。設定ファイルも `--state` の外へ置きます。
3. SQLite と HTML にはファイル名・日時・ハッシュ・来歴が含まれます。本人限定で管理し、公開リポジトリに入れないでください。
4. 同じパス、保存先ID、OSのディレクトリ識別子の連続した完全走査を比較します。不達・部分走査・未設定を挟んだ場合は比較や欠損の断定を行いません。別ディレクトリを同じパスに配置した場合は再確認を表示します。意図した移行後は事前確認の上、別の空フォルダーへ新しい台帳を作成してください。OSの識別子は運用上の観測であり、媒体の恒久ID・NASバックエンドの同一性を保証しません。

識別子は案件・承認・保持期限の記録であり、ハッシュ同一でも証拠IDは独立。受領票・検証履歴欄は既存台帳への**文字列参照**で、HTMLから外部アクセスしません。「再取得確認済み（外部記録）」は外部検証記録の申告と現地ハッシュの一致を表示するだけで、EAM自身の独立確認ではありません。登録値にも同じ制限があり、台帳参照を入力しても適合認定しません。

走査にはディレクトリの読取権限・ファイルの読取権限が必要です。リンク、Windows再解析点、オフライン・読み込み時取得の属性付きファイルを走査せず、読取エラーや走査中のファイル変化の検出時は部分走査にします。複数プロセスによる出力フォルダーの同時利用、走査中に他者が対象を置換する領域、読み取り時間保証、NAS障害中の厳密な可用性判定は対象外。OSのメタデータ更新（アクセス時刻など）はOSの設定に依存します。

工程Nは観測ツールです。保存先非共有・保持・適用版・保存成功・証拠復元・正式受入を自動保証しません。第1次の中央観測台帳、#28（原物と所在）、#29（アクセスと完全性の分離）、#34/#35（元受領票と追記履歴の分離）に基づき、追加の保存・削除・移動・上書き・ACL変更は行いません。Stage 0 の保存ZIP（20,787 B、SHA-256 `8cd6fa207f0cd9f79fdaf7634e4cb387c37df397f5115a3db9838b54102df153`）を読み戻し、来歴とバイト列の分離、直前の完全走査条件、読み取った実バイト数と取得前後の同一性照合、保存先＋ファイル名の絞り込みを継承。NodeのHTTPサーバー・旧SQLiteをそのまま転用せず、同等の操作をPython標準ライブラリとローカル静的HTMLで行います。旧台帳の自動移行はありません。

```bash
python -m unittest -v test_eam.py
```

中央台帳正本： [公開用保存先共通台帳](../../docs/v0.4.0/registry.md)。表示用の設定入力は正本の登録権限を持ちません。

2026-12-09時点の公開用途別観測は [Issue #29 の中央台帳](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/29#issuecomment-7547870063) へ。Archive/Vaultの原証拠運用はHOLD、Libraryは受け渡し限定、Spaceは確認対象の文書読取限定。HTMLはこの時点の観測を表示し、最新の承認は正本を確認します。

## N2 候補　Drive・Spaceの読取専用スナップショット

既存の設定JSONに任意の `snapshots` 配列を追加できる。未指定ならN1と同じ。各要素の `store` は DRIVE または SPACE、`observed_at` はタイムゾーン付きISO日時、`status` は COMPLETE／PARTIAL／OFFLINE／NOT_TESTED。各保存先は一観測のみ。列挙対象とページ継続を確認してから COMPLETE を記録する。容量の `used_bytes` と `limit_bytes` は非負整数または null。アカウント使用量と一覧の既知サイズ合計を別表示する。

`files` は `object_id`、`name`、`size`、`sha256` の一覧。サイズ未取得は null、ハッシュ未取得は空文字。必要なら `evidence_id`、`repo`、`pr`、`saved_at`、`retain_until`、`receipt`、`verification` を追加できる。Driveは所有者の取得した一覧とメタデータをマッピングし、Spaceは所有者が確認した証拠索引を転記する。名前は表示に使い、同名オブジェクトはIDで区別する。OFFLINEとNOT_TESTEDは当回の一覧を空にする。過去の台帳は入力の管理者が保持する。

N2はJSON取込み方式。Drive/Spaceへ通信せず、元ファイル操作は行わない。確認済みの外部検証記録は参照を表示する。候補表示は入力の観測に基づく。Spaceの証拠IDとサイズ・SHA-256が揃ったものを移行検討候補とする。公開リポジトリに実ID・私的容量・設定JSON・生成HTMLを送信しない。合成例は `example.snapshots.json`。

```sh
python eam.py --config example.snapshots.json --state ./eam-demo-n2 --no-open
```

## N3 試作　本人用の容量・保全台帳

Windowsでは展開後に `START-EAM-N3.cmd` を開くと合成デモを表示する。Python 3.10以上と `py` が必要。N2の既存のフォルダー走査は `START-EAM.cmd` で利用できる。N3は別の新規出力フォルダーにHTML、JSON、CSV、下書き受領票を出力する。

```powershell
py -3 .\catalog.py --input .\my-catalog.json --out .\EAM-N3-20261210 --no-open
```

[合成例](example.catalog.json)を別名でコピーして始める。N2の外部スナップショットJSONを指定すると、外部一覧のサイズ・ハッシュ・来歴参照を取り込む。原バイト取得・認定・移行は元データの手作業で確かめ、N2一覧から推定しない。直接観測として入力する場合は観測記録の参照を指定する。接続不能の保存先では過去の欠損申告による現時点の欠損表示を避ける。独立照合・復元は外部記録の参照を表示する。

GitHubの設計原則と用途別台帳を正本として使用する。HTMLは本人限定で保管し、携帯用画面も本人の取得経路で閲覧する。HTTPサーバーや公開用成果物の自動配置は不要。容量はアカウントの使用量と、登録済みファイルの集計を分ける。複数コピーを含む集計であり、見込容量行の実現には案件ごとの個別承認が必要。

### 保存機器の追加・交換

`devices[].device_id` はPC・NAS等、`media[].media_id` は内蔵・外付けSSD等、`stores[].store_id` は論理保存領域を識別する。媒体の機器参照・保存先の媒体参照は任意。ドライブ文字やマウント先は来歴を持つ任意の `locator` とし、同一論理領域の名前変更はIDを維持する。交換・廃止は旧領域を `RETIRED` で残し、別IDのコピーと移行履歴を登録する。バックアップは `backup_of` から同じ証拠の元コピーへ参照する。オフラインは所在未確認として表示する。

次段階では各保存先のアダプターが schema 3 の観測スナップショットを出力する。保存先名、OS、ローカルパスはアダプター入力に留め、カタログの識別キーに含めない。各新規経路の認定は共通台帳で行う。自動削除・上書き・移行を行うコマンドは設けていない。

## 容量・取得期限・照合履歴（BA–BR）

既存の `schema: 3` を使用します。従来のカタログとN2スナップショットを読み込めます。
`routes` と `recognitions` は、経路の観測・中央台帳の判断を転記する欄です。
同じ保存先と用途には現行判定を1件だけ置き、旧判定は中央台帳の履歴で保持します。受領票の登録や技術照合によって正式認定・実運用許可は発行されません。

- `store_id` は保存領域、`media_id` は物理媒体、`device_id` は端末です。
  VaultとArchiveが同じ媒体にある場合は同じ `media_id` を使います。
  Linux PCや外付けSSDは、認識前なら `lifecycle: CANDIDATE` と `state: NOT_CONNECTED` を指定します。
- `limit_bytes`・`used_bytes` が得られなければ省略または `null` とします。
  `capacity_scope`・`capacity_method`・`observed_at` で観測範囲を、`next_check_on` で次回確認日を記録します。
  コピー記載量は台帳にあるサイズの和です。論理量は同じ案件内の証拠IDを1回数えます。保存先全体の物理使用量は保存先の計測値です。
- 原票には `repository`・`contract`・`issue_pr`・`head`・`tree`・`run`・`attempt`・`job`・`route`・`classification`・`policy_version`・`zip_crc_ref` を付けられます。
  原ログは `ORIGINAL`、抽出・再生成は別の証拠IDで `DERIVED`、一時配布は `TEMPORARY` とし、案件の分類を保持します。
- `retrieve_by`・`source_expires_at`・`last_restored_at` はタイムゾーン付き日時、`retain_until`・`next_check_on` は日付です。
  取得期限・原本失効はタイムゾーンを含む日時で比較し、当日でも指定時刻を過ぎると期限超過になります。

### 追記型照合台帳

単一端末上の本人管理ディレクトリにSQLiteを置きます。同期フォルダー、ネットワーク共有、複数PCからのDB直接書込みは今回の実証範囲外です。
受領票の初回登録時に別の信頼できる経路で保持したSHA-256を指定します。旧受領票はそのまま保持してください。
合成保存に既存の `tools.evidence_handoff.handoff demo` を使えます。Driveやクラウド成果物の取得は、承認済みの取得経路または受け渡し基盤を使います。

```
python journal.py --db private.sqlite register receipt.json --pin <受領票原bytes SHA256>
python journal.py --db private.sqlite inspect <copy_id>
python journal.py --db private.sqlite append --copy-id <copy_id> --operation-id <new-id> --generation 0 --pin <受領票SHA256> --actor <照合担当> --session <セッションID> --store-id <保存先ID> --object-id <対象ID> --route <直接取得経路> --source <元の原物> --retrieved <直接取得物>
python catalog.py --input private.catalog.json --journal private.sqlite --no-open
```

`eam-receipt-1` 形式の必要項目は `journal.py` の `TEXT` に列挙した項目、`schema`、`head`、`tree`、`size`、`sha256` です。
新形式への転記時は、原票への参照、分類、実行ID、元の受領票のSHA-256、期限を案件台帳に保持します。既存の `level2-synthetic-receipt-1` と旧受領票の書換えは不要です。
`append` の `PASS` は入力2ファイルの全バイト照合です。直接取得の来歴、CRC試験、担当・資格情報の独立性、案件受入は別の観測として記録します。
取得不能時はファイルの代わりに `--observation` で記録します。競合した操作は `CONFLICT` として保持されます。
同じ操作ID・同じ要求の再送は既存結果を返します。再照合は最新世代を読んで新しい操作IDを使います。
台帳のリポジトリ・案件契約・HEAD・tree・対象ID・サイズ・ハッシュが受領票と一致した照合履歴を表示します。旧カタログに契約やリポジトリがない場合は、原票で確認してから転記してください。
合成デモのHTMLはブラウザーで直接開けます。本人用HTMLやCSVには識別子が入るため、公開用HTMLの生成には合成または公開可能な入力を使ってください。

### BS–CDの成果物カードと物理保存領域

成果物カードには、プロジェクト・保存先・保持期限・照合の絞り込みがあります。照合済み表示には直接取得の根拠、サイズ・SHA-256、最終照合日時が必要です。原票または取得のURLはHTTPSの本人用リンクを台帳に指定します。HTMLを共有すると入力した値も共有されるため、共有するプレビューは合成台帳から作成してください。

任意の `volumes` は `volume_id`・`media_id`・`state` で登録します。区画、ファイルシステム、接続、実効・使用・空きバイト、観測・復元日時を入力できます。保存領域は `volume_id` を参照可能です。既存の端末・媒体・保存領域はそのまま読めます。容量の根拠は実測・登録・推定・不明から記録します。
