# EAM 第18次 GI〜GW
研究室HTMLはオフライン・読み取り専用。掲載漏れと欠損、オフライン、権限不足を区別します。合成データ以外を実験デモに投入しないでください。本人用正本や原証拠を扱わず、実行許可は与えません。
- Node 24: `node audit.test.js`
- 別設計オラクル: `node -e 'const r=require("./independent.cjs")(require("./audit")); console.log(JSON.stringify(r)); if(r.some(x=>!x.pass))process.exit(1)'`
- HTML生成: `python build.py` (Python 3.12)。Windows確認ZIPは展開し START-EAM-18.cmd。単体HTMLを通常のブラウザーで直接開いても可。iPhoneのChatGPTプレビューとSafariは別。操作不能や戻り不能時は繰り返し試さないでください。
- ブラウザー試験は Playwright 1.56.1、Chromium/WPEを利用。環境変数 PW_MODULE、CHROMIUM_PATH、WEBKIT_PATH を介して既存バイナリを指定。
- 障害領域認定票は提案に限る。保全の成功・復元・最新性・独立性は別判定。
- 再開：保存済みGit bundleの前提は既存 #67。開く前にFIXED.jsonの対象HEAD/treeとZIPのSHA、収録manifestを照合する。再取得経路・開発再開経路を正式保全と取り違えない。
- ギャラリア復帰後は Archive/Vault の媒体・実効権限を読む → 合成ZIPを別場所に非破壊保存して再起動後に読戻し → 外付けSSD・Linuxの媒体と回復条件 → 承認済み本人用固定台帳を隔離復元 → Windows/iPhone実機。既存データを移動・削除・上書きしない。
