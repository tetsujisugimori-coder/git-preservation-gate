# 独立技術審査（第30次 PRIM）
環境：Dot Cloud Debian 13 / Node 24.24.0。実装担当とは別の審査担当。同一クラウド環境で、別ホスト／別資格情報の独立性を証明するものではない。
- 初回 10/11。RED：JSONのrepoに相対パスを受理し、PRリンクが誤参照。ローカル表示のみだが修正必須。初回配布HTML SHA-256先頭 b4514b1f、JS 717e2ebc。
- 修正：owner/repo厳格型とパスセグメント検査。GREEN 15/15。初回の10項目、相対パス3種と配列型拒否、単体HTMLへのJS完全埋込を照合。
- 初回版の配布スクリプトによる別個の模擬DOM操作 9/9：初期表示、同名別ID、並べ替え保持、コピー成功・拒否、破損JSON時の保持、スコープ切替、HEAD変更失効、全解除。これは実ブラウザー試験ではない。
- 修正版の操作HTML SHA-256 9ee8c2f6f95a518cc9a896bcbccaea84786b69b72abf05e176042db9a90dfac0。
- 静的HTML SHA-256 4d1ab63e6652dd30558bcf141f61de904f1f9d79221f44889a8c34993dcf1e18。
- 実装担当のNode原票はTEST-NODE.txt。CI・権限断・同時マージ等の実動作はNOT_TESTED。PRIMに書込み経路なし。実ブラウザー・端末 NOT_TESTED、正式CI・長期保全 HOLD。
