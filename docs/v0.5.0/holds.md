# 既存HOLDの暫定再評価

2026-12-10 JST、Work Cloud・GitHub連携。新規約候補の検討としての確認。既存案件資料の技術・保全・限定受入と、GitHubのマージ状態を読戻した。公開済み本番と各Draftの公開を区別する。個別の根拠が見つからない項目はUNKNOWNとし、当該案件の再確認を残す。

| 案件・固定HEAD | 技術・正式CI・独立技術審査 | 保全・限定受入 | 正式受入・マージ・当該版公開 | 残条件と再評価 |
|---|---|---|---|---|
| [山中城 #68](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/pull/68) `a9530c06` | オフライン比較PASS、正式14/14、別担当対照済み | PARTIAL / HOLD | HOLD / 未マージ / 未公開 | ローカル比較の旧原ZIP未回収。#28/#37相当。候補規約だけでは進まない |
| [山中城 #92](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/pull/92#issuecomment-7518972294) `a724ebd2` | GitHub版13/14。未同期の修正候補30/30、正式CI・最終審査未了 | PARTIAL / HOLD。旧一括原ログは後続コメントで回収・独立再取得済み | HOLD / 未マージ / 未公開 | 旧未回収の理由を訂正。新候補の同期・正式CI・独立最終審査・受入条件は別 |
| [山中城 #95](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/pull/95) `8437b1ec` | 観察模型限定の独立照合。正式CI 0 | 保全条件UNKNOWN / HOLD | HOLD / 未マージ / 未公開 | 草案のまま。正式候補のCIと必要な実機範囲の確定 |
| [城郭パーツ #92](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/92#issuecomment-7446005613) `707f668d` | 模型の技術限定PASS、正式22/23でFAIL | 正式CI証拠4点の独立照合PASS、制作初回CADの直接再取得はBLOCKED / HOLD | HOLD / 未マージ / 未公開 | CIの技術的不適合、原物・実効取得の確認 |
| [城郭パーツ #96](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96#issuecomment-7550679828) `c7c31d32` | 既存技術・独立確認とCI36ジョブの根拠あり | 原ZIP56件は既存照合、保全 / 限定受入HOLD | HOLD / 未マージ / 未公開 | 共通台帳の適合範囲と案件の既存承認・検査経路を照合。保管場所や重複条件だけなら再評価候補 |
| [城郭パーツ #98](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/98) `fa478247` | 模型追試のみ。固定HEADの正式CI 0 | 過去の原ZIP再取得実績、現版保全PARTIAL以上を確認できず / HOLD | HOLD / 未マージ / 未公開 | 実効アクセス・運用保持・技術条件・正式CIを確認 |
| [Historical Source Atlas #78](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78#issuecomment-7550679194) `04bd3ae4` | 固定史料・技術限定PASS、正式3/3、別担当あり | 既存原票照合 / 正式保全・限定受入HOLD | HOLD / 未マージ / 巻第十未公開 | 既存原ログZIP、用途適合登録、案件の公開承認を照合。保管場所だけなら再評価候補 |
| [Loading Museum #105](https://github.com/tetsujisugimori-coder/Loading-museum/pull/105)・[#106](https://github.com/tetsujisugimori-coder/Loading-museum/pull/106) `04683221`・`631d9d18` | 両版正式成功、ブラウザー技術審査記録あり | 実機原票は別、保全の全体UNKNOWN / HOLD | HOLD / 未マージ / 未公開 | 022/023を含むiPhone実測と案件受入 |
| [Intelligent UI Museum #111](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/111) `54735844` | 正式8/8ワークフロー、独立あり | 固定模擬範囲の再取得・限定受入PASS | 限定済 / マージ済 / 個別版の公開確認未追跡 | 旧Draft/HOLDの扱いを更新。Stage 3、実AI・端末試験の承認は別 |
| [Intelligent UI Museum #118](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/118)・[#121](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/121) `b16aebcd`・`9a6f1e0f` | 各固定HEADのPR起動8件成功。#118旧固定版の独立と原ZIP記録、現版への適用は個別照合 | 現固定版の保全・限定受入はUNKNOWN/HOLD | HOLD / 未マージ / 未公開 | 実機・独立最終範囲・実効ACL・保持、Stage 3承認 |
| [Calculator Memo #147](https://github.com/tetsujisugimori-coder/calculator-memo/pull/147#issuecomment-7522069371) `585cfb32` | 14成功＋1スキップ、合成観測の限定技術は合格報告あり | 物理実測UNKNOWN / HOLD | HOLD / 未マージ / 未公開 | main更新時のPages公開と所有者の公開禁止との整合。#148の証拠参照と実機 |
| [WebKit Compatibility Lab #31](https://github.com/tetsujisugimori-coder/webkit-compatibility-lab/pull/31)・[#32](https://github.com/tetsujisugimori-coder/webkit-compatibility-lab/pull/32#issuecomment-7546128925) `831b932a`・`93ffc1d8` | T2限定技術、T4-C固定合成の独立限定PASS、#32正式0 | T3旧原ZIP未回収、T4-CはPARTIAL / HOLD | HOLD / 未マージ / 未公開 | #37例外審査、製品接続の実証、P2-01・03、T5の別承認 |
| [Codex-Orchestration-Lab #26](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#issuecomment-7550680292) `d11c06bb` | Ubuntu/Windows正式成功、独立技術・既存原ログ照合 | 保全・限定受入HOLD | HOLD / 未マージ / 未公開 | 保存先の範囲適合を再評価。B5 0/56、実Codexとエージェントマージは別承認 |
| [中央 EAM #41](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/41) `0bd6c05b` | 正式2/2、Q〜ZのWindows試験と独立審査 | 読取専用試作。保全認定対象外 / Draft | 未採用 / 未マージ / 未公開 | Windows Edgeの操作者確認、外部一覧は別試作 |

今回、既存案件のCI再実行・再採取は0。新規約採用後の優先再評価は城郭パーツ #96、Atlas #78、Orchestration #26。新しい共通台帳で冗長な確認を省ける可能性がある。原物未回収、既知の正式CI失敗、実機未実施、所有者承認・配信制約が残る案件は追加証拠または個別審査が必要。
