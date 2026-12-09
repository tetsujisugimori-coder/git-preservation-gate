# 保存先共通台帳（公開用・初期観測。承認票ではない）

登録は観測台帳であり許可証ではない。**下記4件に受入用の有効登録（VERIFIED）はまだない。** 未確認先への新規保存・転送・ACL変更を許可しない。外部媒体等の既存承認済み先は確認できたものを追加する（現時点で追記対象なし／UNKNOWN）。

| 公開ID | 管理・用途・データ | 確認済み | 実効ACL／共有／操作承認 | 保持方針／提供者保証／復旧 | 根拠 |
|---|---|---|---|---|---|
| ARCHIVE | 所有者管理の用途。長期保存候補、承認済みの原証拠のみ | 所有者による読取りを観測。両Windows候補のルートから子への読取・実行ACEあり。同一ローカルボリューム | 非所有者の所属・実効読取拒否・稼働中共有はUNKNOWN。保存・削除等の範囲は個別承認 | 1年運用・別媒体・復旧経路UNKNOWN。提供者保証はローカル物理媒体としてNOT_APPLICABLE | [2026-12-09 読取り追試](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7539954411) |
| VAULT | 所有者管理の用途。証拠保護候補、承認済みの原証拠のみ | 同上。同一ボリュームでありARCHIVEと独立障害対策ではない | 同上。ACL変更なし | 同上 | [2026-12-09 読取り追試](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7539954411) |
| LIBRARY | 所有者利用。一部案件で原物・別セッション読戻しを観測 | 例：#96の本人取得／別担当同一所有者の照合。個別成功は権限設定と別 | 対象の共有状態、非所有者拒否、実効取得・削除権限はUNKNOWN。全案件を覆う承認なし | 1年運用、代替復元UNKNOWN。1年提供者保証は確認なし。ファイルがチャットと別管理という説明からは推定しない | [公式説明](https://help.openai.com/en/articles/20001052-using-library-to-manage-files-in-chatgpt)、[案件事例](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/33#issuecomment-7521852768) |
| SPACE | Spaceごとに管理責任・用途・対象分類を決定 | 一覧・読取が確認可能でも管理面の可用性とは別、設定変更なし | 本件の共有状態、招待・継承・公開範囲・削除等UNKNOWN | 1年運用、提供者保証、独立復旧UNKNOWN | [#29 機能別観測](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/29#issuecomment-7342088509) |

## 案件から参照する最小レコード

`destination_id, revision, verified_at, valid_until, scope, data_class, principal_scope, permitted_operations, effective_acl_observation, sharing, custodian, operational_retain_until, recovery_method, provider_guarantee, evidence_ref, change_triggers`。
`VERIFIED / UNKNOWN / STALE / NOT_APPLICABLE` は項目単位。ACL設定読取、実効読取許可・拒否、提供者保証と運用保持、認可と技術可用性は別欄。確認期限は根拠と管理責任者が決め、未設定なら受入へ再利用しない。対象案件は別票で台帳版・対象・Level・承認・receipt・証拠を照合する。状態理由と再確認日、更新前revisionを保持する。

変更と再確認：ACL・継承元・所属・共有、主体や資格情報のスコープ、場所・媒体・保持方針、仕様/契約、期限、アクセス・消失異常。必要な機能だけに適用し、他先・他機能の確認を無効化しない。

GitHubには公開IDと公開可能な観測・根拠だけを置く。実locator、承認票、原物、個人情報、資格情報、グループ実値は本人限定の別記録。Archive Managerは将来この最小レコードを利用できるが、今回はアプリ・接続・自動保存未実装。GitHub Apps・外部サービス・CI区分の台帳項目は型を定義するのみ。具体的なApp・権限は本件では未認定。
