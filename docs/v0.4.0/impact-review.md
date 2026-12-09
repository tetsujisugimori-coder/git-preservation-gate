# 既存案件影響調査（2026-12-09 JST）

第1次調査時点の中央現行版はv0.3.0。発効と初回適用範囲は [採用記録](adoption-record.md) を参照。既存・他repoへ自動適用しない。案件採用版はCodex Cloud #84のv0.2.0以外、今回の記録で直接特定できないものはUNKNOWN。個別契約は優先。以下は優先案件の公開根拠で、受入・CI・権限は変更しない。

| 対象・公開根拠 | 技術上の残件 | 保全・承認上の残件／発効後の推奨対応 |
|---|---|---|
| [城郭パーツ #93](https://github.com/tetsujisugimori-coder/castle-3d-parts/issues/93#issuecomment-7540047950) | #96固定版は正式20/20・36/36。第16便 #92 Windows FAIL、第17便 #94 は依存先の受入待ち | #96原物56本を既存照合から再利用。ACLと運用保持・個別承認を照合した後に再審査。供給別 |
| [山中城 #92](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/pull/92#issuecomment-7518972294)／[#94](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/issues/94#issuecomment-7540089166) | #92旧FAIL、修正版正式未試験・地表別審査。R5 D3・B1・実機残件 | 旧版原物と現行版を混同しない。R5のACLと運用保持を中央台帳の候補に。公開承認別 |
| [Loading Museum #100](https://github.com/tetsujisugimori-coder/Loading-museum/issues/100#issuecomment-7541473275) | #103 8/8、#104 7/8正式FAIL、Stage Cは個別HOLD | #103・#105・#106は既存原物と台帳を照合、#104不合格を置換しない |
| [Codex-Orchestration #26](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#issuecomment-7541488916) | 両OS正式PASS、旧FAIL履歴保持。B5は別HOLD | 原物とACL・運用保持を確認し個別受入へ。第2/3便の送信・マージを許可しない |
| [Codex Cloud #84](https://github.com/tetsujisugimori-coder/Codex-Cloud-Lab/issues/84#issuecomment-7533628567) | Task独立性・再現性は束ねない | v0.2.0継続。原物取得・技術照合と永続保存は別。期限までに承認済み先へ実保存・receipt・直接再取得。移行は個別承認 |
| [WebKit保全例外 #37](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/37)／[T4-C #30](https://github.com/tetsujisugimori-coder/webkit-compatibility-lab/issues/30#issuecomment-7478503437) | #32 P2-01、正式CI等価性、T5開始条件は別 | 保存前原物欠損・来歴UNKNOWN。回収または個別例外審査、再現で置換不可 |
| [Atlas #77/#78](https://github.com/tetsujisugimori-coder/historical-source-atlas/issues/77#issuecomment-7541619205) | 巻第十候補3/3、249候補・243公開。別系統の旧14/16 FAILは正式固定版での追試 | #78原物を再利用しACL・運用保持と個別公開条件を再審査。CIのストレージ残件は別 |
| [Calculator #147](https://github.com/tetsujisugimori-coder/calculator-memo/pull/147#issuecomment-7522069371) | main更新でPages起動の可能性。本番禁止と衝突 | 規約改定で解消しない。非公開の経路または個別判断、#148は別管理 |
| [Intelligence UI #118](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/118) | #117は実マージ済。#118現b16aebcdのCI一覧8/8（旧取消とは別）、実checkout・tree未照合 | #118 Draft。現版原証拠、ACL・保持、個別承認を照合。実機・本番・Stage3は別 |
| [Chart #2/#6](https://github.com/tetsujisugimori-coder/chart-engine-lab/issues/3#issuecomment-7514434984) | 引継ぎの独立審査は限定。固定版正式CI・iPhone・採用判断が別 | 既存照合再利用、ACL・運用保持と個別条件。正式CI予算は有料軸・ストレージを分離 |
| [Memo #470](https://github.com/tetsujisugimori-coder/memo/pull/470#issuecomment-7542347910) | 隔離復元と通常利用は別。Windows・独立確定記録・世代の信頼経路が未検証 | 既存原票再利用可。日常利用・正式受入は別判定 |

共通分類：①既存の技術・原物を再利用し共通登録が揃えば限定再審査、②実原物欠損・照合未完、③技術／必須実機未達、④依存先・公開／権限契約・個別例外。複数該当可。①の登録確認を一度に集約しても、②〜④を解除しない。所有者判断が必要なのは新規約適用・既存承認範囲外・例外／公開など、個別案件の既存条件による。
