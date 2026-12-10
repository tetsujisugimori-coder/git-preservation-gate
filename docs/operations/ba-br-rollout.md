# Google Drive用途別認定候補・先行展開

現行の認定台帳は [v0.5.0 registry](../v0.5.0/registry.md)。以下は候補で、発効には所有者の承認が必要。試験用保存先は運用領域から分離する。各認定は運用領域、データ分類、経路、担当、保持・復元、再確認日を固定する。

| 用途 | 提出状態・運用領域案 | 使用経路と上限表示 | 保持と再確認 |
|---|---|---|---|
| 一般成果物の一時受け渡し | CANDIDATE。専用の本人管理領域。一般成果物の新規保存と取得のみ | 連携保存・連携取得は100 MiB実証。ブラウザーは大容量試験別件 | 案件の受領期限まで。受領記録と受領後扱いを所有者が確定 |
| 開発成果物の保存 | CANDIDATE。成果物専用の本人管理領域 | 連携保存・取得100 MiB。ブラウザー保存＋連携取得250 MiB。ブラウザー往復は実証サイズ別 | 原則1年以上の所有者保持。月次で一覧、四半期ごとに対象を選んで復元 |
| 重要原証拠の長期保全 | HOLD。専用の運用領域と管理責任・保護方法を確定 | 既存原証拠から限定試行し、直接復元と適用契約を確認 | 原則1年以上。提供者保証UNKNOWN。別資格情報が必須の案件では実効権限を個別検証 |
| 研究資料の保存 | CANDIDATE。権利と公開範囲を確認した資料専用領域 | 小容量から段階展開。ZIP以外の運用対照と携帯閲覧は未実施 | 案件の研究期間・再利用期限。保全対象原物なら原則1年以上 |
| 大容量3D・CAD・動画成果物 | CANDIDATE（非機密ZIPの試行）。大容量専用の本人管理領域 | ブラウザー往復の500 MiB／1 GiB実証値。元形式・Windows・iPhoneは別 | 原則1年以上の候補。代表CAD ZIPで復元・展開時間と二重消費を確認 |
| 補助バックアップ | HOLD。別故障領域・別復元経路を実証した組合せだけ候補 | 同じDriveや同じ物理媒体の別フォルダーは独立バックアップとして数えない | 主系と同じ保持契約を満たし、障害対照・復元訓練を実施 |

新規保存は作業担当、直接再取得は別担当、容量と保護条件・期限の管理は所有者。通常は共有を追加せず、同一所有者資格情報のもとで検証操作を読取りに限定する。権限の分離は別軸として記録する。削除・移動・上書き・共有変更は個別承認。容量逼迫、ログイン・権限・経路・契約変更、取得異常、照合期日を再確認の起点とする。提供者の保持保証と運用上の保持は別項目。正式保全・長期原証拠・無人本番の許可は未発効。

## 既存HOLDの再評価

詳細根拠は [旧判定](../v0.5.0/holds.md) と以下の案件記録。技術結果、原物の場所、認定、保持、独立照合、CI、実機、承認のうち実際の停止条件だけを挙げる。探索の範囲はGitHub上の現行PRメタデータと、優先候補の最新レビュー。実物の移行は0件。

| 案件 | 停止条件・先行可否 |
|---|---|
| [山中城 #68](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/pull/68) / [#92](https://github.com/tetsujisugimori-coder/yamanaka-historical-terrain/pull/92) | #68 旧原証拠の所在、#92 修正版の正式CIと公開条件。保全だけで進む案件ではない |
| [城郭パーツ #96](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96#issuecomment-7550679828) / [#92](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/92) | #96 固定版技術と旧原ZIP照合あり。認定・保持・実効取得を優先再審査。#92 技術CIと旧原物の直接取得 |
| [3D造形工房 #19](https://github.com/tetsujisugimori-coder/3d-object-workshop/pull/19#issuecomment-7573050081) | 既存原票の照合を再利用。長期保全、正式CI、Windowsランチャー、iPhone、支持条件と供給承認 |
| [Historical Source Atlas #78](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78#pullrequestreview-6272496447) | 技術・正式CI既存PASS。原ログZIPと抽出ログを区別し、認定・実効取得・保持を先行。巻第十公開は別承認 |
| [Calculator Memo #147](https://github.com/tetsujisugimori-coder/calculator-memo/pull/147) / [#151](https://github.com/tetsujisugimori-coder/calculator-memo/pull/151) | main統合と本番配信の結合、独立取得判定、実機未実施。#151合成の限定技術と区別 |
| [WebKit #31](https://github.com/tetsujisugimori-coder/webkit-compatibility-lab/pull/31) / [#32](https://github.com/tetsujisugimori-coder/webkit-compatibility-lab/pull/32#pullrequestreview-6286823650) | T3原ZIP未回収と例外審査、現#32の固定HEAD変更、正式CI、正常対照、T5別承認 |
| [Loading Museum #104](https://github.com/tetsujisugimori-coder/Loading-museum/pull/104) / [#105](https://github.com/tetsujisugimori-coder/Loading-museum/pull/105) / [#106](https://github.com/tetsujisugimori-coder/Loading-museum/pull/106) | Macintosh条件、実機・原票・受入、同時タブの統合検証 |
| [Intelligent UI Museum #118](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/118) / [#121](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/121) / [#124](https://github.com/tetsujisugimori-coder/intelligence-ui-museum/pull/124) | 技術・CI固定版を維持。実機・独立再取得・保持・公開条件 |
| [Math-Art-Lab #75](https://github.com/tetsujisugimori-coder/Math-Art-Lab/pull/75#pullrequestreview-6286534197) | 旧CI原証拠の失効が先。現版正式CI、実機、技術条件と公開承認 |
| [Chart-engine-lab #2](https://github.com/tetsujisugimori-coder/chart-engine-lab/pull/2) / [#6](https://github.com/tetsujisugimori-coder/chart-engine-lab/pull/6) / [#9](https://github.com/tetsujisugimori-coder/chart-engine-lab/pull/9#issuecomment-7595961974) | #2/#6保持・実効取得・承認を先行確認。#9確定操作・正式CI・実機 |
| Memo-Nexus #473 | 連携からリポジトリ・PRともに404。現行HEAD・審査・HOLD理由はUNKNOWN |
| [Codex-Orchestration-Lab #26](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#issuecomment-7550680292) | 合成固定版は保全優先候補。B5や実タスク実験と個別のエージェント操作は別承認 |

保全条件を優先すると判定が進む候補は #96、Atlas #78、Orchestration #26。各案件の最終受入、マージ、公開は個別条件が残る。原物所在不明は #28・#37。受入前に既存原物と適用契約の範囲を照合し、新しい認定の発効後に候補を1件選んで旧原物を保存先から取得・照合する。旧原物の再生成は新規証拠として登録する。

## 操作手順と比較

1. 生成時に案件と固定版、元実行・失効期限を押さえて原物を取得する。
2. 認定台帳の用途と経路を選び、適用版と容量を照合する。
3. 同じ保存名があっても新規オブジェクトとして保存する。
4. 保存時の元サイズ・SHA-256・保存先識別子・期限を受領票へ入れ、原受領票と外部ピンを保存する。
5. 別担当が同じ識別子から直接取得し照合。新イベントを追記し、競合は最新世代で再確認する。
6. 案件側で技術・保全・受入・マージ・公開を独立に判定する。
7. 固定HEAD/tree、判定、問い合わせ先と取得期限をGitHubへ記録する。実locatorは本人用台帳に置く。

共通確認はアクセス・保持・容量計測・復元経路・確認期限の5群。運用領域と認定版が同じ3件なら、従来の案件別確認を15群と置いた机上比較で共通5群、再利用10群。各案件の対象、期限、保存と直接取得、独立照合、受入は全件に残る。実測はDriveの保存・取得・照合時間を報告し、実運用の人手時間・開発停止時間はNOT_TESTED。先行の1案件で実操作数・担当待ち・失効前に回収できた件数を計測し、その後に横展開する。
