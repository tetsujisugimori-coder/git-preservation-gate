# EAM 第20次 | HU〜IJ
状態：**PARTIAL、統合候補／第1次限定完成・正式運用 HOLD**。既存認定と原証拠は変更しない。

- [受入条項](acceptance.md)・[PR関係/統合順](integration-map.md)・[本体機能対応](../../tools/evidence-archive-manager/INTEGRATION-20.md)
- [操作可能な確認室](../../tools/evidence-archive-manager/EAM-20-Review-Center.html)／[実機確認票](../../tools/evidence-archive-manager/EAM-20-iPhone-test.md)
- [実案件・原ログ取得](cases.md)／[読取原票](case-route-evidence.md)／[移行隔離手順](migration.md)／[物理認定票](physical.md)／[中央容量票](capacity-receipt.example.json)／[共有先台帳](collaborations.json)

| 工程 | 状態 | 根拠と停止点 |
|---|---|---|
| HU | PASS | Git objectと実差分、旧CI結果を照合。#65は#70の厳密な祖先。 |
| HV | PASS | 12の受入条項を実装前に固定。要件の成立判定とは別。 |
| HW | PARTIAL | EAM既存operationsに共通監査・世代・容量・完成管理を接続。実サービスへの保存・真正認証は非接続。 |
| HX | HOLD | 認証済みギャラリアで既存Runの取得実績あり、今回の認可済み原ログ取得・独立再取得は未成立。新規CIなし。 |
| HY | PARTIAL/HOLD | 第19次にArchive/Vaultは同一NTFS C:。今回オフライン。認定・実効権限試験なし。 |
| HZ | PARTIAL | 合成外部基準・世代CAS・旧内容・中断等の対照。全証人が共に巻き戻る場合はUNKNOWN。現用最新性を保証しない。 |
| IA | HOLD | Loading既存保全は維持。掲載漏れ3件は原物欠損でない。現用正本書込みなし。 |
| IB | PARTIAL | 7案件の既報と現物件のメタデータを照合。新規正式保全なし。#147の期限後復元は正式保全と別。 |
| IC | PARTIAL | 実使用と予測、共通80/90、保存先固有70/85/95を区別。合成予約と隔離SQLiteのみ。 |
| ID | PASS設計 / NOT_TESTED実機 | SSDはOmarchy起動媒体を優先。到着・独立媒体・暗号化・回復経路は未検証。 |
| IE | PARTIAL/HOLD | 隔離再構築候補・出力・元世代再確認を試験。本人正本と独立下限を確定できず。 |
| IF | PASS限定 | 合成単体HTMLと読取専用の本人向け状況票を分離。PC・携帯幅のブラウザーのみ。 |
| IG | PARTIAL | ローカル単体・統合・回帰・故障対照、ブラウザー。正式CI、Windows/物理iPhone未実施。 |
| IH | PARTIAL | 同一クラウドで担当と作業域を分離。正式保全・別障害領域での照合なし。 |
| II | HOLD | 技術候補のみ。正式CI・実運用・真正な独立世代基準・現用移行／正式受入・マージ・公開なし。 |
| IJ | PARTIAL | 共同研究の共有先を既存Issueに限定。投稿／読戻しの実績は管理Issueの追記で区別。 |

この実装は任意の「確認済み」フラグから認定・許可を発行しない。組織・物理・権限の独立性、および複数システム間の外部アンカー更新の原子性は別の運用設計が必要。以前の正式CIはこの固定候補に流用しない。
