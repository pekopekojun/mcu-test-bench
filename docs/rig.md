# 測定器設定 JSON リファレンス

[profiles](../profiles/) の JSON は、どの機器を接続し、何に使うかを決めます。GUI と自動テストで同じファイルを使えます。

| 設定するもの | 書く場所 | 例 |
|---|---|---|
| 機器と測定条件 | `--rig` で選ぶ [機器設定](../profiles/) | AD3 のシリアル番号、入力 CH、取得点数 |
| 試験対象のボード（DUT） | `--dut` で選ぶ [ボード設定](../targets/) | MCU 型番、FW、信号名と端子の対応 |
| 刺激と期待値 | [TP](tp_authoring.md) | 16 kHz を出力し、15,840～16,160 Hz なら合格 |

## 1　AD3 で始める

[AD3 の準備と配線](Instrument_Manual.md#ad3)を確認し、リポジトリ直下で実行します。コピーは初回だけです。

```powershell
Copy-Item profiles/ad3.json profiles/ad3.local.json
python -m hil.identify --ad3
```

コピー先の `YOUR_AD3_SERIAL` を表示されたシリアル番号全体に置き換えます。以下は TP01 に必要な役割だけを残した例です。省略した測定条件には既定値が入ります。

```json
{
  "devices": {
    "discovery": {
      "driver": "ad3",
      "serial": "YOUR_AD3_SERIAL"
    }
  },
  "roles": {
    "awg": "discovery",
    "scope": "discovery"
  }
}
```

| 項目 | 読み方 |
|---|---|
| `devices` | 接続する機器の一覧。1台につき1件 |
| `discovery` | 自分で付ける機器名。変更時は `roles` の参照先も変更 |
| `driver` | 機器を制御するドライバ名。下表の名前をそのまま指定 |
| `roles` | 左が TP で使う機能、右が担当する機器名。上の例では出力と測定を同じ AD3 が担当 |

**GUI** では `python -m hil.gui` を起動し、一覧から `ad3.local.json` を選んで接続します。[GUI 操作手順](gui.md)

**自動テスト** では次のように設定を指定します。

```powershell
python -m pytest tp/test_signals.py -k tp01 --hardware --rig profiles/ad3.local.json
```

## 2　機器と役割を選ぶ

| 機器・設定例 | `driver` | 割り当て可能な役割 | 設定項目 |
|---|---|---|---|
| [AD3](../profiles/ad3.json) | `ad3` | `scope` オシロ、`logic` ロジアナ、`awg` 波形生成、`uart`、`spi` | [AD3](#ad3) |
| [RIGOL DHO](../profiles/mixed.json) | `rigol_dho` | `scope` | [RIGOL](#rigol) |
| [DP832 / DP832A](../profiles/power.json) | `rigol_dp832` | `power` 電源 | [RIGOL](#rigol) |
| [ALIENTEK DP100](../profiles/dp100.json) | `alientek_dp100` | `power` | [DP100](#dp100) |
| [Saleae Logic 8](../profiles/logic8_pwm.json) | `logic8` | `logic` | [Logic 8](#logic8) |
| [Pico 2](../profiles/pico.json) | `pico` | `uart`、`spi`、`pulses` など | [Pico 2](#pico) |
| [CMSIS-DAP](../profiles/cmsisdap.json) / [J-Link](../profiles/jlink.json) | `cmsisdap` / `jlink` | `debug` | [プローブ](#probe) |
| [PC 模擬](../profiles/sim.json) | `sim` / `sim_pico` | 全機能の模擬 / Pico 部分のみ | [模擬](#sim) |

### オシロだけ RIGOL に変更する例

`devices` に DHO を追加し、`scope` の参照先を変更します。TP の `lab.scope.capture()` はそのままです。

```json
{
  "devices": {
    "discovery": {"driver": "ad3", "serial": "YOUR_AD3_SERIAL"},
    "oscilloscope": {"driver": "rigol_dho", "serial": "YOUR_DHO_SERIAL"}
  },
  "roles": {
    "awg": "discovery",
    "scope": "oscilloscope"
  }
}
```

[配線と本体設定](Instrument_Manual.md#dho)も変更してください。[mixed.json](../profiles/mixed.json) は Pico 2 も使う3台構成です。

## 3　ドライバ別の設定項目

**「必須」は省略不可、値が書かれた項目は省略可能**です。既定値はドライバが補う値で、テンプレートの指定値と異なることがあります。範囲はフレームワークの入力チェックで、両端を含みます。実機の対応条件や DUT の定格は別途確認してください。

<a id="ad3"></a>
### AD3

| 項目 | 必須／既定値 | 範囲・単位 | 用途 |
|---|---|---|---|
| `serial` | 必須 | 文字列 | WaveForms のシリアル番号全体 |
| `channel` | 1 | 整数 1～2 | オシロ入力 |
| `output` | 1 | 整数 1～2 | 波形出力 W1 / W2 |
| `max_v` | 3.3 | 0.01～5 V | 波形出力の上限 |
| `range_v` | 25 | 0.1～50 V | オシロの入力レンジ |
| `rate_hz` | 2,000,000 | 10,000～125,000,000 Hz | オシロ・ロジアナの要求サンプルレート |
| `points` | 4,096 | 整数 32～32,768 点 | 1回の取得点数 |

取得時間の目安は `points ÷ rate_hz` 秒です。既定値なら約 2.048 ms で、16 kHz の約33周期が入ります。実際のレートは機器の設定可能値に依存します。

<a id="rigol"></a>
### RIGOL DHO・DP832 / DP832A

`python -m hil.identify --visa` で USB 機器を列挙し、[接続手順](Instrument_Manual.md#dho)に沿って識別します。

| 対象 | 項目 | 必須／既定値 | 設定内容 |
|---|---|---|---|
| 共通 | `serial` | 必須 | `*IDN?` 応答の第3項目（文字列） |
| 共通 | `resource` | `"USB"` | シリアルで自動選択。USB アドレス内の番号が異なる場合はアドレス全体 |
| 共通 | `backend` | `""` | PyVISA のバックエンド。空文字列で標準選択 |
| DHO | `channel` | 1 | 整数 1～4。実機に存在する入力を指定 |
| DP832 系 | `channel` | 必須 | 整数 1～3。専用の出力 CH を OFF にして接続 |
| DP832 系 | `max_v` | 必須 | 出力電圧の上限 0.01～5 V |
| DP832 系 | `max_a` | 必須 | 電流制限の上限 0.001～3 A |

電源の `max_v` と `max_a` は TP・GUI から指定できる上限です。実際に出力する電圧と電流制限は操作時に指定します。

<a id="dp100"></a>
### ALIENTEK DP100

`python -m hil.identify --dp100` で確認します。[実機の準備](Instrument_Manual.md#dp100)に従い、専用プリセットを本体で選んで出力 OFF にします。

| 項目 | 必須／既定値 | 設定内容 |
|---|---|---|
| `serial` | 必須 | USB HID で確認したシリアル番号（文字列） |
| `preset` | 必須 | 整数 0～9。本体で選択中の番号と一致させる |
| `max_v` | 必須 | 出力電圧の上限 0.01～5 V |
| `max_a` | 必須 | 電流制限の上限 0.001～3 A |

<a id="logic8"></a>
### Saleae Logic 8

[Logic 2 の設定](logic8.md)後に `python -m hil.identify --logic8` で確認します。

| 項目 | 必須／既定値 | 設定内容 |
|---|---|---|
| `device_id` | 必須 | Logic 8 の機器 ID（文字列） |
| `port` | 10430 | 整数 1～65535。同じ PC の Logic 2 と通信するポート |
| `rate_hz` | 50,000,000 | 整数 1～100,000,000 Hz。Logic 2 で使えるレートを指定 |
| `points` | 100,000 | 整数 16～1,000,000 点。取得時間が1秒以下になるよう `points ≤ rate_hz` |

<a id="pico"></a>
### Raspberry Pi Pico 2

[初期設定](pico_setup.md)後に `python -m hil.identify --pico COM7` を実行します。COM7 は実際のポート名に変更してください。

| 項目 | 必須／既定値 | 設定内容 |
|---|---|---|
| `port` | 必須 | USB シリアルのポート名。例 `"COM7"` |
| `uid` | 必須 | 接続した Pico 2 の UID（文字列） |
| `reference_v` | 3.3 | ADC 換算用の基準電圧 0.1～3.6 V |
| `pins` | 割当なし | 信号名と GP 番号の対応。例 `{"LED": 20}`。DUT の `pico_pins` 指定時はそちらで置換 |

| 役割 | 用途・条件 |
|---|---|
| `uart`、`spi`、`pulses` | 通信・パルス送信 |
| `i2c_device` | I²C ターゲット。hello 応答の `target_i2c` が有効 |
| `faults` | [異常注入](faults.md)。`faults=1` |
| `peripheral` | [仮想周辺機器](advanced.md)。`virtual=1` |
| `gpio`、`pwm`、`adc`、`sequence` | [入出力](pico_io.md)。`io=1` |

デジタル用は GP2、3、6、7、9、12～15、20～22、ADC は GP26～28 です。基板の物理ピン番号とは異なります。

<a id="probe"></a>
### CMSIS-DAP・J-Link

[プローブの識別と接続](debug.md)を確認します。機器設定と DUT 設定の両方に同じ項目がある場合、下表の `target` 以下の5項目は DUT 設定が優先されます。

| 項目 | 必須／既定値 | 設定内容 |
|---|---|---|
| `uid` | 必須 | pyOCD が表示したプローブ ID（文字列） |
| `frequency_hz` | 1,000,000 | SWD クロック。整数 1～50,000,000 Hz |
| `target` | 必須 | pyOCD のターゲット名。Pack 利用時は対象デバイス名 |
| `pack` | なし | ローカルの .pack ファイル |
| `elf` | なし | シンボル参照・書込み用 ELF |
| `svd` | なし | レジスタ定義ファイル |
| `identity` | なし | MCU 識別用の `address`、`mask`、`value`。[設定例](../targets/board.example.json) |

[FW 書込み](automation.md)には `target`、`pack`、`elf`、`identity` と `--flash-fw` が必要です。JSON に `allow_flash` は指定できません。

<a id="sim"></a>
### PC 模擬

`sim` と `sim_pico` では、Pico 2 と同じ `pins`、`reference_v` を任意で指定できます。`sim_pico` のみ模擬 DUT の `family` に `"a"`（既定）または `"b"` を指定できます。

## 4　接続できないとき

| 症状 | 確認すること |
|---|---|
| JSON の読込み失敗 | 最上位は `devices` と `roles` の2項目のみ。コメント、末尾の余分なカンマ、数値の桁区切りは使えません |
| 識別子のエラー | `YOUR_` で始まる値をすべて置換。COM 番号も確認 |
| 役割のエラー | `roles` の参照先と機器名、担当できる機能を照合。使わない機器は `devices` からも削除 |
| 接続対象が多い | 記載した機器は全台に接続します。TP を絞っても接続対象は減りません |
| 実機・模擬のエラー | 1ファイル内に実機と模擬は混在できません。pytest の実機実行では `--hardware` を指定 |
