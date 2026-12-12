# 第4次 AA〜AN 実行記録

2026-12-10 JST。基準main `a70286b2ba68e811d460b14bd00f2a4a073160e9`／tree `0114b736e8b0976d0f835985e2a5f8334d6dfa11`。固定mainおよび全取得ブランチの履歴に中央AGENTS.mdを確認できなかった。現行規約はv0.4.0。採用範囲は中央の新規審査・解釈。実運用一括許可なし。

| 工程 | 主体・環境・手段 | 結果 |
|---|---|---|
| AA | 作業担当 Work Cloud、Git、GitHub連携 | #35最終固定 a976206 / tree 132b2989 は合成限定、#39最終 b167b77 / tree 1ff23a70 は採用済み、#40合成受け渡しは統合済み。#41はEAM N1 Draft。Issue #8/#28/#31/#33/#36/#37/#38/#42 を照合。生成直後保全・文書検査・通常CI・個人開発の規定はv0.4.0を継承し、今回は経路と移行を具体化する。 |
| AB | 作業担当 Work Cloud、Drive連携・認証済みブラウザー経路の確認 | My Driveの合成専用領域を作成。フォルダー・3ファイルで共有なしのメタデータ。容量APIは提供ツールに見当たらず、ブラウザーのDrive容量画面はサインイン画面まで。運用容量・保持・別資格情報の権限はUNKNOWN。 |
| AC | 保存担当と別検証担当、各Work Cloudセッション、Drive連携・curl・cmp・SHA-256・Python zipfile | 合成3件の新規保存・直接再取得・全バイト・サイズ・SHA-256・CRC一致。下記参照。 |
| AD | 作業担当と別検証担当、Work Cloud、Drive連携とLinux | 経路別結果は下記。 |
| AE | 作業担当 Work Cloud、Drive権限メタデータ・規約案 | 規約案へ書込担当と読取担当の分離を記載。今回は同じ所有者資格情報で別担当が読取だけを実行。権限分離の実効試験は未実施。 |
| AF | 作業担当 Work Cloud、現行台帳と実証の照合 | 合成用経路は実証済み。重要原物・大容量の運用認定はHOLD。 |
| AG | Work Cloud、SpaceのUI・保存ファイル連携・Drive連携、保存担当と別検証担当 | Spaceの2フォルダーを直接列挙。既存合成原本ZIP内の非機密の1メンバーをバイト抽出して複製・直接照合。内訳は下記。 |
| AH | 作業担当 Work Cloud、Git | v0.5.0候補、用途別台帳、移行と互換性、Local開始・再開手順を作成。 |
| AI | 作業担当 Work Cloud、Python | 読戻し用の全バイト検証を追加。旧Level 1・Level 2と旧判定の更新処理には手を加えず、現行互換性を回帰する。 |
| AJ | 作業担当 Work Cloud、GitHub PR・Issue・固定HEAD Actions読み戻し | [案件表](holds.md)。既存の個別保全・受入・マージ状態は案件側の記録が正本。 |
| AK | 作業担当 Work Cloud、#41作業ツリー、Python | N1固定版を再利用し、外部スナップショットの読取り試作を [Draft #44](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/44) に提出。 |
| AL | 作業担当・別審査担当、GitHub、Actions、Work Cloud | このDraftのConversationに固定HEAD/tree、正式CI、審査と指摘状態を追記する。 |
| AM | 作業担当 Work Cloud、採用書式・段階展開 | [採用案](adoption.md)。正式採用と個別のDrive認定は別決裁。 |
| AN | 作業担当 Work Cloud、GitHub | #31とDraft PRから記録をたどれる。再開は専用運用領域の保持・復元・実効権限・容量の確定、別環境の取得、先行移行、個別受入判断の順。 |

## 合成試料と異常対照

| 試料 | サイズ B | SHA-256 | 結果 |
|---|---:|---|---|
| 同じ日本語名 A | 162 | `252cf7ab7950629b2b07624228b9a93f123749cc1b3d1ff2617024ed942aeec8` | 新規ID、全バイト一致・CRC |
| 同じ日本語名 B | 157 | `06e7f514e3d36f443f9a532c65e2763d3544a5baf871e985d41f565fb7c6acb3` | Aと別ID・別内容、全バイト一致・CRC |
| 10 MiB超 | 10,485,881 | `eddcf4773f20355f486a48bf38fe2752bcb28e7a016ef7abf4a1dd2b6addd45f` | 原バイト全量を直接取得・全バイト一致・CRC |

存在しない合成ローカル入力はアップロード前に拒否され、一覧は3件のまま。未登録の対照IDはDriveメタデータ経路で404。実案件の同じ応答は権限・ID・所在が不明なためUNKNOWN。欠損の確定は別途扱う。ストリームの中途断は合成ローカル短縮データで検査。Driveでの権限拒否、通信切断、上限到達は NOT_TESTED。Googleは [raw取得方法](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/get) と [ごみ箱の削除条件](https://developers.google.com/workspace/drive/api/guides/delete) を公開。本アカウントの1年保持保証とは別。

## Spaceの棚卸しと先行複製

中央と関連プロジェクトの2フォルダーの直接項目をメタデータで列挙。ファイル69件・305,153,996 B。子フォルダー内やSpace全体の使用量は含まない。保持期限・分類・正本を確認してから、大容量CI ZIP 4件・255,194,497 Bを移行候補として優先評価できる。重複はメタデータだけで確定せず、原バイトと来歴の照合後に示す。受領票・研究文書・進捗は索引として残す。動画、私的ログ、大容量原ZIPは分類・取得経路・保持条件の確認を先行。

既存Q〜Zの合成証拠コンテナーをSpaceから取得し、内部の非機密合成 `fixture.zip` だけを再圧縮せず、バイト列として複製した。Driveの直接再取得で517 B、SHA-256 `0e73968a90386e3d28dde0e1b659430d9d8a5903fc5ef3204185e03f8bc8785d`、全バイト一致、CRCを確認。別担当も同じ所有者の別セッションで、Driveから直接再取得し、元メンバーのバイト列・サイズ・SHA-256・CRCを再照合した。親コンテナーや既存案件の原証拠は移行対象に含めなかった。この試験でSpaceから削減された容量は0 B。元・新の実locatorと照合記録は非公開の受領票に記録する。

## 実行環境別

| 環境 | 検索 | メタデータ | 内容を開く | 原バイト | SHA-256 | 新規保存 | 作業領域展開 |
|---|---|---|---|---|---|---|---|
| Work Cloud | PASS | PASS | ZIP内部読取り PASS | PASS | PASS | PASS | PASS |
| Work Local | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |
| Codex Local | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |
| Codex Cloud | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |
| 通常のChatGPT | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |
| 八兵衛（Dot） | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |
| Windows PC | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |
| iPhone | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED | NOT_TESTED |

Windowsブラウザー・Drive for desktop・iPhoneのDriveアプリは利用経路候補。Q〜ZのWindows実測はDriveの結果に持ち込まない。今回の別セッションは同一Work Cloud・同一所有者。同一性の技術試験で実効の読取専用資格情報を証明していない。必要な検証経路の成立を認定条件とし、全端末で同機能を要求しない。

## 再利用とCI

[第3次 Q〜Z](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7550725987) と [用途限定の記録](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/29#issuecomment-7547870063) を参照。#35/#40の既存審査は同じ範囲で再利用。新候補は公開リポジトリの標準ランナーで期限付きのPR起動。新規Artifact・キャッシュアップロード・公開ジョブを含めない。Actionsの予算、上限停止、請求とストレージは認証済みブラウザーから確認した。個人請求の値や原画面は公開台帳から分離する。

## 標準許可条件の第13次候補

[認定済み保存先の標準許可条件](../operations/standard-preservation-permissions.md) に案件別照会を減らす候補と、Loading Museumの標準事例を記録する。採用・発効前の案件では発効済み認定票と既存の例外承認を適用する。
