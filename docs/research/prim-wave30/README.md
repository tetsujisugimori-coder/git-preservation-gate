# git-preservation-gate 第30次 PRIM（研究専用）
操作版 PRIM.html、JavaScript不要の PRIM-Static.html、Windows用 START-PRIM.cmd。公開版は合成データのみを同梱。本人用の監査入力はここに含めない。GitHub/EAM APIへの接続・承認送信・マージは実装されていない。
実験手順：同名2件を選び並べ替える。選択がIDに従うことを確かめ、模擬の循環・下流阻害を見る。候補票は実承認ではない。Node原票の再現は `node test.cjs`、単体HTMLの再生成は `python3 build.py`。
- [草案](PR-Integration-Standard-v0.1.0-DRAFT.md)：未発効。現行の受入条件は変更なし。
- [読取り結合契約](PRIM-CI-EAM-Contract.md)：CI、EAM、承認を相互代用しない。
- [独立審査](Independent-Review.md)：初回誤リンクのRED・修正後の再試験、実機と正式保全の残件。
