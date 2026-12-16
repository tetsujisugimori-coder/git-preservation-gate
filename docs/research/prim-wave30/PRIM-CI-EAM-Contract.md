# PRIM・CI・EAM 読取り結合契約 0.1（草案）
PRIMの台帳は観測、CIは実行記録、EAMは証拠保全。どの記録にもマージ許可を付与しない。

- PR固定キー: repositoryId + PR number + HEAD SHA + base SHA + HEAD tree SHA。表示名やブランチ名を同一性に使わない。
- 取得票: observationId, source, observedAtUTC, generation, parentGeneration, independentFloor（未確定ならnull）, coverage（COMPLETE / PARTIAL / UNKNOWN）、鮮度。再取得は新たな観測で旧票を上書きしない。
- CI: workflow, event, runId, attempt, jobId, actualCheckoutSHA, actualCheckoutTree, conclusion。PR merge-refなら期待HEADと実checkoutの親を照合。旧HEAD/baseの成功を現版に転用しない。必須ジョブ一覧取得不能はUNKNOWNで、見えているチェック数は代替不可。
- EAM: evidenceId, kind, 由来run/attempt/job, SHA-256, bytes, CRC, expiresAt, retention, independentReadback, receipt。原Run ZIP、原Job ZIP、原Artifact ZIP、加工物、納品ZIPを別種にする。
- 承認候補: 対象キー、差分、許可する操作一つ、条件、失効条件、期限。新HEAD/baseなら再審査。画面選択、文案生成、所有者明示承認、実行権限を記録上も分離。
- 権限喪失・部分取得・世代巻戻り・異なるRun/attempt・対象不一致はUNKNOWN/HOLDとし、以前の観測を現在値として扱わない。タイムアウトは「操作未完了／結果不明」を分け、再操作を発行しない。

EAM第29次 #83 は未統合。現用正本、最新世代、実効更新権限、実基盤独立下限はUNKNOWN。Drive #001は既存特定案件、#002は認定範囲内の非機密一般CIのみ。Libraryの一致は受渡しの検証で長期保全や正式receiptではない。外部台帳・本番APIの接続は本版に含まない。公開版に保存先の実識別子、ACL、本人限定原物を載せない。
