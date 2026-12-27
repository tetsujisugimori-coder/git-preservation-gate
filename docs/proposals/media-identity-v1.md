# 媒体識別の共通仕様案 v1

適用候補は中央保全規約 v0.5.0 上の新規媒体識別と、次期改定 #89 の保存先共通認定。採用前の技術提案。試作 `gpg.media-observation/1` は取得票、`gpg.media-comparison/1` は本人用比較票、`gpg.eam.media-observation-summary/1` はEAM連携候補。正式台帳への登録・認定・既存判定への適用は発効記録で管理する。

## 四層の項目と比較規則

本人用取得票は各項目を `raw`、比較用 `value`、`source`、値の意味を定める `namespace`、欠損時の `reason` で保持する。表の仕様版はこの票では1。ツール版、取得UTC時刻、OS/リリース、Python/副ツール版、取得時の管理者またはrootフラグを記録する。`null` は未取得とし、空文字は `NOT_REPORTED`。取得手段が出力しない場合と取得権限で拒否された場合を分け、OSが理由を返さず空欄の場合は権限不足と断定しない。失敗・不在の取得は観測値の空集合と明示的な状態を持つ別票にする。

| 層・項目 | Windowsの取得元 | Linuxの取得元 | 正規化・欠損・変化 |
| --- | --- | --- | --- |
| 1. メーカー・モデル | `Get-Disk.Manufacturer/FriendlyName`、`Win32_DiskDrive.Manufacturer/Model` | `lsblk VENDOR,MODEL` | 先頭末尾の空白を除く。大小文字・内部空白を保存。同じ表記でも型番の補助照合。接続方式やドライバーで値・表記が変わり得る |
| 1. 報告シリアル・識別候補 | `Get-Disk.SerialNumber`、`Win32_DiskDrive.SerialNumber` | `lsblk SERIAL,WWN`、USBデバイス祖先のsysfs `serial` | 先頭末尾の空白を除き、大小文字・ゼロ・内部空白を保存。報告元ごとに名前空間を分離。ブリッジ経由、代替文字列、欠損、複製を考慮 |
| 1. 本体表示・メーカー由来の根拠 | 所有者が現物表示と製品資料を本人限定で確認 | 同じ現物確認を参照 | 票への外部参照を別途記録。表示なし・読取不能を区別。同一個体の判断は由来と映像・連続した引渡しなどの根拠を合わせ、担当が判定する。試作は個体判定を `UNKNOWN` に固定 |
| 1. 容量 | `Get-Disk.Size`、補助 `Win32_DiskDrive.Size` | `lsblk SIZE --bytes` | 非負の整数バイト。主取得元同士で比較できる。OS実装差、同型・同容量、コントローラー容量報告の違いに注意 |
| 2. パーティションテーブル・ディスク識別子 | `Get-Disk.PartitionStyle/Guid/Signature` | `lsblk PTTYPE,PTUUID` | `dos` を `mbr` に統一。GPT GUIDを小文字標準形式、MBR 署名を8桁16進。論理情報であり、フォーマット・複製・復元で変化または重複し得る |
| 2. パーティション数、開始、サイズ | `Get-Partition.Offset/Size` | `lsblk` の直下 `TYPE=part`、`START/SIZE` | バイト数に揃え、`START` は512 B単位から変換。開始位置順の番号で並べるため、途中への追加時は行がずれ得る。再構成で変化する |
| 2. パーティションID | `Get-Partition.Guid` | `lsblk PARTUUID` | GPT GUIDのみ横断照合。LinuxのMBR PARTUUIDはWindowsに対応値がない。コピーで重複し得る |
| 2. FS種別・FS識別子 | `Get-Volume.FileSystem` とドライブ文字があるときの `Win32_LogicalDisk.VolumeSerialNumber` | udev経由の `lsblk FSTYPE,UUID` | FS種別は小文字、FAT系を `fat`。exFAT/FATの32-bit値はハイフンを除いた8桁小文字16進。同じFS由来を確認できたときだけ横断照合。WindowsのNTFS値とLinuxの64-bit値は別扱い。再フォーマット・複製で変化または重複。Linux udev情報は鮮度を保証できない |
| 2. OSのボリューム参照 | `Get-Volume.UniqueId` | 対応なし | 大文字化したWindows名前空間内の補助観測。FS UUIDや媒体個体IDとして扱わない |
| 3. バス・USB経路・OSの列挙値 | `Get-Disk.BusType/Number/UniqueId/UniqueIdFormat`、`Win32_DiskDrive.InterfaceType/PNPDeviceID`、USB祖先のPnP `LocationPaths` | `lsblk TRAN,NAME`、USBデバイス祖先のsysfs経路 | バス種別は小文字化。USB経路は同じOS内で比較し、違うOS同士では変化を直接判定しない。PnPインスタンスから機器シリアルを抽出しない。接続、再起動、設定、OSで変化する |
| 3. OS・実行主体・権限・取得方式 | Windows/CIM/PnP、管理者有無、PowerShell版 | Linux/sysfs/udev、root有無、lsblk版 | 実行環境ラベル、担当、取得時刻と権限は工程記録と照合。資格アカウントの名称は公開しない。権限の真偽は実効アクセス全体の証明に使わない |
| 4. 保全受領票・復元 | 既存台帳の証拠ID、保存受領票、直接再取得・復元票を参照 | 同左 | 元ファイルのサイズ、SHA-256、適用時の全バイト・CRC、復元条件、担当・資格範囲を参照。試作による原証拠ファイルの照会・ハッシュ・復元は実行しない。認定IDと承認範囲は外部判断票で管理 |

容量・開始・サイズ、GPT/MBRの型と識別子、FS種別・正規化可能なFS識別子は、取得元と名前空間が対応し欠測がない場合に限りOS横断比較できる。文字列は前後の空白以外を原則保持し、勝手なUnicode正規化・連続空白圧縮・全項目の大文字化を行わない。取得票の改定時は正規化処理を同じ仕様版のまま変更しない。

集約値は第1〜3層ごとに独立したSHA-256。名前空間・比較値・欠損理由のJSONをキー昇順、空白なし、ASCIIエスケープ、UTF-8で符号化する。個体ID・署名・真正性証明として扱わず、同じ層の観測差を探す補助値とする。第4層は既存の受領票を参照する。票全体の `record_sha256` はそのフィールド以外のJSONを同様に符号化した破損検出で、発行者の認証はしない。生値と指紋は本人用票に閉じる。公開のEAM出力には値・指紋・票ID・パス・担当資格・自由記述を含めず、比較結果の集計だけを出す。

## 判定と異常処理

1. 取得不能、取得途中の変更、票の破損、仕様未対応は、実値の不一致と別に扱う。同一票を二度入力した場合は `same_ticket` で表示する。
2. 名前空間が異なる項目は `NOT_COMPARABLE`、値がない場合は欠損理由付き `UNKNOWN`。層のハッシュ差はOS由来の項目差や欠損でも起きるため、差分表で確認する。
3. 論理構成は既知の比較可能な不一致があれば `MISMATCH`。全パーティションの配置、必要なテーブルID・GPTパーティションID、FS種別と対応IDまで照合した範囲で `MATCH_OBSERVED_CONFIGURATION`。欠測は `UNKNOWN`。同一の内容を複製した別媒体でも論理構成は一致し得る。
4. OS・USB経路・バスの観測変化を記録する。同一ポートに戻ったかの判断には同じホスト上の経路と操作順を使う。接続経路の変更が見つかっただけでは旧不一致の原因を確定しない。
5. 物理同一性、原本との別媒体性、対象障害への適合、復元可能性、案件限定承認は各欄で判定する。旧記録との単なる指紋差も、指紋の完全一致も、保全結果・受領票・承認を自動更新しない。

## 旧版移行

旧 `gpg.windows-seven/1` は既知の Windows 単一パーティション手順に限定する。順序は `FriendlyName`（加工なし）、`BusType.ToString()`、`SerialNumber.Trim()`、`UniqueId.Trim()`、`Volume.UniqueId.ToUpperInvariant()`、`Partition.Offset`、`Partition.Size`。数値はバイト数の文字列表現。`|` で結合し、BOM・末尾改行なしのUTF-8をSHA-256。16進比較は小文字に統一する。元コードにはシリアルやIDのnullを代入する救済処理がなく、空文字が生じた場合の過去の運用は未確認。試作は欠損・空白・`|` 含有・複数パーティションで旧互換指紋を生成しない。旧六項目のSRL別方式などは同じ版を割り当てない。

旧票の保存先・受領票・判定は維持する。版が確認できる既存ダイジェストは `wrap-legacy` で本人限定の新規参照票へ登録し、元の記録参照・採取日時は台帳に保持する。旧票の生値を推定で埋めない。Windowsで次に取得できる時点で両方式を同時に採取し、新規票を追加して有効条件を関連付ける。Linuxから旧Windowsの合成値を作らない。

## #89とEAMへの接続案

- 認定媒体票は、`media_id`、版、所有者・用途、許可分類/操作/主体、認定条件、所属する障害領域、根拠・証拠参照、取得日、次回点検、失効事由を持つ。EAMの `devices[].device_id`、`media[].media_id`、`stores[].store_id` と関連付ける。識別票ID・生値の対応は本人限定の索引に置く。
- 認定範囲・利用条件の変更がなく、必要な個別保全照合と保持が成立している案件では有効版を参照する。対象分類や用途の追加、接続経路差だけで説明できない識別不整合、保存先差替え、権限や共有の変更、特別契約、案件必須条件の未達は影響する差分で所有者判断を求める。既存の案件限定承認はその範囲で再利用する。
- #89の原則3か月ごとの候補群点検では、認定範囲の変化、保管条件、対象ファイルの存在・必要な照合、次回点検日をまとめる。異常や案件条件に応じて復元を確認する。保存先が切離し中なら、点検日・到達不能と未実施の確認事項を明記する。通知は設定を実際に確認した時点で記録する。
- EAMで比較を取り込む場合、原物の受領票・直接再取得票・復元票には参照のみを付け、所有者判断を別レコードに保持する。試作の `--ledger-output` は形式連携の候補であり、EAM自体の登録・発効操作は実装していない。

参照資料。[中央保全規約 v0.5.0](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/main/docs/v0.5.0/policy.md) ／ [#89](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/89) ／ [#31](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31) ／ [EAM](https://github.com/tetsujisugimori-coder/git-preservation-gate/tree/main/tools/evidence-archive-manager)

取得仕様の参照資料。[Microsoft MSFT_Disk](https://learn.microsoft.com/en-us/windows-hardware/drivers/storage/msft-disk) ／ [Microsoft Win32_DiskDrive](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-diskdrive) ／ [Microsoft Win32_LogicalDisk](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-logicaldisk) ／ [util-linux lsblk 2.41.1 マニュアル](https://kernel.googlesource.com/pub/scm/utils/util-linux/util-linux/+/refs/tags/v2.41.1/misc-utils/lsblk.8.adoc) ／ [STARTの実装定義](https://kernel.googlesource.com/pub/scm/utils/util-linux/util-linux/+/refs/tags/v2.41.1/misc-utils/lsblk.c) ／ [ADATA SC750](https://www.adata.com/en/consumer/category/12/external-solid-state-drive-sc750/)
