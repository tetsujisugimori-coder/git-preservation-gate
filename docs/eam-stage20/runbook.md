# 再開手順と作業ログ
作業日：2026-12-14 JST。主実行：Dot Cloud Linux 6.18.64、Git 2.56.1、Python 3.12.16、SQLite 3.53.1、Node 24.24.0。八兵衛が受入基準、組み込み、固定、納品、記録を担当。独立の調査担当がPR/CI/規約、案件担当が原物・期限の記録と既存Actions画面、物理担当が接続可否と障害条件、実装担当が統合エンジン、UI担当が表示と試験票、別の担当が独立再実行・反例と配布受領、別担当が共有先を確認。同一クラウドから別クローン・作業域で実施。異なる物理機や資格情報の独立は証明していない。Codex Localは未委任、ギャラリアはオフライン。

## 再開
1. 本体基準 #70（HEAD a857d1853d15f4740e026ec859333fee0ae01f81/tree 3ab2b722b296899e3103f79e60a0dbeafc0216f2）の先の候補を独立取得・確認。bundleを使う場合は新しい隔離作業域で clone し、git fsck --full --strict と git log -1 --format="%H %T" を受領票と比較。
2. tools/evidence-archive-manager 内で python -B -m unittest discover -v。Nodeの補助試験は node test_review_logic.cjs、ブラウザーは Playwright導入済み隔離環境で python -B review_browser.py。python -B build_review_snapshot.py は合成固定見本だけを読む。個人データを私的閲覧から公開出力へ流用しない。
3. #65以前のCIの取得履歴と元の失敗は残す。正式CI起動前に現行規約・案件要件と認可済み保全経路を仮定でなく確認。公開refとCIが自動起動するDraft作成は別。直接mainに入れない。
4. 独立世代基準を本人限定の別障害領域から直接読み取れた場合にのみ、Loading隔離候補を元受領票と再照合。反映対象と元世代の同一性・明示承認を再確認。
5. ギャラリアや外付SSD・Linuxは physical.md の順。外付2TBは実務保全に使う前にOmarchyの媒体用途を解消する。現用値・旧データには故障注入しない。
