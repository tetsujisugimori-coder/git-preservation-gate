# EAM第26次 LE｜複数実行・複数checkoutの原証拠来歴
**判定：実資料のジョブ・範囲照合PASS。標準化および正式なEAM登録HOLD。** Loading Museum 31メンバーZIPは1つのRun・attempt内に、AppleとMacintoshの異なる対象checkoutを含む。2つのRunを含む実物は今回の検証範囲外。設計は複数Run・attemptにも適用できるよう、範囲単位で来歴を持たせる。
## 検証した実資料
親証拠ID `LM-48236119348-attempt1-logs`、111,152 B、SHA-256 `94ad8be5ad340398dedf32f8d511ca593f5b62a1324a70301b4f803b827b4d88`。認定Driveと先行Library保存版の全バイトが一致し、全31 ZIPエントリーのCRCを再検証。親のハッシュは受領した原ZIPそのものを特定する。
| 範囲 | Run / attempt / job | 対象の実checkout HEAD / tree | 判定 |
| --- | --- | --- | --- |
| `1_fixed (apple, …).txt` と `fixed (apple, …)/` 以下、全16メンバー | 48236119348 / 1 / 148071524638 | `d4c991da206aba05436f9fa42560c408da1e7dd8` / `a30cafe8b23a8d3950dfde30e616d2f331d8e537` | ジョブ上の来歴を確認。success |
| `0_fixed (mac, …).txt` と `fixed (mac, …)/` 以下、全15メンバー | 48236119348 / 1 / 148071525096 | `9716db190532b0cf437d5ee2bfa54c3ca6ce972c` / `abc5183e3b9b7aa20677fbff51904bdb574f7e70` | ジョブ上の来歴を確認。failure |

各jobでGitHub Jobs API、Git Commit API、ZIPの `6_Check actual HEAD, tree and clean checkout.txt` の14行目と、対応する公式Artifactの `candidate.txt` を照合した。同ログ15行目および各Artifactの `harness.txt` は共通ハーネス `ebd221f39861006dfa447a1c12bf6affa0fcd35e` / `5a5f137c9a9b7eb2d68002c01761f42e1142dce0` を示す。Run HEADはこれと一致した。jobへの配属は31/31。初期化や終了ログまで全行が対象checkoutの実行出力だという扱いは行わず、対象・ハーネス・オーケストレーションの役割を別記する。対応Artifactはstep 9で関連付けられ、親ZIPの中身として扱わない。
[実行結果](https://github.com/tetsujisugimori-coder/Loading-museum/actions/runs/48236119348/attempts/1) · [Apple対象コミット](https://github.com/tetsujisugimori-coder/Loading-museum/commit/d4c991da206aba05436f9fa42560c408da1e7dd8) · [Macintosh対象コミット](https://github.com/tetsujisugimori-coder/Loading-museum/commit/9716db190532b0cf437d5ee2bfa54c3ca6ce972c)
## データ契約案
| 記録 | 必須項目と判定 |
| --- | --- |
| 親証拠 | 安定した証拠ID、原ZIP全体のSHA-256、サイズ、形式、取得経路・観測時刻・原受領時刻（欠測可）、保存・照合票参照、原物照合判定。出所を立証できる範囲を記録 |
| 来歴範囲 | 親証拠ID、安定した範囲ID、repository、Run ID、attempt、Job ID（欠測時は明記）、ZIPメンバーと範囲・照合方式、来歴判定、未確定理由。入手済みのログではjob名やZIP内の並びに加えて公式APIや該当stepを照合 |
| checkout観測 | 対象・ハーネス等の役割、期待HEAD/tree、観測HEAD/tree、証拠のメンバー・行またはバイト位置、Gitオブジェクト照合、照合時刻。実行レベルのRun HEADは別欄 |
| 関連証拠 | 方向・関係型・相手の証拠IDを保持。親ZIPの範囲、別個の公式Artifact、別attempt、別版ZIP、派生抽出物をそれぞれ区別。派生物は元のZIPハッシュを参照 |
| 監査状態 | 原物照合、範囲帰属、実checkout、受領票照合、現用台帳世代の判定を別々に保持。元ZIPが一致しても、未確定範囲を補完せずに明示 |

範囲のキーにrepository・Run・attempt・Jobを含め、メンバー指定にはZIP内順序とパスを保持する。重複名を曖昧に参照できないようにし、メンバー内の一部分を扱う場合はゼロ始まり半開区間の非圧縮バイト範囲と、その範囲を決めた検証手順を使う。文字表示の行番号は補足とする。全体来歴をPASSにするには未確定範囲、矛盾、意図しない重複が残らない条件を規約に明示する。過去に作成した照合票の対象は、親証拠ダイジェストと、審査時点の来歴票の版・ダイジェストに固定する。再照合で追記する場合は旧票を残す。
## 共通標準とEAMの改訂候補
発効済み `GPG-CI-LOG-ACQUISITION` v1.0.0の項目2は、正当な対象版が複数ある場合にjobごとの期待値を記録する。項目14は、台帳登録時に適用承認・世代と下限・更新権限・重複・同一性を求める。複数jobを観測する根拠は現行標準にある。第25次Stage 3の受付は単一HEAD/treeを要求するので、正式登録の実装には来歴範囲の参照と、親ZIPに対象版の単一値を要求する条件の変更が必要。複数Run・attemptの素材を新たに束ねる場合は各公式attempt ZIPを個別の原物として保持し、束ねたものに派生物IDを付与する。現存する先行保存物の履歴と失敗結果は継承し、将来の別取得物で置換しない。
[共通標準v1.0.0](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/2142ba7f5b03d105547d63f206b7d885c83cc3ff/docs/operations/EAM-25-Acquisition-Standard.md)

| 追加対照案 | 期待結果 |
| --- | --- |
| 同一Run・attemptに2つの対象checkout | 異なる来歴範囲を両方保持し、トップレベルの対象HEAD/treeは空欄 |
| 別attemptでjob名が再利用される | attemptの別キーで保持。先行failureと再実行successを個別に記録 |
| 別Runをまとめた派生ZIP | 派生IDへ原ZIPの親参照を記録。各原ZIPの判定が派生ZIPの判定へ自動継承しない |
| 同じRun・attempt表示の4/31メンバー版 | 異なる内容ハッシュとして保持。4メンバー版の現行取得を過去31メンバー版の再取得扱いにしない |
| 来歴範囲の不明・重複や不一致 | 原ZIP同一性の実測と来歴判定を別保持。根拠不足の範囲をUNKNOWN、明白な矛盾をFAILとして審査を止める |

上の表は設計対照。実資料で確認したのは単一Runの2種類のcheckoutと先行保存版比較。複数Runの正式登録・実運用・規約の発効は未実施。上記比較は第26次の委任先がWork Cloudで実行した。第26次原票の独立技術審査は別工程。
