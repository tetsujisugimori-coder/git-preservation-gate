# EAM第20次 HX / IA / IB：読取証拠審査

2026-12-14 09:48–09:52 JST。EAM20案件照合担当（統括から委任、同一Dot Cloudの別担当）、GitHub連携、Cloud Chromeの既存セッション、Linux Git 2.56.1 / gh 2.46.0 / curl。既存の保全担当と切り分けた記録照合であり、認証資格や物理基盤の独立、既存各保全先への全バイト再取得は主張しない。新規保存・書込み・CIなし。現用原稿は不参照。

| 対象 | 判定・今回の直接観測または先行記録 | 追加条件 |
|---|---|---|
| HX / IUM #124 | Run 48615311491 attempt 1、job 149398434524成功をGitHub連携・公式Actions画面で直接確認。対象HEAD b6d83a6583edeae6742f195473e89728c3e17e80、固定tree 56992431d8c5c46d76fd70e6df15020d6fb0b747（既存記録）。Artifact 16439365030 は 1,524,511 B・SHA-256 1a1ab82e83dc221d7dd790a186a50e1505600f8d2c625308bc7217cb1829ae51・有効、12月25日03:22:58 JST失効。Artifactの期限を原ログに転用不可。| 一括原ZIP・期限UNKNOWN。匿名GitHub RESTのattempt/1/logsとrun/logsは403（権限要求、署名URL遷移前）。Dot Cloudのgh未認証。公式Actions画面は「Sign in to view logs」、Cloud Chrome既存ログインなし。連携はJobおよびArtifactのみで、一括ZIP未取得。ギャラリア未接続。既存承認済み資格で公式Actionsの「Download log archive」から該当attemptを取得するか、既存のActions:read資格に限り認証済みAPIを使用。新規CIを使わず、成功時に限定して署名URL非公開・ZIP構造/全CRC・SHA/サイズ・実checkout/来歴・独立再取得・保持を確認。既定12/22点検を維持。|
| IA / Loading Museum | 認定第1号の既存3件は、第19次に原物の存在とSHA/サイズ/来歴キーを旧台帳と照合済み。現用台帳の主一覧に欠落しても原物欠損ではない。保全維持、主一覧正式反映0。新たに個別原物の全バイトを再照合したとはしない。 | 現用正本と独立世代下限の両方を確認後、Math-Art既存3件保持と重複/同一性を照合し、限定承認範囲の追記のみ。隔離候補で停止。 |
| Calculator #147 | 期限失効後にLibrary原ZIP 27/27直接復元済み（404,210,656 B、CRC30,606）、第19次の標準事例を再利用。 | 正式長期保全への自動昇格なし。 |
| Calculator #152 / 管理#146 | BP〜CE成功27＋初回FAIL1、認定Drive第2号正式保全28/28、別担当直接再取得と全バイト一致28/28、CRC30,884、411,761,618 B。運用保持2027-12-31 23:59:59 JST。最短失効12/16 00:45:11 JST、認定先退避済。 | 既定の失効後点検・定期点検を維持。EAM正本登録は別で0。 |
| Orchestration #26 | 本試験/別SV原ログ148,274 B、CRC50/50、正式2/3。旧FAIL診断選定原票40,224 BはC1・Library一時退避、正式受入HOLD。 | 独立障害領域が適格な重要原証拠用の認定先。Drive第2号への流用禁止。 |
| 城郭パーツ #96 | 固定HEAD c7c31d32a4364460fea07395b45d310b4e0bf023／tree df174a0e9c91ba580a9c116731df59cd0a658c8a、正式CI36/36・原証拠56 ZIP 1,269,199,054 Bの既存結果を再利用。 | 長期原証拠認定、実効ACL、1年以上運用保持、独立障害領域復元は未確定でHOLD。 |
| Historical Source Atlas #78 | 一般CI原ログ3/3正式、61,471 B、CRC6/6、認定先から独立再取得・全バイト一致3/3。Artifact 16111424949は環境記録・未審査画像で正式保全HOLD。 | 既存正式ログは再転送不要。受入Artifactの分類審査、旧14/16 FAILとの差分、正式公開は別。 |
| Memo-Nexus #473 | Run 48614451458 attempt 1、4 Artifact全件有効を連携で再確認、最短12/25 03:17:55 JST。既存5点暫定退避と読戻しの照合結果保持。C1×4、WebKit CU×1、正式0/5。 | 重要原証拠の認定・別障害領域、およびWebKitの分類確認。個人原稿経路と分離。 |

## 容量規則

- [正式第2号認定票（main）](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/main/docs/operations/es-drive-long-retention-002-20261213.md)、[発効PR #64](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/64)：2026-12-13 07:15:48 JST発効。非共有専用域、分類確定非機密一般CI原証拠、新規保存。重要・分類未確定・現用原稿等対象外。受領後は原則1年以上保持、 provider不変保証UNKNOWN。
- 第2号固有の70%注意 / 85%分散検討 / 95%緊急以外の新規保存停止を維持。中央一般80%警告 / 90%保存前個別確認（原則毎月）も別欄で併用、緩い判定を優先しない。容量不明時は該当案件を審査に戻す。
- [中央#31：第19次と成果別リンク](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7680595540)、[正式2案件](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7673256436)、[Atlas](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7673861762)、[Orchestration](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#issuecomment-7673233988)、[城郭パーツ](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96#issuecomment-7550679828)、[Memo-Nexus](https://github.com/tetsujisugimori-coder/memo/pull/473#issuecomment-7661011837)。

Atlas受入Artifactの公開RESTメタデータを今回直接取得（HTTP 200）：16111424949、Run 47936877607、325,366,361 B、未失効、失効予定2027-03-08 07:42:21 JST。実データの開封・再転送はしない。Calculator初回FAILの公開REST再取得は今回13秒でタイムアウトし、中央の正式受領票で確認済みの失効・保全記録を使用。
