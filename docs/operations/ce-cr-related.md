# CE–CR補足｜横断HOLD、証拠の信頼性、研究連携

2026-12-11 JST、Work Cloud上の別実行担当が、委任内容CN/CP/CQについてGitHub PR・Issue・Actionsメタデータを読取り確認した。固定treeは第7次に直接読んだ3件とOrchestration固定レビューを参照し、4件の現行HEADとの一致を今回再確認。原物の転送・再取得、CI再実行、権限変更、GitHubへの投稿は実施していない。

## CN｜HOLD台帳の再評価

4案件とも公開参照のPR状態はOpen・Draft・未マージ。正式採用済みのDrive非機密一時受け渡しは、これらの重要原証拠に適用しない。同一所有者資格情報の別担当直接取得の用途限定承認も一時受け渡しの範囲に従う。[第7次承認記録](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/29#issuecomment-7620348619)

| 案件 | 現行固定HEAD / tree | 既存観測の再利用 | 残件と次の判断 |
|---|---|---|---|
| [城郭パーツ #96](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96) | `c7c31d32a4364460fea07395b45d310b4e0bf023` / `df174a0e9c91ba580a9c116731df59cd0a658c8a` | 既存20ワークフロー・36ジョブ成功。原ZIP56件、1,269,199,054 Bは保管・独立再取得済みの記録あり。 | **HOLD**。現環境の実効アクセス、1年以上の運用保持、独立故障領域からの復元、設計原則の制定判断。文書追加候補AN–AZはこの固定版への変更や正式制定を意味しない。[保全記録](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96#issuecomment-7550679828)・[追記候補](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96#issuecomment-7618325806) |
| [Historical Source Atlas #78](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78) | `04bd3ae4eaa07e46ae604071f51ee5262df23d3a` / `0be03833886880bdcb374c1d9bfa937b1ee3f70d` | 固定史料・技術限定PASS、正式3/3。既存監査でCI原ZIP 325,366,361 Bの全バイトとCRC 2,256件照合。 | **HOLD**。認定先、実効アクセス、運用保持、原ログZIPとrun/attempt/HEAD/treeの結合、巻第十の公開承認。別系列の回帰14/16 FAILを保持。[独立監査](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78#pullrequestreview-6231968108)・[受入審査](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78#pullrequestreview-6272496447) |
| [Orchestration #26](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26) | `d11c06bb3b59426e8a9e4c6bf715c5fed80c0066` / `26168a1eaabc2cbc4e5cb8a70f292adff4a606cc` | 固定版合成限定PASS。正式2ワークフロー・Ubuntu/Windows計4ジョブ成功。初回原物2本123,555 B、修正後ログと診断188,498 Bは既存照合。PR本文は旧HEADを記すため固定再審査を参照。 | **HOLD**。認定先、実効アクセス、1年運用保持。B5 0/56・未承認、エージェントマージ禁止、旧FAIL/SKIPは継続。[固定再審査](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#pullrequestreview-6287255978) |
| [Memo-Nexus #473](https://github.com/tetsujisugimori-coder/memo/pull/473) | `71880357178a121e9f3a80d761d20e952a32d470` / `ce588ca545a171396e84081a53a00c0e68b43f3e` | 合成限定PASS、[正式run 48614451458](https://github.com/tetsujisugimori-coder/memo/actions/runs/48614451458) 第1回4/4。Artifact 4件、4,715,293 B、確認時点で未失効。後続 #477 は親版の成果物原ZIPの直接再取得・独立全バイト照合を記録。 | **HOLD**。対象runの一括原ログZIP、認定長期保全、Windows通常Edge・実NTFS・外部媒体、日常利用、Draft解除、マージ、公開。後続の救済試作や他runの成功を転用しない。[追加審査](https://github.com/tetsujisugimori-coder/memo/pull/473#pullrequestreview-6287049979)・[#477](https://github.com/tetsujisugimori-coder/memo/pull/477) |

既存 [横断HOLD台帳](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/main/docs/v0.5.0/holds.md) の照合差分は以下のとおり。

| 項目 | 現況と処置 |
|---|---|
| 山中城 #68/#92/#95 | GitHubでは各旧固定HEADでDraft継続。#68の旧比較原ZIP未回収、#92の修正候補の同期・正式CI、#95の正式CIと実機範囲を引き続き個別確認。 |
| 城郭パーツ #92/#98 | 旧固定HEADでDraft継続。#92の既存CI一部FAIL・初回CADの再取得BLOCKED、#98の正式CI・実効取得・保持を個別確認。 |
| Loading Museum #105/#106、Intelligence UI #118/#121、Calculator Memo #147 | 旧固定HEADでDraft継続。既存の正式／合成成功と、実機・実効アクセス・保持・本番制約を個別に扱う。 |
| Intelligence UI #111 | マージ済み。旧案件の限定受入記録を維持し、実AI・実機の承認は別。 |
| WebKit #31/#32 | #31は旧固定HEADでDraft。#32は旧 `93ffc1d8` から `692d58efb5c89a9e2652e9f0e627cd2f10671e44`／tree `fe669bb94711b470a2a8cef321269e3df3b4a8fe` へ更新。合成・オフライン限定PASS、正式0件、P2-01 OPEN、現場回収・T5・マージHOLDを固定レビューで確認。旧原ZIP・旧審査を新HEADに転用しない。[現行独立審査](https://github.com/tetsujisugimori-coder/webkit-compatibility-lab/pull/32#pullrequestreview-6286823650) |
| 中央EAM #41/#47/#49 | #41（`0bd6c05b`）はマージ済みとAPIで確認。旧台帳の「Draft／未マージ」表記の修正候補。#47/`07209d34`・#49/`9bfce620` はDraft・未マージ。第7次の用途限定承認は確認済みだが両PRの統合・本番は別。 |

### 先行救済1件の候補

Memo-Nexus #473、run 48614451458・attempt 1の**一括原ログZIP**。既存の成果物Artifact4件は有効で、最初の失効は2026-12-25 03:17:55 JST（API上の各Artifact期限）。原ログZIPの失効日は未確認なので、この時刻をログ期限に流用しない。正式CIと原物のrun/attemptを特定でき、再実行なしに欠けている保全対象へ絞れる。採取・保存は権限、原ログZIPの入手可否・実期限、案件契約、保存先の適用範囲を判断してから別承認。採取時は原バイト取得・ハッシュ・必要なZIP検査・独立再取得・直接照合を別工程とし、既存ZIPの上書きや転送は行わない。[#473保全残件](https://github.com/tetsujisugimori-coder/memo/pull/473#pullrequestreview-6287049979)

## CP/CQ｜保存信頼性6層、証拠ET-L、横断連携

6層は**保存について何を確認したか**を、ET-Lは**証拠がその主張をどの強さで支えるか**を扱う。ET-L #8では、L0自己申告、L1実物確認、L2固定版・原証拠・ハッシュの対応、L3別担当／別セッションでの独立再取得・再実行・照合、L4独立観測・主体認証・実行来歴・必要に応じた入力因果を研究している。ET-L研究方針は所有者承認済み。正式規約としての全件強制適用や中央保全Levelとの換算は未採用。[ET-L研究方針](https://github.com/tetsujisugimori-coder/execution-trust-lab/issues/8#issuecomment-7619256577)

| 保存信頼性の層 | 観測例とET-Lの付記例 |
|---|---|
| 完全性 | 送信前と取得後のサイズ・SHA-256・必要な全バイト、原票件数と列挙範囲。固定対照はL2、別担当が保存先から直接確認した範囲はL3候補。 |
| 整合性 | ZIP内部・CRC・manifest・台帳間の対応、同一根拠からの判定再計算。転送一致した破損原物では完全性PASS／構造整合性FAILが成立。 |
| 原子性 | 同一世代同時書込み、強制終了、容量不足で原物と状態の部分反映がないか。L2で固定故障対照、L3で独立再実行。 |
| 永続性 | コミットや完了表示後、再起動・媒体再接続・別日付けで原物と結果を取得。ベンダーの保持保証や期間中の実効アクセスは別項目。 |
| 最新性 | 対象・世代・親ハッシュと、異なる障害領域で別管理した最新の記録を照合する。本体と外部記録が一緒に巻き戻る場合の最新性はUNKNOWN。 |
| 復旧可能性 | 原物と依存をクリーンな領域で取得・復元し、所要時間と再開地点まで確認。フォルダー、Git bundle、再生成品だけでは旧原物の復元を表明しない。 |

独立性は担当、実行環境、作業領域、取得経路、資格情報、判断過程の6軸。例えば一時受け渡しの同一所有者・別担当直接取得は、担当・領域・経路・判断過程を説明できても、別資格情報が未試験ならその軸はNOT_TESTED。ET-Lは観測した主張の範囲を併記し、ローカル複製比較を直接取得に昇格させない。合成での故障対照は実媒体／実サービス／実機の根拠と別管理。

| 関連先 | 既存の根拠と共有する具体項目 |
|---|---|
| [Storage Reliability Lab #1](https://github.com/tetsujisugimori-coder/storage-reliability-lab/issues/1) | 合成保管・巻戻り対照、外部最新票、保存前からの破損と搬送中の破損の区別、強制終了・SSD・同期競合。正式CI・独立差分審査は固定合成試作の範囲。保存信頼性の技術検証を担当し、中央は認定・判定・運用を担当。[第1次固定判定](https://github.com/tetsujisugimori-coder/storage-reliability-lab/issues/1#issuecomment-7618257875) |
| [Execution Trust Lab #8](https://github.com/tetsujisugimori-coder/execution-trust-lab/issues/8) | 固定版／ハッシュ、別担当の直接取得、独立観測／主体認証を用途・主張ごとに記載。証拠の十分性、来歴、承認、必要性・費用を研究し、保存6層とは別の評価軸を保持。[研究方針](https://github.com/tetsujisugimori-coder/execution-trust-lab/issues/8#issuecomment-7619256577) |
| [Actions Reliability Lab #10](https://github.com/tetsujisugimori-coder/github-actions-reliability-lab/issues/10) | PR番号・成功表示に加え、head、base、実checkout SHA・tree、run、attempt、job、原ログ、保持期限を固定。旧統合木のCI結果を新統合候補へ転用しない。CI成功と保全完了、原ログと抽出ログを分離。[第7次連携](https://github.com/tetsujisugimori-coder/github-actions-reliability-lab/issues/10#issuecomment-7620359820) |
| [Codex-Orchestration-Lab #24](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/issues/24) | 配布転送、構造、内容、帰属・許可を区別する4層の既存提案は引継ぎ品質の別ビュー。追加の保存6層へ一律置換しない。別タスク・環境変化・引継ぎ受領の記録、実作業時間と自動処理時間の分離を接続。[破損ZIP対照](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/issues/24#issuecomment-7616492514)・[第7次連携](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/issues/24#issuecomment-7620360816) |
