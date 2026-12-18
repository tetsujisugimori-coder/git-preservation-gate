# 共通運用標準 v0.3.0 / 中央保全規約 v0.6.0 改訂候補 rev2（未採用・未発効）

本PRは所有者承認に基づく管理Draft提出のみ。発効済みの共通運用標準 v0.2.0 と中央保全規約 v0.5.0、案件契約・旧判定を維持する。正式採用・マージ・発効、正式CI起動、既存HOLD解除、他repo適用は別承認。
- [改訂準備承認](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/84#issuecomment-7823016214)
- [rev2独立技術審査記録](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/84#issuecomment-7823593970)
- [現行v0.2.0発効記録](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/84#issuecomment-7799458641)
- 基点 main a23419578d836337dd822aea8b03477fbbece4fc、tree 329005862146ff09774db7b14c4b74bbc5d9d47e。rev2提出元ZIP SHA-256 c36ffe4ef5be638de8a565cfa0891efa703bda910f8f165b2453df5aa65db26a。
- [第31次本文の新版](PR-Integration-Standard-v0.3.0.md) / [第32次追補の新版](FINAL-ADOPTION-CANDIDATE.md) / [中央保全規約 v0.6.0候補](../../v0.6.0/policy.md)。旧規約の章番号・内容を必要な範囲で改訂し、旧発効版を削除しない。
- [収録照合表](REV2-SUBMISSION-MANIFEST.json)：本文2点・モデル・試験および審査原票はrev2同一バイト。中央規約のみ提出時に承認済み版番号v0.6.0と旧版への相対リンクへ整合（条件・条項変更なし）。この転記差分は最終審査対象。
- 旧25/25・rev2 40/40＋追加3assert・独立追加36/36。正式CIではない。初版の反例8件と原結果は本人用固定物に保持し、作業領域の実パスを含む結果JSONは公開しない。
- 再現（本ディレクトリ）：node decision-model.test.cjs、node decision-model-v030-prototype.test.cjs、node independent-model-review/adversarial-review-rev2.cjs ./decision-model-v030-prototype.cjs。
- この候補は合成用。実際の依存性、必須条件、権限、承認、運用許可を自動証明しない。
