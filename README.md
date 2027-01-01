# MCU Test Bench

マイコン基板に信号を送り、応答を測り、合否と根拠を自動で残す試験環境です。Cortex-M0～M33 のマイコンを対象とし、試験は Python で書きます。

**現在は PC 上の模擬試験だけを確認済みで、実機では未確認です。** [確認状況の一覧](docs/status.md)

```text
PC（Python / pytest） ──USB──> 測定器・Pico 2 ──信号──> DUT（試験対象のマイコン基板）
       ↑                                                       │
       └────────── 波形・応答を読み取り、合否を記録 <──────────┘
```

| よく出る言葉 | 意味 |
|---|---|
| **DUT** | 試験対象のマイコン基板とそのソフトウェア |
| **TP** | テストプログラム。1つの試験の手順と合格条件を書いた Python コード |
| **模擬** | 機器をつながず、PC の中だけで TP を動かすこと |

ほかの言葉は[用語集](docs/glossary.md)にあります。

## どこから始めるか

| やりたいこと | 読む順番 |
|---|---|
| **まず試す**（機器不要・初めての方） | 下の[最初の実行](#start) → [説明スライド](docs/MTB_Overview.html) → [GUI](docs/gui.md) |
| **測定器だけで試す**（DUT 不要） | [測定器操作説明書](docs/Instrument_Manual.md)。Pico 2 を使う場合は [Pico 2 の初期設定](docs/pico_setup.md) |
| **自分のマイコンを試験する** | [Pico 2 の初期設定](docs/pico_setup.md) → [DUT の接続](docs/dut_setup.md) → [TP 別の配線](docs/instruments.md) |
| **自分の試験を書く** | [TP の書き方](docs/tp_authoring.md) → [試験の実行と結果](docs/automation.md) |
| **うまく動かない** | [困ったとき](docs/troubleshooting.md) |

<a id="start"></a>

## 最初の実行（機器不要）

Windows の PowerShell で、`requirements.txt` があるフォルダを開きます。TP を1件実行し、模擬波形と合否を確認します。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -v tp/test_signals.py -k tp01 --reports
```

**成功の目安**　`1 passed` と表示されます。端末に表示された `artifacts/simulation/<実行ID>/` の `report.html` を開き、16 kHz の波形と Duty の判定を確認します。

PowerShell を開き直したら2行目で仮想環境を有効にします。実行ポリシーで有効化できない場合は、各コマンドの `python` を `.\.venv\Scripts\python.exe` に置き換えます。

| 次に試すこと | コマンド・手順 |
|---|---|
| すべての TP を模擬で実行し、Excel と HTML を保存 | `python -m pytest -v tp --reports` |
| 実行せずに[試験仕様の一覧](docs/tp_authoring.md)を作る | `python -m mtb.catalog` → `artifacts/tp_catalog.json` |
| [GUI で手動操作](docs/gui.md) | 初回は `python -m pip install -r requirements-gui.txt`、起動は `python -m mtb.gui` |
| 実機で TP01 を実行 | [AD3 の設定・配線](docs/Instrument_Manual.md#ad3) → [結果の確認](docs/Instrument_Manual.md#results) |

## 対応機器

Pico を治具に使う場合は **Pico 2 無印（Arm 版 MicroPython）** を使用します。AD3 単体でも試験できます。

| 機器 | 用途 | 手順 |
|---|---|---|
| Digilent Analog Discovery 3 | オシロ・ロジアナ・波形生成・通信 | [AD3](docs/Instrument_Manual.md#ad3) |
| Saleae Logic 8 | D0～D7 同時取得・波形解析 | [Logic 2](docs/logic8.md) |
| Raspberry Pi Pico 2 | 通信・異常注入・GPIO・ADC・PIO | [初期設定](docs/pico_setup.md#pico-setup) ／ [ソース](pico/main.py) |
| CMSIS-DAP（Raspberry Pi Debug Probe 等） / SEGGER J-Link | SWD・RAM 操作・ブレークポイント・FW 書込み | [接続](docs/debug.md) ／ [書込み](docs/debug.md#flash) |
| RIGOL DHO802・804・812・814・914・924・914S・924S | オシロ波形取得 | [USB VISA](docs/Instrument_Manual.md#dho) |
| RIGOL DP832 / DP832A | 電圧・電流制限・出力・電圧読出し | [USB VISA](docs/Instrument_Manual.md#power) |
| ALIENTEK DP100 | 電圧・電流制限・出力・電圧／電流読出し | [USB HID](docs/Instrument_Manual.md#dp100) |

## 対応インターフェース

機器側の役割です。— は未対応です。

| 機能 | AD3 | Pico 2 | Logic 8 |
|---|---|---|---|
| UART | 115200、8N1 | 115200、8N1 ／ [8E1 異常送信](docs/faults.md) | — |
| SPI | マスター、Mode 0 | マスター・[スレーブ](docs/pico_io.md#virtual)、Mode 0 ／ [異常送信](docs/faults.md) | — |
| I²C | — | ターゲット 0x50・[NACK](docs/faults.md)（I2CTarget 必須） | — |
| GPIO・ADC | — | [入出力・ADC 3入力](docs/pico_io.md) | — |
| 波形生成 | 矩形波・DC | [PWM・単発・同期出力（最大1,024状態）](docs/pico_io.md)・[指定数パルス](tp/test_timer.py) | — |
| 回転信号 | — | [AB相・Hall](docs/pico_io.md#virtual) | — |
| [相補 PWM](docs/timing.md#pwm)・[応答時間](docs/timing.md#timing) | 同時取得 | — | 同時取得 |

CAN / CAN FD は[拡張案](docs/faults.md#can)だけで、未実装です。外部 LAN は不要です。Logic 2 とは同じ PC の中で通信します。

## 資料の一覧

### 使う人向け

| 目的 | 資料 |
|---|---|
| 測定器を設定する | [測定器設定 JSON リファレンス](docs/rig.md) ／ [設定例](profiles/) |
| 治具（接続基板）で配線する | [接続治具](hardware/README.md) ／ [AD3 の接続](hardware/ad3.md) ／ [TP 別配線カード（HTML）](hardware/wiring.html) |
| 通信異常を試す | [異常注入](docs/faults.md) |
| GPIO・PWM・ADC、仮想周辺機器を使う | [Pico 2 の入出力](docs/pico_io.md) |
| マイコンの内部を読む、FW を書き込む | [SWD](docs/debug.md) |
| 応答時間、周期、デッドタイムを測る | [波形の時間測定](docs/timing.md) |
| 実行オプション、条件の組合せ、連続試験、結果の見方 | [試験の実行と結果](docs/automation.md) |
| 通信が切れたときの出力を知る | [停止時の動作](docs/pico_maintenance.md#stop) |

### 保守・開発する人向け

| 目的 | 資料 |
|---|---|
| AI に作業を依頼する | [AI エージェント向けの入口](AGENTS.md) ／ [TP 作成の指示書](docs/AI_TP_Guide.md) |
| 測定器ドライバを追加する | [ドライバの追加](docs/instruments.md#drivers) |
| Pico のプログラムを変更する | [版管理と更新手順](docs/pico_maintenance.md#update) |
| 基板を設計・発注する | [治具の設計資料](hardware/design.md) ／ [回路図 PDF](hardware/solo/pdf/MTB_Solo_Schematics.pdf) ／ [PCB PDF](hardware/solo/pdf/MTB_Solo_PCB.pdf) ／ [JLCPCB 発注手順](hardware/solo/jlcpcb/README.md) |
| 全体の設計と経緯を知る | [設計資料（HTML）](docs/MTB_Design.html) ／ [変更履歴](CHANGELOG.md) ／ [残っている課題](https://github.com/pekopekojun/mcu-test-bench/issues) |

HTML の資料は、保存してブラウザで開きます。
