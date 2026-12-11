# BS–CD補足｜優先HOLD案件・保存技術の連携・独立審査

2026-12-11 19:52〜19:55 JST、Work Cloud Linux 6.18.64 x86_64、Git 2.56.1、GitHub連携。統括から別サブエージェントへ読取り調査（CC・CA・BZの根拠確認）を委任。既存PR、審査、Actionsメタデータ、公開PRのGit refを確認した。原証拠の新規取得・移行、CI再実行、権限変更は実施していない。下記の以前の原票照合は、固定版に掲載された既存記録の判定。

## CC 優先案件

| 案件・GitHub上の状態 | 固定HEAD / tree | 確認した技術・正式CI・証拠 | 実機・保全・受入の残件 |
|---|---|---|---|
| [城郭パーツ #96](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96) Open / Draft | `c7c31d32a4364460fea07395b45d310b4e0bf023` / `df174a0e9c91ba580a9c116731df59cd0a658c8a`（Git ref直読） | 固定版20ワークフロー成功、既存記録36/36ジョブ成功。原物56 ZIP、1,269,199,054 Bを本人用Libraryへ保管し、既存の別担当で再取得・照合。成果物36 ZIP、一括原ログ20 ZIP。 | **HOLD**。前回のギャラリアは保存先の読取点検のみ。別フォルダーが同一ボリュームにあること、継承読取許可があることを観測。案件が要求する実効アクセス、1年以上の運用保持、別故障領域からの復元を確認し、制定・マージを個別判断する。[固定版保全記録](https://github.com/tetsujisugimori-coder/castle-3d-parts/pull/96#issuecomment-7550679828) |
| [Historical Source Atlas #78](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78) Open / Draft | `04bd3ae4eaa07e46ae604071f51ee5262df23d3a` / `0be03833886880bdcb374c1d9bfa937b1ee3f70d`（Git ref直読） | 史料・技術限定PASS、正式3/3成功。既存監査は本人用保全先とGitHub原物のCI原ZIP 325,366,361 B全一致、CRC 2,256件。採録原ZIP 1,680,630 Bは同一treeの別ローカルHEADの証拠。 | **HOLD**。認定保存先、実効取得、案件の保持期間、原ログZIPとrun/attempt/HEAD/treeの結合、巻第十公開の個別承認。iPhone等の追加実機要否・状態は対象記録から **UNKNOWN**。過去の別系統FAILは維持。[独立監査](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78#pullrequestreview-6231968108)・[受入審査](https://github.com/tetsujisugimori-coder/historical-source-atlas/pull/78#pullrequestreview-6272496447) |
| [Codex-Orchestration-Lab #26](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26) Open / Draft | `d11c06bb3b59426e8a9e4c6bf715c5fed80c0066`（GitHub PR metadata） / `26168a1eaabc2cbc4e5cb8a70f292adff4a606cc`（固定審査記録） | 限定技術PASS、正式2ワークフロー4ジョブがWindows/Ubuntuで成功。初回原ログ2本123,555 Bと修正後188,498 Bの保管、直接再取得・照合は既存報告。第7次のGit経路ではtreeを直接取得できず、固定審査記録を参照。 | **HOLD**。原物の認定保存先と実効アクセス・1年運用保持を確認。Windows runnerは実機を代替しない。B5 0/56・未承認、エージェントマージ禁止、既存FAIL/SKIPは維持。[固定技術再審査](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#pullrequestreview-6287255978) |
| [Memo-Nexus #473](https://github.com/tetsujisugimori-coder/memo/pull/473) Open / Draft | `71880357178a121e9f3a80d761d20e952a32d470` / `ce588ca545a171396e84081a53a00c0e68b43f3e`（Git ref直読） | 隔離合成限定PASS。主要 [Run 48614451458](https://github.com/tetsujisugimori-coder/memo/actions/runs/48614451458) の4/4成功をAPI確認。Artifacts 4件、計4,715,293 BはAPI上未失効。最初の失効は2026-12-25 03:17:55 JST。後続候補 #477に親版と #472 の既存成果物原ZIPの直接再取得・独立全バイト照合の記録あり。 | **HOLD**。run全体の原ログZIP・認定長期保全、ギャラリア通常Edge GUI・実NTFS・外部媒体、日常利用、Draft解除、マージ・本番。後続候補 #477 は救済・外部記録を追加したが、実旧版の同一プロファイル再使用FAILと両側巻戻り時の最新性UNKNOWNを記録し、正式CI未受入。先行記録を混ぜず新規審査。[#473追加審査](https://github.com/tetsujisugimori-coder/memo/pull/473#pullrequestreview-6287049979)・[#477](https://github.com/tetsujisugimori-coder/memo/pull/477) |

4案件の重要原証拠は非機密一般成果物の一時受け渡し認定の適用対象外。認定・案件契約が成立した後に初めて、原物・受領票・run・ハッシュを固定でき、直接復元できる1点を候補化する。現段階は対象を選定・移行せず旧証拠を維持。未取得・期限接近・権限未確認は欠損と区別する。

## BZ 研究連携

既存 [Storage Reliability Lab #1](https://github.com/tetsujisugimori-coder/storage-reliability-lab/issues/1) はA–Tの作業正本、[Memo #476の引継ぎ](https://github.com/tetsujisugimori-coder/memo/issues/476#issuecomment-7617618119) を明示している。中央 [#48](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/48) は同時巻戻り・外部世代台帳、[#46](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/46) は競合・証拠記録消失の接続先。

- SRL担当はSQLiteトランザクション・原子的な保存・OneDrive等同期の競合、ファイルシステムと媒体障害、バックアップ・復元、共通技術の対照。中央担当は規約、認定・監査、EAMへの適用、証拠状態と横断案件管理。
- 共通の故障対照は強制終了、SQLite破損、旧版復帰、容量不足、SSD切断、同期衝突、複数プロセス同時更新、復元、最新世代、履歴と現行状態の不一致。試験は合成領域に限定する。ローカルで整合が確認できても台帳・本体の同時巻戻りがあり得るため、障害領域を分けた最新世代の観測がない場合は最新性UNKNOWNとする。
- 次の共有は既存 #1 の研究対照に追記し、中央 #48 に適用境界を残す。新規Issueは不要。

## CA 独立審査の記録様式

固定版、委任元・委任先、実行または委任識別子、審査内容、根拠・結論、結果受領時刻を1件に記録する。証拠の実ID・資格情報の内容は本人用記録にのみ保持する。

| 軸 | 記録する根拠 |
|---|---|
| 担当主体 | 調整役が発行した委任の記録、別タスクであることが追跡可能な実行ID、返答の差出主体と時刻。表示名・タブ名だけならUNKNOWN。 |
| 実行環境 | OS、runner/Work環境、共有するクラウド基盤、端末の同異。判定できない基盤差はUNKNOWN。 |
| 作業領域 | 原作業領域とは別パスへ新規取得した操作記録と識別子。同一障害領域にあるかも別記。 |
| 取得経路 | 保存先のオブジェクトから直接取得した手順、取得時刻とハッシュ。実装担当からバイトを受け取る方式は別経路の自己照合として記録。 |
| 資格情報 | 同一所有者／別アカウント、要求された権限・観測された範囲。別アカウントは必要な案件に限定。 |
| 判断過程 | 固定版・原票を指定して独自の検査を実行し、根拠から独自に判定した提出記録。調整役はその結果を取りまとめる。 |

共通の識別項目はrepository・PR・HEAD・tree・試験仕様版・原物SHA-256・証拠ID・担当実行ID。ルートが別名を付けるだけでは主体の独立性を証明できない。案件の契約が許容する範囲で、同一所有者の別担当・別作業領域による直接再取得を有効な技術観測として保持する。

参考は [Orchestration #26](https://github.com/tetsujisugimori-coder/Codex-Orchestration-Lab/pull/26#issuecomment-7598611679) の実行・領域分離、[Execution Trust #10](https://github.com/tetsujisugimori-coder/execution-trust-lab/pull/10#issuecomment-7598612840) の固定試験と試行識別、[Hachibei #53](https://github.com/tetsujisugimori-coder/Hachibei-Lab/issues/53) と [#54の独立再審査](https://github.com/tetsujisugimori-coder/Hachibei-Lab/pull/54#pullrequestreview-6038926312) の正本経路・別取得領域・固定版監査。
