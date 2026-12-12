# DH 長期保全先第1号認定票（案）
状態：HOLD／未発効。保存先の候補登録であり、案件別正式保全の受入ではない。

## 適用と条件
対象は Loading Museum Run 48236119348 の本人管理で確認済みの保存領域、および非機密の一般CI原証拠に限定。対象外の重要原証拠には案件の特別条件を適用し、複数媒体保全を検討する。Google Drive全体は対象外。本人用識別子・実locator・非公開容量は本人用EAMに置く。

管理責任者は所有者、運用は八兵衛。対象3件は2027-12-31まで保持、3か月ごとに照合。保持中の無断削除・上書き・移動は禁止。一般CI原証拠について技術的削除ロックを一律必須としない。これは管理責任であり、提供者による技術的保持保証は UNKNOWN。Library補助保全は別の保存先・用途として扱う。

所有者承認：[運用・容量](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7650436424)、[対象3件・期限・照合](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/46#issuecomment-7649182830)。中央規約は [v0.5.0](../v0.5.0/policy.md) と継承する v0.4.0。既存案件の条件は個別に確認する。

## 既存認定との区別
[GPG-DRIVE-TRANSFER-001](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/29#issuecomment-7620445728) は非機密一般成果物の一時受け渡し、1ファイル100 MiB以下、受領・照合は原則30日以内。長期保全を認定するものではない。本案は別領域・別用途で、発効前。

## 既存試験
[先行の3件保存・独立直接取得](https://github.com/tetsujisugimori-coder/Loading-museum/issues/100#issuecomment-7637976877) を再利用。別担当・同一所有者資格で、全バイト・SHA-256・ZIP CRC一致との記録。権限の独立や長期保持保証を意味しない。原ログはLibrary復元版との比較、GitHub APIからの直接取得は403。旧MacのFAILを維持する。

## 容量管理
Google One共用容量について、50%通常、70%注意、85%分散検討、95%で緊急以外の新規保存停止。本人提示画面の前回値を本人用台帳に記録する。厳密な観測時刻が確認できない値はUNKNOWNとし、報告時刻を観測時刻に代用しない。

## 発効前の残条件
- 3件の期限・復元参照を本人用EAMに登録し、保存後の読戻しと最終差分審査を完了。
- 定期照合・復元運用と実効アクセスの必要範囲を確認し、サービス保証と管理責任を分離。
- 容量観測時刻を確認、確認不能ならUNKNOWNとして取り扱い可否を審査。
- 正式CI等の適用条件とPR最終版を確認。発効時刻と認定範囲を正本に記録する。
Memo-Nexus #473の長期移行はDIで別途判断。既存HOLDは自動解除しない。

## 作業記録
2026-12-12 JST、ChatGPT Work、GitHub/Drive連携とLinux実行環境。主担当が資料・メタデータを確認、別エージェントが規約・証拠を独立確認。同一基盤であり別資格や第三者ではない。既存の別担当による復元試験を今回再実施したとは主張しない。
