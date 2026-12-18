# v0.3.0 rev2 補助モデル 独立再試験
2026-12-18 JST / Node v24.24.0 / 別担当による隔離合成試験。

- 対象：gpg-revision/rev2/decision-model-v030-prototype.cjs および既存モデル・対照。元候補、rev2本体及び元の独立反例結果を変更していない。
- 旧対照25/25、rev2自体の対照40/40および警告・状態保持追加assert 3点を再現。
- 独立対照36/36。rev1での追加25対照（17/25期待一致）は別ファイルのまま保持。独立rev2対照は基準にActionsの観測・審査日を明示し、期限不正2件は非阻害だが警告を伴う期待へ変更。期限超過も警告照合。
- 直接依存・必須・因果根拠不明→HOLD、既存HOLD/FAIL→HOLD、条件一覧や目的証拠が不明→HOLD、技術成立後の単なる最終承認待ち→APPROVAL_PENDINGを確認。
- 必須CIの空白・数値checkout、台帳再利用の曖昧型・欠損・空白revisionはHOLD。台帳を利用しない場合に無関係な期限切れメタデータを理由に停止しない。
- 不可分Actions副作用の観測不明・承認欠損・誤pin・誤操作・無効承認はHOLD。対象pin・CI_TRIGGERに対応した合成上の有効承認は阻害なし。
- 非阻害と根拠付きで判定済みの残件について、owner/due/followupの欠落や不正日付・期限超過は状態と警告を残し、単独では技術HOLDを生じない。必須・依存不明は免除しない。直接阻害の元状態・根拠、混合案件の非阻害残件、不正状態の入力記録を保持。
- 旧HOLDの解除、真正な承認、実証済みの依存関係、GitHubの実効権限及び本番安全性の確認ではない。合成モデルの入力自体の正確性・網羅性は依然として実務審査で確認する必要がある。
- 再現：gpg-revision/rev2で node decision-model.test.cjs と node decision-model-v030-prototype.test.cjs 。gpg-revisionで node independent-model-review/adversarial-review-rev2.cjs。実行結果はADVERSARIAL-RESULTS-REV2.json。
- 独立合成範囲でrev2合格。GitHub・正式CI・発効・個別マージ・HOLD解除は実施していない。
