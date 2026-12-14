# EAM 第25次 手動保全管理の隔離試作

対象は保全依頼、待ち状態、保存・独立照合の受領票、登録審査と確定、故障対照、実案件資料を用いた隔離再現。操作HTMLは配布先のブラウザーだけで動作する。保存先認定、容量、承認役、台帳世代、独立下限は隔離用の値。実案件由来の固定情報は `cases.json` に由来と使用範囲を記録する。認証や保存先への通信は生じない。

## 手元での再現

```sh
python3 research/eam25/build.py /tmp/EAM-25-Manual-Preservation-Manager.html
node --test research/eam25/engine-tests.cjs
```

生成したHTMLをブラウザーで開く。フォーム、作業管理、故障実験室と事例集が同じHTMLに含まれる。ブラウザーの保存が利用可能な場合は IndexedDB の単一トランザクションで、確定直前の現在状態の読取りから比較、書込みまでを行う。保存が利用できない場合は一時モードを表示する。再開手順は配布再開ZIPの README.md を参照。

ブラウザー試験は Playwright 1.62、Chromium と WebKit を使用する。用意したランナーは次のように実行する。既存ChromiumパスやPlaywrightのWebKit実行ファイルが必要な環境では各環境変数の説明を試験ソース冒頭で参照する。

```sh
node research/eam25/browser-tests.cjs /tmp/EAM-25-Manual-Preservation-Manager.html
```
