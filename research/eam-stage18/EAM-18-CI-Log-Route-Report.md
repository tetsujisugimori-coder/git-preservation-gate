# GI〜GL：既存Runの原ログ取得
監査時点 2026-12-13 18:31–18:34 JST。HOLD処理は継続。新規Run・権限変更なし。
- Calculator Memo #147 HEAD 585cfb322e2b216cc4b60f48cd8e9b320a418b7f：15 workflows（14成功、1 skip）、27件 404,210,656 B。今回のメタデータは公式SHA 27/27、expired 0、予定失効20:55:21〜21:05:36 JST。失効後確認は既存21:35 JST予約。第17次のLibrary退避3包み／独立照合27件を再利用。
- IUM #124: Run 48615311491 attempt 1、Job 149398434524、固定 b6d83a6583edeae6742f195473e89728c3e17e80 / tree 56992431d8c5c46d76fd70e6df15020d6fb0b747。復元済Jobログは73,170 Bのテキスト。一括原ログZIPは未取得・保持期限UNKNOWN。
- Artifact 16439365030 は別系統、12月25日03:22:58 JST予定（実照会時 expired=false）、退避済み。12月22日10:20 JSTの原ログ点検を維持。
- 前回のWebはサインイン要求。今回認証済みブラウザーは未成立。CLI gh 2.46.0 の既存ログイン状態なし、認証試行なし。
- 先行匿名RESTは初回要求403（権限メッセージ）、302以前。署名付きURLへの遷移・期限障害の証拠なし。今回のGitHub連携は同URIにテキスト取得を試みたが、本文なし・HTTP状態不明。403の再現とは扱わない。メタデータ、Job、ArtifactとRun ZIPの機能は分ける。
- GitHubの既存Gate比較 Run 49033867477 attempt 1 は成功メタデータを再確認。既存正式CIの帰属のみ、新版の正式CIではない。
- [GitHub公式 REST](https://docs.github.com/en/rest/actions/workflow-runs#download-workflow-run-attempt-logs)：成功時302、署名URL1分、適用される認可条件の確認が必要。[gh run view](https://cli.github.com/manual/gh_run_view) の標準出力は生ZIPではない。既存の認可担当で初回応答→リダイレクト→ZIP本体を別々に採取し、署名・認証値は記録しない。認可後も取得不能なら規約変更を勝手に適用しない。
