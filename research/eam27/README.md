# EAM 第27次 LQ〜MD 公開用検証記録

**総合 PARTIAL｜正式受入・統合・限定実用化 HOLD**

対象は第2段階 [Draft #73](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/73) の `39de639b5cf412e2dd2b17f8397a30d223643640` / `a57655765fdd7c881fcb95e1a5ad3720f4e795e4`、第26次 [Draft #76](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/76) の `1ccc4c1613bfda4c21a961292f44887ae83cf289` / `284b54609533a6e809f4c64c5d35b71df1dfefaf`。基準は中央規約v0.5.0と [GPG-CI-LOG-ACQUISITION v1.0.0](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/2142ba7f5b03d105547d63f206b7d885c83cc3ff/docs/operations/EAM-25-Acquisition-Standard.md)。

| 工程 | 判定 | 確認範囲 |
| --- | --- | --- |
| LQ | PARTIAL | #73〜#76と対象Gitオブジェクトを照合し、隔離復元。第26次本人用再開原ZIPは今回未取得。 |
| LR | UNKNOWN | 現用正本、管理責任、確定票、独立下限、実効更新権限は未確定。 |
| LS | PARTIAL | WindowsローカルでEdge・Chromium・WebKit各13/13。物理キーボード・マウスの手動受入は未試験。 |
| LT | NOT_TESTED | iPhone実SafariとChatGPT添付プレビューはそれぞれ未試験。 |
| LU | HOLD | 第2段階閲覧・監査限定の技術範囲を確認。正式受入、統合、実用開始は保留。 |
| LV | HOLD | 既保全3件を別担当が直接再取得。全バイト3/3・CRC60/60。現用台帳反映0。 |
| LW | HOLD | 実案件由来の隔離9/9。既存受領票と再取得物の同一性に未解決の差異があり、正式登録を停止。 |
| LX | PARTIAL | 同一ボリュームの2領域で合成試料の保存・読戻し・隔離復元を確認。通常セッションの書込みは拒否。正式認定は未発効。 |
| LY | NOT_TESTED | 所有者が指定した外付けSSDの識別・保存・再接続試験は未実施。 |
| LZ | PARTIAL | Linux候補の設計と試験票。実機は未試験。 |
| MA | PARTIAL | 隔離の世代下限15/15。実基盤での独立性・時点はUNKNOWN。 |
| MB | PASS | 受領票から確認を再利用する簡素化案を作成。運用導入は未実施。 |
| MC | PARTIAL | 既存正式CI 2 Runの6ジョブで、取得したジョブ本文のcheckout表記を照合。今回の正式CIは0。 |
| MD | PARTIAL | 実装担当とは別のCodex担当による技術照合。実機受入、正式保全と正式統合は別判定。 |

[確認手順と簡素化案](operations.md) ・ [合成閲覧デモ](demo.html)
