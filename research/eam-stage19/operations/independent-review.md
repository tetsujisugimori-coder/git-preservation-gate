# 独立審査と作業ログ（公開用）
2026-12-14 JST、06:12〜06:19。八兵衛がDot Cloud Linuxと承認済みGitHub連携を使用。Windows読取りは八兵衛とは別の担当、台帳・原証拠調査は各別の担当、独立審査は実装者と異なる担当の別作業域。アカウント・クラウド基盤の独立性や第三者認証を主張しない。

|観測|主体・手段|結果と制約|
|---|---|---|
| 規約照合、試験基盤 | 統括・Dot Cloud Linux 6.18.64 x86_64、Git 2.56.1、Python 3.12.16、GitHub連携 | 既存ルールの発効版を#61、#64とmainで照合。正式CIは起動しない。 |
| 失効後事例 | 原証拠担当・GitHub連携/Library | 前回27件のLibrary直接復元結果を、失効後報告と期限前受領票に接続。今回の固定HEADの一覧15 RunsでArtifact 0、再転送なし。 |
| Windows | Windows担当・実機、PowerShell 7.6.9 | 読み取り実測。書込み、再起動、SSD再接続、実ブラウザー操作なし。 |
| 現用台帳 | 台帳担当・認可済みDrive/Library・GitHub | Drive #001の原物メタデータで存在確認。公開に本人用IDなし。現用世代の確定／書込みなし。 |
| ベースライン | 統括・隔離Git worktree／Python・Node 24.24 | Python 88件中87合格・1 skip、#68合成監査を再実行。 |
| 実装試験 | 実装担当・Node 24.24、Playwright 1.56.1、Chromium 141.0.7390.0／WPE WebKit 26.0 | Node 30/30、ブラウザー144＋経路12（320/390/1280px、JSあり／なし）。file:、キーボード、外部通信0。 |
| 独立再実行 | 別担当・同じDot Cloudの別作業域、Node 24.24、Chromium 141.0.7390.0 | #68別コピー 39/39、最終モデル32/32、最終HTML 69/69。最新版の選択・外部通信なし・横溢れなし。Windows/iPhone/実運用を認定しない。 |

## 反例と修正
- P2：同一障害領域の基準でも、呼出側が主基準のラベルを別にして条件付き一致に進めた。ラベルと最低世代を合成基準プロバイダに固定。偽装・下限引下げを拒否する。
- P2：発行時の余剰メタデータで、ハッシュやHEAD・件数を置換できた。発行者欄を許可リスト化し、計算結果の上書きを拒否。誤受理の記録は `engine/review-red.log`。
- 32/32の再試験で競合候補、変更、使い回し、異プロバイダ、照合要求変更、領域・下限置換、世代票メタデータの反例を確認。全基準の同時巻き戻りは検知不能という対照を維持。
- 対象SHA-256：HTML `9bfd3f8b06c23fa28b673732a87c057e98853facc92a7d7f2632d65d2362f492`、モデル `628ba49d6e34ceb867cd72c2abee6b68f4098538a421083abf15215f24a89f0c`。正式CIの証跡ではない。

独立テスト：`node engine/independent-check.cjs`。`CHROMIUM_PATH=<Chromium> python3 engine/independent-dom.py EAM-19-Review-Center.html` は Python Playwright を使用。
