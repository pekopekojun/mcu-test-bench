# cortex-m-hil

Cortex-M0～M33 向けの統合テスト環境。Python 3.12 / pytest、機器は USB 接続。**PC 模擬試験済み・実機未確認。**

## 最初の実行（機器不要）

```sh
python -m pip install -r requirements.txt
python -m pytest -v tp --reports
```

出力は `artifacts/simulation/<実行ID>/` の report.html と report.xlsx。試験仕様だけを出す場合は `python -m hil.catalog`。

## 測定器の動作確認（GUI）

```sh
python -m pip install -r requirements.txt -r requirements-gui.txt
python -m hil.gui
```

初期状態は模擬モード。[波形取得・電源操作・実機接続の手順](docs/gui.md)

## 対応機器

信号生成・通信治具は **Pico 2 無印（Arm 版 MicroPython）専用**。

| 機器 | 用途 | 手順 |
|---|---|---|
| Digilent Analog Discovery 3 | オシロ・ロジアナ・波形生成・通信 | [AD3](docs/Instrument_Manual.md#ad3) |
| Saleae Logic 8 | D0～D7 同時取得・波形解析 | [Logic 2](docs/logic8.md) |
| Raspberry Pi Pico 2 | 通信・異常注入・GPIO・ADC・PIO | [MicroPython](docs/pico_setup.md#pico-setup) ／ [ソース](pico/main.py) |
| CMSIS-DAP（Raspberry Pi Debug Probe 等） / SEGGER J-Link | SWD・RAM 操作・ブレークポイント・FW 書込み | [接続](docs/debug.md) ／ [Pack](docs/automation.md) |
| RIGOL DHO802・804・812・814・914・924・914S・924S | オシロ波形取得 | [USB VISA](docs/Instrument_Manual.md#dho) |
| RIGOL DP832 / DP832A | 電圧・電流制限・出力・電圧読出し | [USB VISA](docs/Instrument_Manual.md#power) |
| ALIENTEK DP100 | 電圧・電流制限・出力・電圧／電流読出し | [USB HID](docs/Instrument_Manual.md#dp100) |

## 対応インターフェース

機器側の役割を記載。— は未対応。

| 機能 | AD3 | Pico | Logic 8 |
|---|---|---|---|
| UART | 115200、8N1 | 115200、8N1 ／ [8E1 異常送信](docs/faults.md) | — |
| SPI | マスター、Mode 0 | マスター・[スレーブ](docs/advanced.md)、Mode 0 ／ [異常送信](docs/faults.md) | — |
| I²C | — | ターゲット 0x50・[NACK](docs/faults.md)（I2CTarget 必須） | — |
| GPIO・ADC | — | [入出力・ADC 3入力](docs/pico_io.md) | — |
| 波形生成 | 矩形波・DC | [PWM・単発・同期出力（最大1,024状態）](docs/pico_io.md)・[指定数パルス](tp/test_timer.py) | — |
| 回転信号 | — | [AB相・Hall](docs/advanced.md) | — |
| [相補 PWM](tp/test_complementary.py)・[応答時間](docs/advanced.md) | 同時取得 | — | 同時取得 |

CAN / CAN FD は[拡張案](docs/faults.md)のみ。外部 LAN は不要。Logic 2 は同じ PC 内で通信する。

## 使い方

| 目的 | 最初に読む資料 | 関連資料 |
|---|---|---|
| 全体を把握する | [説明スライド（HTML）](docs/HIL_Overview.html) | [GUI で動作確認](docs/gui.md) |
| 測定器を設定する | [測定器設定 JSON リファレンス](docs/rig.md) | [設定テンプレート](profiles/) |
| 実機を動かす | [測定器操作説明書](docs/Instrument_Manual.md) | [TP 別の配線・設定](docs/instruments.md) ／ [ボード別に用意する DUT 側の処理](dut/agent.h) |
| TP を書く | [TP01 で見るコードと試験仕様の対応](docs/tp_authoring.md) | [仕様 JSON](docs/tp_catalog.json) ／ [AI 用指示書](docs/AI_TP_Guide.md) |
| 試験を自動化する | [初期化・結果と証跡](docs/automation.md) | [要求対応・連続試験・マトリクス](docs/advanced.md) |
| 機器を追加する | [ドライバ追加](docs/instruments.md#drivers) | [機器設定例](profiles/) |
