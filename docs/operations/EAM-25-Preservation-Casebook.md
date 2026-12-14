# 第25次 KQ 原証拠保全 標準事例集

2026-12-14 JST。第25次の[所有者承認第3項](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7693622335)と照合に基づき、成功CI 3件・失敗CI 2件をこの事例集に正式採用する。適用版は各事例に記録した当時の中央保全規約v0.5.0。第23次の本人用保存受領票5件を第23次公開用マニフェストと突合し、Run・attempt・サイズ・SHA-256・CRC件数・HEAD/tree・保存先認定ID・保持期限・独立再取得判定が5/5で一致した。第25次はGitHubのジョブ識別子・名称・結果15/15を読戻し、第24次の実checkout 15/15とCRC 166/166の既存実測を継承した。第23次の直接再取得・全バイト照合5/5も継承した。

本人用受領票の実保存先ID・復元URL・領域参照は元の本人用記録に保持する。操作・障害領域・アカウント分離の実態は下記範囲で確認した。 [第23次保全実績 #72](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/72#issuecomment-7690441004) · [第24次再照合 #31](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/31#issuecomment-7691903967)

## 固定版の移行と事例の読み方

中央 `tetsujisugimori-coder/git-preservation-gate` の [Draft #73](https://github.com/tetsujisugimori-coder/git-preservation-gate/pull/73) に関連する5件を標準事例に採用。初回失敗、修正途中の失敗と同一修正版での既存回帰合格、最終版の専用CIと既存回帰合格を収録する。各事例はそのRunのattempt 1。失敗原票があることで、同じ修正版で専用CIはFAILだが既存回帰はPASSだった理由を追跡できる。最終版の成功原票からは修正前の失敗条件を復元できないため、両段階の失敗を個別に保持した。

| 版 | 固定HEAD・tree | 試験と判定 |
| --- | --- | --- |
| 専用CI追加直後 | `45a110b2431bd4d5be2d2420ddb23fcfb183a0c3` / `59028106f10003846904d42a5afd327e20944843` | 専用CI FAIL。WindowsのSQLite接続後処理が2件失敗 |
| 接続後処理を補修 | `3134617f3f86e581f8acdff2fad85194b8f0b2c9` / `9dad267e5f272618eb612c88054331613d92175a` | 既存EAM回帰 PASS。専用CIではWindows非対応のforkにより故障対照2件FAIL |
| 障害試験を移植した最終版 | `39de639b5cf412e2dd2b17f8397a30d223643640` / `a57655765fdd7c881fcb95e1a5ad3720f4e795e4` | 専用CI・既存EAM回帰 PASS。修正前の失敗原票も保持 |

第23次の5件は取得・クラウド転送・保存・別担当直接再取得・全バイト照合・案件別正式保全が各5/5。実checkout 15/15、CRC 166/166。CIは3 PASS・2 FAIL。中央規約v0.5.0、非機密一般CI、認定Drive第2号、同一所有者資格・同一クラウド基盤、別担当・別作業域。提供者による保持保証はUNKNOWN。EAM登録候補に使う証拠参照は受領票の種別と証拠IDで示す。正式受入の状態は実機を含む当該段階の審査票に従う。 [認定Drive第2号](https://github.com/tetsujisugimori-coder/git-preservation-gate/blob/main/docs/operations/es-drive-long-retention-002-20261213.md)

## 先行事例

Run [49033867612](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49033867612)、attempt 1、suite `132558990643`、job `150823970316` candidate PASS。対象と実checkout HEAD `3553667397bdb655ffa81b3d81f4c1c7080cdb3a`、tree `7b986bb4340737ce9ab15baa49ae152e50667fca`。認証済みクラウドブラウザーの公式UIで配布原ZIP 19,968 Bを取得。SHA-256 `8b97e1c072dcbdc393045b331c7657d1712a6903bf827818f1fe087548c68654`、CRC 2/2。認定Drive第2号への保存と別担当による直接再取得・全バイト一致、正式保全 PASS。運用保持 2027-12-31 23:59:59 JST。復元参照は本人用既存Run正式保全受領票、証拠ID `tetsujisugimori-coder/git-preservation-gate/49033867612/attempt/1`。既存案件の先行事例として扱う。 [先行原票 #72](https://github.com/tetsujisugimori-coder/git-preservation-gate/issues/72#issuecomment-7688790997)

## 5件の事例別原票突合

### 49229629443 / attempt 1 · 専用CI

| 項目 | 記録 |
| --- | --- |
| CI | FAIL。UbuntuとブラウザーはPASS。WindowsのSQLite接続後処理2件エラー。 |
| 識別 | suite `133081670533`。 `.github/workflows/eam-stage23-read-only.yml`。イベント `pull_request` |
| ジョブ | `151450237671` contracts (windows-latest) FAIL、`151450238081` browser PASS、`151450238091` contracts (ubuntu-latest) PASS |
| 実checkout | 3/3。Run対象HEADと実checkout `45a110b2431bd4d5be2d2420ddb23fcfb183a0c3`、tree `59028106f10003846904d42a5afd327e20944843` |
| GitHub配布原ZIP | 109,766 B、SHA-256 `3aa7267f2697ebf6409ae1a116ebb6f9f7667b0ce586cb0187cf215d63d8b5e6`、ZIP CRC 33/33 |
| 受領 | 15:47:59 JST、認証済みChrome公式UI。取得・転送 PASS。選択ジョブ `151450237671` |
| 保存・独立再取得 | 認定Drive第2号への新規保存 PASS。別担当が認定先から直接再取得し、全バイト・サイズ・SHA-256・構造・全CRC・実checkout一致 |
| 保持・復元参照 | 運用保持 2027-12-31 23:59:59 JST。本人用CI原ZIP正式保全受領票、証拠ID `tetsujisugimori-coder/git-preservation-gate/49229629443/attempt/1` |
| 正式保全・EAM | 正式保全 PASS。EAMの登録候補用参照。現用台帳正式反映の記録なし |

[GitHub Actions Run 49229629443](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49229629443)

### 49230366648 / attempt 1 · 専用CI

| 項目 | 記録 |
| --- | --- |
| CI | FAIL。Windows単体・契約PASS。故障対照のfork 2件エラー。 |
| 識別 | suite `133083571571`。 `.github/workflows/eam-stage23-read-only.yml`。イベント `pull_request` |
| ジョブ | `151452626203` browser PASS、`151452626527` contracts (ubuntu-latest) PASS、`151452626568` contracts (windows-latest) FAIL |
| 実checkout | 3/3。Run対象HEADと実checkout `3134617f3f86e581f8acdff2fad85194b8f0b2c9`、tree `9dad267e5f272618eb612c88054331613d92175a` |
| GitHub配布原ZIP | 111,029 B、SHA-256 `651e4cc7441a24c266d00dfca6fd60eddb7d6aefe6e5b098d3f48b691fa41bc8`、ZIP CRC 34/34 |
| 受領 | 15:53:20 JST、認証済みChrome公式UI。取得・転送 PASS。選択ジョブ `151452626568` |
| 保存・独立再取得 | 認定Drive第2号への新規保存 PASS。別担当が認定先から直接再取得し、全バイト・サイズ・SHA-256・構造・全CRC・実checkout一致 |
| 保持・復元参照 | 運用保持 2027-12-31 23:59:59 JST。本人用CI原ZIP正式保全受領票、証拠ID `tetsujisugimori-coder/git-preservation-gate/49230366648/attempt/1` |
| 正式保全・EAM | 正式保全 PASS。EAMの登録候補用参照。現用台帳正式反映の記録なし |

[GitHub Actions Run 49230366648](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49230366648)

### 49230366651 / attempt 1 · 既存EAM回帰

| 項目 | 記録 |
| --- | --- |
| CI | PASS。3/3ジョブ合格。 |
| 識別 | suite `133083571581`。 `.github/workflows/evidence-archive-manager.yml`。イベント `pull_request` |
| ジョブ | `151452626461` inventory (ubuntu-latest) PASS、`151452626772` inventory (windows-latest) PASS、`151452626828` browser PASS |
| 実checkout | 3/3。Run対象HEADと実checkout `3134617f3f86e581f8acdff2fad85194b8f0b2c9`、tree `9dad267e5f272618eb612c88054331613d92175a` |
| GitHub配布原ZIP | 106,325 B、SHA-256 `2b27e1be18ade488412fd662844401bedbabd8e25e4f205bf57edebc21fc705e`、ZIP CRC 32/32 |
| 受領 | 15:52:54 JST、認証済みChrome公式UI。取得・転送 PASS。選択ジョブ `151452626772` |
| 保存・独立再取得 | 認定Drive第2号への新規保存 PASS。別担当が認定先から直接再取得し、全バイト・サイズ・SHA-256・構造・全CRC・実checkout一致 |
| 保持・復元参照 | 運用保持 2027-12-31 23:59:59 JST。本人用CI原ZIP正式保全受領票、証拠ID `tetsujisugimori-coder/git-preservation-gate/49230366651/attempt/1` |
| 正式保全・EAM | 正式保全 PASS。EAMの登録候補用参照。現用台帳正式反映の記録なし |

[GitHub Actions Run 49230366651](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49230366651)

### 49230822454 / attempt 1 · 専用CI

| 項目 | 記録 |
| --- | --- |
| CI | PASS。3/3。Windows単体・契約117/117、故障14/14。Chromium/WebKit各13/13グループ。 |
| 識別 | suite `133084756772`。 `.github/workflows/eam-stage23-read-only.yml`。イベント `pull_request` |
| ジョブ | `151454103579` contracts (windows-latest) PASS、`151454103991` browser PASS、`151454104119` contracts (ubuntu-latest) PASS |
| 実checkout | 3/3。Run対象HEADと実checkout `39de639b5cf412e2dd2b17f8397a30d223643640`、tree `a57655765fdd7c881fcb95e1a5ad3720f4e795e4` |
| GitHub配布原ZIP | 110,406 B、SHA-256 `c9a55104a3f3c393ae07d7895852a962c4a6890008cc18b8bcc09a9aa386dcaa`、ZIP CRC 35/35 |
| 受領 | 15:56:35 JST、認証済みChrome公式UI。取得・転送 PASS。選択ジョブ `151454103579` |
| 保存・独立再取得 | 認定Drive第2号への新規保存 PASS。別担当が認定先から直接再取得し、全バイト・サイズ・SHA-256・構造・全CRC・実checkout一致 |
| 保持・復元参照 | 運用保持 2027-12-31 23:59:59 JST。本人用CI原ZIP正式保全受領票、証拠ID `tetsujisugimori-coder/git-preservation-gate/49230822454/attempt/1` |
| 正式保全・EAM | 正式保全 PASS。EAMの登録候補用参照。現用台帳正式反映の記録なし |

[GitHub Actions Run 49230822454](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49230822454)

### 49230822435 / attempt 1 · 既存EAM回帰

| 項目 | 記録 |
| --- | --- |
| CI | PASS。3/3。Ubuntu・Windows単体契約とChromium/WebKit既存回帰合格。 |
| 識別 | suite `133084756731`。 `.github/workflows/evidence-archive-manager.yml`。イベント `pull_request` |
| ジョブ | `151454103922` browser PASS、`151454104159` inventory (windows-latest) PASS、`151454104339` inventory (ubuntu-latest) PASS |
| 実checkout | 3/3。Run対象HEADと実checkout `39de639b5cf412e2dd2b17f8397a30d223643640`、tree `a57655765fdd7c881fcb95e1a5ad3720f4e795e4` |
| GitHub配布原ZIP | 106,388 B、SHA-256 `dcd8c759bd014dddf29ae2222bc3783e132d19c75569e492f4ca20ea7d869693`、ZIP CRC 32/32 |
| 受領 | 15:56:39 JST、認証済みChrome公式UI。取得・転送 PASS。選択ジョブ `151454104159` |
| 保存・独立再取得 | 認定Drive第2号への新規保存 PASS。別担当が認定先から直接再取得し、全バイト・サイズ・SHA-256・構造・全CRC・実checkout一致 |
| 保持・復元参照 | 運用保持 2027-12-31 23:59:59 JST。本人用CI原ZIP正式保全受領票、証拠ID `tetsujisugimori-coder/git-preservation-gate/49230822435/attempt/1` |
| 正式保全・EAM | 正式保全 PASS。EAMの登録候補用参照。現用台帳正式反映の記録なし |

[GitHub Actions Run 49230822435](https://github.com/tetsujisugimori-coder/git-preservation-gate/actions/runs/49230822435)

## 再利用確認

第25次KQにおける原ZIPの新規取得・保存先からの新規直接再取得・新規正式保全は各0件。標準事例採用5件、先行参考1件を別集計とする。新標準の発効や第2段階の正式受入は別判定。

第24次の照合はGitHubの公式メタデータ再取得と、作業域にある第23次原ZIP・受領票の読取り。先行1件はGitHub #72と当時の証拠票を照合した。第23次で別担当が認定先から直接復元した証拠を使い、今回の照合作業で追加の保存や復元先への書込みを行う必要はなかった。個別復元は本人用受領票で保存済みIDと認定領域を照合し、別作業域へ直接取得して実施する。容量は当該目的の保存実行時に現行の共通容量票と認定票で判定する。
