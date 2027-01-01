# MCU の切替えと試験の自動実行

[FW 書込み](#flash) ／ [初期化・RAM 変数](#setup) ／ [相補 PWM](#pwm) ／ [結果・失敗時の調査](#evidence)

必要な節だけを参照してください。通常の TP 実行で FW 書込みは不要です。Python 3.12、リポジトリ直下で実行。実機での確認状況は[一覧](status.md)を参照。

| 設定 | 記載する内容 | 例 |
|---|---|---|
| `--rig` | USB 機器の個体、役割、測定条件 | [CMSIS-DAP](../profiles/cmsisdap.json)・[J-Link](../profiles/jlink.json) |
| `--dut` | MCU 型番、Pack、FW、信号名、共通処理 | [SWD 用](../targets/board.example.json)・[信号名のみ](../targets/pwm.json) |
| `--hardware` | 明示した実機構成を使用 | 実機は TP ファイルを1つ選択 |
| `--flash-fw` | 最初の lab 初期化時に1回だけ書込み | 既定は無効。実機限定 |
| `--requirements-json` | 要求 ID 一覧 | [例](../targets/requirements.example.json) |
| `--reports` | 試験終了時に Excel と HTML を出力 | 実機・模擬共通 |

<a id="flash"></a>

## 1　ローカルの CMSIS-Pack で FW を書き込む

MCU メーカーから入手した信頼できる Device Family Pack（DFP、拡張子 .pack）を使う。Pack 内の対象型番の定義と Flash アルゴリズム（FLM）を pyOCD で使用する。自動ダウンロードなし。Pack の中に対象領域用の FLM がない場合は書き込めない。

[SWD の配線・プローブ選択](debug.md)を確認し、負荷と電力段を外す。以下は PowerShell と CMSIS-DAP の例。J-Link の場合は `cmsisdap` を `jlink` に変更する。すでに [TP15](debug.md) でプローブを設定した場合は `profiles/swd.local.json` を再利用し、コピーし直さない。

`mtb.flash` の引数は実際の .pack パスに置き換えます。このコマンド単体は型番の一覧表示だけを行います。

```powershell
python -m pip install -r requirements.txt -r requirements-debug.txt
python -m mtb.identify --debug cmsisdap
python -m mtb.flash "C:/Packs/Vendor.Device_DFP.1.0.0.pack"
```

初めて使うファイルだけをコピーします。

```powershell
Copy-Item profiles/cmsisdap.json profiles/swd.local.json
Copy-Item targets/board.example.json targets/board.local.json
```

個別設定は Git 管理外の `*.local.json` に保存する。

| 項目 | 設定方法 |
|---|---|
| rig の devices.probe.uid | USB プローブの UID に完全一致させる |
| DUT の target | 上で一覧表示した対象品種名。rig の target より優先 |
| pack | ローカルの .pack ファイル。パスは絶対パスか実行ディレクトリ基準 |
| elf | リンク済み Arm ELF32 / AXF（リトルエンディアン）。HEX / BIN は対象外 |
| svd | [周辺レジスタ読出し](advanced.md#swd)に使用するローカルファイル（任意） |
| identity.address | MCU のマニュアルで確認した、32 bit で安全に読めるデバイス ID レジスタのアドレス |
| identity.mask / value | `(読出し値 & mask) == value` で照合。16進数は JSON 文字列で指定 |

プローブ UID、CPU の CPUID、MCU のデバイス ID は別の値。ID が複数品種で共通の場合は個別品種まで識別できない。実装品種、容量、リンク先、保護領域は実行前に確認する。

**次のコマンドは Flash の内容を変更する。**

```powershell
python -m pytest -v tp/test_debug.py --hardware --rig profiles/swd.local.json --dut targets/board.local.json --flash-fw --reports
```

書込みを省く場合は `--flash-fw` を外す。TP15 単体の判定は CPUID の実装者コードのみ。

1. 指定 DFP の型番を選択。同名の組込みターゲットより優先する。
2. ELF のデータを持つ全 PT_LOAD の物理アドレスが FLM のある Flash 領域内か確認する。RAM 宛て、重複、ID 不一致などは書込み前に中止する。
3. CPU を停止し、セクタ消去方式で書き込む。自動保護解除は無効。中断時のロールバックはない。
4. リセットして停止し、対象データを全バイト読み戻す。一致後に再開。失敗時は後続の lab 試験も中止する。

Pack と ELF の SHA-256、読出し ID、対象範囲、照合完了は最初の TP の events.jsonl で追跡できる。実機対応範囲は対象 DFP と pyOCD に依存する。[pyOCD の Pack 対応](https://pyocd.io/docs/target_support.html)

<a id="setup"></a>

## 2　共通処理・RAM 変数・条件待ち

各 TP の lab 初期化時に `reset_before`（既定 false）、`settle_ms`（既定 0）の順で実行する。`resume_after`（既定 false）は TP の後処理で CPU を再開する。失敗時も再開するため、停止保持が必要なら false のまま使う。

```python
with lab.debug.halted():
    lab.debug.write_variable("test_request", 1)

tp.wait_until(
    condition=lambda: lab.debug.read_variable("ready") == 1,
    timeout_ms=500,
    interval_ms=10,
    description="起動完了フラグが立つ",
)
```

- halted() はブロックの間だけ停止し、元が実行中の場合に再開する。個別操作は halt() / resume()、停止中のレジスタ読出しは read_register("pc") を使う。
- 変数名は同一ビルドの ELF の .symtab から解決。書込みは整列済みで書込み可能な RAM の 1・2・4 バイト整数用。符号付きなら signed=True。模擬プローブは CPUID 読出し専用。
- wait_until は独立した文にし、制限時間と説明をリテラルで記載。PC が条件成立を確認した時間を記録する。コールバック自体の中断は行わない。µs 単位の応答時間は波形から測る。

<a id="pwm"></a>

## 3　相補 PWM の同時取得

[TP16](../tp/test_complementary.py) はアクティブ High の 20 kHz 相補 PWM が対象。電力段を外し、上側を D2、下側を D3、GND を共通接続する。入力定格と論理レベルを事前に確認する。端子を変える場合は [信号名設定](../targets/pwm.json) をコピーし、signals を編集する。

| 使用する機器 | 初回の準備 |
|---|---|
| AD3 | [ad3_pwm.json](../profiles/ad3_pwm.json) を `profiles/ad3_pwm.local.json` にコピーし、[serial](rig.md#ad3) を設定 |
| Logic 8 | [Logic 2 の準備と TP16 実行手順](logic8.md)を参照。設定は `profiles/logic8_pwm.local.json` |

AD3 で実行する場合は次のコマンドを使います。

```powershell
python -m pytest -v tp/test_complementary.py --hardware --rig profiles/ad3_pwm.local.json --dut targets/pwm.json --reports
```

`targets/pwm.json` は信号名の設定だけを含みます。FW も同時に書き込む場合は、機器設定に `debug` プローブを追加し、[書込み用の設定](#flash)に `signals` を含めます。

TP 内での取得・保存例です。

```python
pair = lab.logic.capture(signals=["PWM_U", "PWM_UN"])
pair.save(evidence_dir, "pwm_pair", caption="上下アームの相補PWM")
```

| API | 測定内容 |
|---|---|
| pair.widths_ns("PWM_U") | High 幅の配列。high=False で Low 幅 |
| pair.jitter_ns("PWM_U") | 立上り周期の最大値と最小値の差 |
| pair.delays_ns("PWM_U", "PWM_UN") | 立上りから相手側の次の立上りまで |
| pair.phase_deg("PWM_U", "PWM_UN") | 同一周期の信号間の平均遅れ角 |
| pair.deadtimes_ns("PWM_U", "PWM_UN") | 上側の立下りから下側の立上りまで。逆方向は引数を交換 |

TP16 の設定例は 950～1050 ns、サンプル間隔 50 ns 以下。両方向の最短・最長を判定し、同時 High は DUT の不合格（FAIL）、交互に切り替わらない波形は観測不成立（ERROR）とする。測定窓外やサンプル間の重なりは判定できない。閾値と時間分解能は対象仕様に合わせる。

<a id="evidence"></a>

## 4　結果と失敗時の証跡

| 目的 | コマンド |
|---|---|
| 模擬試験を実行してレポートを作成 | `python -m pytest -v tp --reports` |
| 既存の結果からレポートだけを再生成 | `python -m mtb.report artifacts/simulation/RUN_ID` |

`RUN_ID` は[実行フォルダ](Instrument_Manual.md#results)の名前に置き換えます。実機の結果は `artifacts/hardware/RUN_ID` を指定します。

| 確認したいこと | ファイル | 確認内容 |
|---|---|---|
| 試験全体の合否 | `report.xlsx` / `report.html` | 分類3列、操作と判定、[要求対応・連続試験](advanced.md)、波形、未実行の判定、後処理エラー |
| 実行時の条件 | `case.json` | 実行時点のケース仕様。[全 TP の仕様生成](tp_authoring.md) |
| 使ったソフトの版 | `environment.json` | コミットと未コミット変更の有無、Python・OS・ライブラリの版、PC 上の `pico/main.py` と設定した ELF の SHA-256。レポートの「実行環境」にも表示。**Pico や DUT で実際に動いている版の証明ではない** |
| 期待値との差 | `checks.json` | 判定ごとの条件・実測値・合否 |
| 失敗原因 | `failure.json` | 失敗理由、取得できた診断値、取得できなかった項目の `errors` |
| 失敗直前の波形 | `failure_scope` / `failure_logic`（PNG・CSV） | 試験本体が失敗した場合に、直近の取得波形を保存。再測定はしない |

### 失敗時の診断

| 対象 | 設定・取得条件 |
|---|---|
| CPU | デバッグ接続中に停止していれば状態を記録。診断のために CPU を停止することはない |
| RAM 変数 | DUT 設定の `failure_variables` に変数名を指定 |
| コアレジスタ | `failure_registers` に `pc`、`sp` などを指定。停止時に読み出す |
| 電源 | 測定値は失敗後の値 |
