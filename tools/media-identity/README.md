# Git Preservation Gate 媒体識別ツール試作 0.1.0

Python 3.10以上の標準ライブラリを使用。Pythonは中央EAMと共通で、同じ比較処理・票形式を両OSで使える。Windowsは標準Windows PowerShell、Storage/CIM/PnP、Linuxはsysfsと `--properties-by udev,none` 対応のutil-linux `lsblk`（例 2.41.1）。PowerShellだけに統一する場合はLinux側への追加導入が必要で、OS別スクリプトに分けると比較仕様が重複する。試作はネットワーク、管理者昇格、sudo、暗号鍵を要求しない。

## 取得・比較

既に接続済みで、所有者が対応付けた対象のWindowsディスク番号またはLinuxのディスク全体のデバイスノードを使う。番号とノードは再接続前の値を再利用せず、その都度照会する。原証拠SSDの取り外し・接続、Windows再起動、デスクトップの自動マウント設定は、このツールの取得工程から分離する。Linuxで `lsblk -d -o NAME,TYPE,MODEL,SIZE,TRAN` 等の列挙を使う際も対象の取扱いを事前確認する。

取得票は生の識別情報を含む。Windowsでは出力先の親フォルダーが本人管理のACLを持つことを先に確認する。Linuxは新規ファイルを `0600` 以下で開く。どちらも観測対象媒体とは別の本人用作業領域に出力する。指定出力先が媒体上かの自動判定は試作の対象外。存在する票への上書きはエラーになる。

```text
# Windowsの例（番号3は例示）
python -B media_identity.py capture --target 3 --output windows-before.json

# Linuxの例（/dev/sdbは例示。自動マウントしないことを事前に確認）
python3 -B media_identity.py capture --target /dev/sdb --output linux-before.json

# 本人用テキストの比較と、必要最小限のEAM連携候補JSON
python -B media_identity.py compare windows-before.json linux-before.json --ledger-output eam-summary.json
python -B media_identity.py compare windows-before.json linux-before.json --json

# 旧Windows七項目手順と確認できた記録済みSHA-256を1行のファイルから参照
python -B media_identity.py wrap-legacy --digest-file previous-windows-seven.txt --output legacy-reference.json
python -B media_identity.py compare legacy-reference.json windows-before.json

# 合成試験
python -B -m unittest -v
```

`capture` の終了コードは観測票の生成成功が0、出力・入力のエラーが2、照会不能票の生成が3。項目個別の未取得は理由を付け、たとえばWindowsのCIM補助照会が拒否されても、同一ディスクであることを再確認できたStorageの観測は残す。`compare` の終了コード0は比較処理成功を示し、項目不一致の有無は票内で分かる。

Linuxは `lsblk --properties-by udev,none` によりデバイスを直接プローブする代替方式を使わず、sysfsとudev情報で照会する。自動マウントが既に書き込んだか、udevキャッシュの内容が現物と同じかは、取得票だけでは判断できない。試作のWindows取得は前後にディスク観測とパーティション配置、Linux取得は対象のデバイス番号と二度の照会結果を確認する。USBの脱着・設定変更と同時に取得しない。

照合の意味、取得項目、旧票とのつなぎ方、中央台帳との関係は[仕様案](../../docs/proposals/media-identity-v1.md)を参照。照合は媒体認定、原本との物理分離、保全・復元の合否、所有者承認を更新しない。
