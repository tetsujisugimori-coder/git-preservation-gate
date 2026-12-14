# GitHub Actions原証拠のクラウド取得標準手順案

2026-12-14 JST。第22次 IY〜JD。原ZIP取得から新規正式保全までの通し実測が残るため、制定候補はHOLD。

## 対象と今回の測定

[障害管理 #72](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/72) · [対象Run](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49033867612) · [ジョブ実checkout](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49033867612/job/150823970316#step:3:5)

| 項目 | 測定 |
| --- | --- |
| 固定 | Run 49033867612、attempt 1、job 150823970316。成功、Artifact一覧0。HEAD `3553667397bdb655ffa81b3d81f4c1c7080cdb3a`、tree `7b986bb4340737ce9ab15baa49ae152e50667fca` をジョブの記録で照合 |
| Work Cloud匿名REST | メタデータHTTP 200。attempt ZIPとJobログAPIは403、Locationなし。応答本文は「Must have admin rights to Repository.」。認証済み権限の要件・現物失効は確定できない |
| Work Cloud CLI | gh 2.46.0のGitHub既存認証は利用不能。新規資格の発行や転用は行わない |
| GitHub連携 | Run・Job・Artifact一覧、復号済みJobログ本文取得。配布原ZIPはワークスペースに引き渡せない。専用Artifactツールは対象Artifactが0本で実ファイル未試験 |
| 認証済みクラウドブラウザー | ジョブの公式一括ログリンクを確認しクリック。完了観測はブラウザー制限、共有領域への受領は未確認。原ZIPのサイズ・SHA-256・ZIPは未検査 |
| Drive下流 | 認定保存済みLoading 3件で直接取得と照合に成功。新規保存経路はHOLD |
| 別のCodex Cloudと物理実機 | NOT_TESTED |
| 照合区分 | 新規配布原ZIP 0件。新規正式保全 0件。原物失効 UNKNOWN |

## 実施手順

1. リポジトリ・Run ID・attempt・job・イベント・ワークフローを固定し、GitHubのメタデータを読む。
2. RunのHEADと実checkoutのHEAD・treeを照合する。複数ジョブが別コミットをcheckoutした場合はジョブ単位で記録する。
3. attemptの一括原ログZIP、GitHubが配布するジョブ別テキスト、Artifact原ZIPを別証拠として識別する。CLI整形出力、再圧縮物、新規Runのログは元のRun原物への代用に使わない。
4. 当該リポジトリとActionsにアクセスできる既存の正規認証を選ぶ。公式の細粒度権限はActions読み取り。既存環境での実効権限は許可された照会で確認する。
5. 公式attemptログRESTを、最初の応答と最終取得を安全に区別できるクライアントで実行する。公式Actions UIなら対象attemptを表示して一括ダウンロードを選び、完了ファイルを受け取る。署名付きURLと資格情報をログに出さない。
6. HTTPの最初の状態・Locationの有無・遷移結果・バイト有無だけ記録する。遷移先URLの短寿命と、原ログ自体の保管期限は別の判定。
7. 未変更ZIPで形式、全エントリーのCRC、サイズ、SHA-256を測定。Run/attemptの来歴、同じジョブの実checkoutを記載。ジョブ本文は別票で検査する。
8. v0.5.0、個別案件の適用版、分類、認定の適用範囲、アクセス、空きと確認日時、最低保持期限を確認する。照合済み原物を重複保存しない。
9. 認定済み領域へ新規保存し、ID・日時・SHA-256・サイズ・保持期限・来歴を受領票に記載する。
10. 保存担当とは別担当が、保存先のIDを使って新規作業領域へ直接再取得。元のZIPと全バイト・サイズ・SHA-256・構造・全CRCを照合する。担当と資格・障害領域の独立性を別に記録する。
11. 復元手順・受領票を結び、最新性・承認・権限を確認済みの台帳に限定して登録。閲覧・監査候補は固定参照表示のみ。
12. 取得成功、転送、形式、来歴、実保存、別担当による直接復元、正式保全を各独立欄で確定。失敗時は最後の成功段階・次回試験主体・許可された経路を再開票に残す。

## 取得障害の記録

| 分類 | 判断材料 |
| --- | --- |
| 未認証 | CLIの認証確認や明示的ログイン要求。今回の匿名RESTはこの経路 |
| 認証後の権限不足・リポジトリアクセス・Actions権限不足 | 同じ正規接続のリポジトリ閲覧、Actionsメタデータ、配布エンドポイントの応答を別々に記録 |
| 機能制約 | 原バイトのないデコード応答、ファイル取得・転送インターフェースの制限、API対象外 |
| 遷移失敗 | 初回Locationを受領した後で、許可経路の追従が成立しなかった記録 |
| 遷移先URL失効 | 発行した一時URLの期限。新規発行できる場合は、公式の同じ手順で取得 |
| 原物自体の失効 | GitHubが原物側の期限・削除を明示した証拠や保持条件を照合。403や短寿命URLだけではUNKNOWN |
| 通信異常・その他・原因未確定 | DNS/TLS/タイムアウト、その他の観測を記録。原因未確定時は調べた範囲を記載 |

[GitHub公式attemptログREST](https://docs.github.com/en/rest/actions/workflow-runs#download-workflow-run-attempt-logs) · [GitHub公式Actionsログ画面](https://docs.github.com/en/actions/how-tos/monitor-workflows/use-workflow-run-logs) · [現行規約](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/main/docs/v0.5.0/policy.md) · [Drive第2号認定票](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/main/docs/operations/es-drive-long-retention-002-20261213.md)
