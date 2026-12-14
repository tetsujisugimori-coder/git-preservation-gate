# 工程 IF：画面と狭幅の試験記録

- 判定：**PASS（公開用合成HTMLの確認範囲）**。物理iPhone・実Windows閲覧・実台帳への接続は **NOT_TESTED**。本人用は読取専用の既報参照控えで、現用台帳スナップショットではない。
- 実行者：実装担当 EAM第20次・画面担当（八兵衛から委任）。環境：Dot Cloud同一ホスト、別試験プロセス。2026-12-14 09:49–09:52 JST。ツール：Python 3.12.16、Playwright 1.62.0、Node.js 24.24.0。
- 確認対象：EAM-20-Review-Center.html、17,312 B、SHA-256 3c22fca84d5fc0c0a14c25549bb1efd7ed5e60553ae93a7717e9760178b4247d。
- file:// の実操作：Chromium 141.0.7390.0、WPE WebKit 26.5。各320/390/1280px ×22項目、合計132/132。Chromiumはオフラインフラグ有効、WPEはHTTP(S)をルート遮断し試験中の外部リクエスト0。WPEにオフラインフラグを併用した最初の試行は内部エラーでfileを開けず、WPEのOSオフライン機能やiPhoneの通信状態を保証しない。
- 初回不合格：日付不明値が環境のロケール比較で先頭に出る反例をNode VMで発見。日付不明を明示的に最後へ。選択欄の正確なラベルを取得できない反例を両ブラウザーで検出し、可視ラベルと同じ明示ラベルを追加。同一試験を再実行（RED/GREENログを保存）。
- Node VMの模擬DOM：17/17。実ブラウザーの結果には加算しない。
- 独立審査とは別の実装担当試験。ブラウザーは同一クラウドで実行、合成画面のみ、OS・物理実機認定および正式CIに流用しない。
- 統合エンジン build_view が同梱用合成入力を処理し、出力部分を生成。監査：FIXTURE_MATCH=1、MISSING_LISTING=1、読取専用候補=1。容量：実績85%、固定対照の予測85%、WARN_80。第1段階HOLD、最新性UNKNOWN。教材の操作用数値（76%、6 GiB等）とは別枠。生データや保存先識別子をHTMLに埋め込まない。
- 再実行：python build_review_snapshot.py <EAMツールのディレクトリ> 、node test_review_logic.cjs、python review_browser.py（既設のPlaywright Chromiumが必要。WebKitは環境変数 EAM_TEST_BROWSER=webkit、別バイナリは EAM_TEST_BROWSER_BINARY）。画面のみの試験で保存やネットワーク接続は行わない。
