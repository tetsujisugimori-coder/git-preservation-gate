# EAM 第26次 LC〜LP 隔離開発
所有者承認は [第25次レビュー](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/75#issuecomment-7696773644)。対象は第25次隔離試作の固定HEAD 45f8d1793c65f3979d421915e54cc926be04aea2 を基礎とする第26次の隔離試験。第2段階の [Draft #73](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/73) は物理実機未試験で正式受入・統合HOLD。第3段階限定実用化もHOLD。
- `python3 research/eam26/manager/build.py research/eam25 /tmp/EAM-26-Manual-Preservation-Manager.html --fixtures /tmp/eam26-cases.json` で操作HTMLを構築する。
- `node research/eam26/manager/verify-cases.cjs research/eam25/engine.js /tmp/eam26-cases.json` で自己適用を含む実案件由来9件を隔離再現する。
- `cd research/eam26/model && python3 -m unittest -v` で独立世代下限、容量予約と世代競合の43件を隔離試験する。
- Loading Museum #107 は既存原証拠3件の同一性を再照合。2個の公式Artifactと従来の集約ログを個別に比較した。現用台帳の最新性等はUNKNOWN、正式反映0件。内包ログには2つのジョブの実checkoutがあり、原ZIPに単一の対象HEAD/treeを付与しない。
- 本番容量予約、現用台帳更新、外部サービスへの自動保存や通知はこの候補の適用範囲外。共通設計は候補として既存7 Issueに共有。
固定結果の公開参照はこのDraftと先行PR。本人用資料と配布・復元ZIPは所有者Libraryへ提出する。
