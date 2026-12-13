# FP・公開用合成展示の試験
- 実行担当: root からの委任（gpg_ui）。Dot Cloud Debian 13.7。同一管理クラウドの独立作業ディレクトリ。所有者実機・別物理基盤ではない。
- 試験原票: `FP-browser-results.json`（UTC開始・終了、独立30条件×各幅×各エンジン、個別判定）。Chromium と Linux WebKit WPE の各 320/375/390/430/768/1280 px、合計 360/360。
- 確認: file:// 直接起動、3つの初期画面、表示件数、絞り込み、Enter による画面切替と詳細、正式保全と手動復元が異なる合成対照、17場面、横見切れ、保存先オフラインと所在不明・不在の区別、ページ例外・外部要求なし。
- 最初のWebKit試行はPlaywrightの `offline:true` で file:// 自体を拒否。page.goto の「WebKit encountered an internal error」を個別再現。WebKitは同じ静的ファイルを通常の file:// 文脈で開き、HTTP(S)要求をテスト側で遮断する構成に整えた。この変更はテスト条件であり、成果物は同一。
- 未試験: 実iPhone Safari、Windows実機、読み上げ、実運用台帳、実Drive接続、原本の照合・保全認定。公開用ファイルは完全な合成。表示判定は同じブラウザー内での説明模型であり、ストレージ実証は別原票を参照。
- 再開: node と Playwright を用意し、必要に応じて `PW_MODULE`、`CHROMIUM`、`WEBKIT` を指定して `node ui-test.cjs`。既存試験原票の上書きを避けるため、別フォルダーに複製して実行する。
