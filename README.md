# MCU Test Bench

Cortex-M0～M33 向けの実機統合テスト環境。Python パッケージ名は `mtb`。Python 3.12 / pytest、機器は USB 接続。**PC 模擬試験済み・実機未確認。** [確認状況の一覧](docs/status.md)

<a id="start"></a>

## 最初の実行（機器不要）

Windows の PowerShell で、`requirements.txt` があるフォルダを開きます。まず TP（テストプログラム）を1件実行し、模擬波形と合否を確認します。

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
| 全 TP を模擬実行し Excel と HTML を保存 | `python -m pytest -v tp --reports` |
| 実行せずに[試験仕様](docs/tp_authoring.md)を生成 | `python -m mtb.catalog` → `artifacts/tp_catalog.json` |
| [GUI で手動操作](docs/gui.md) | 初回は `python -m pip install -r requirements-gui.txt`、起動は `python -m mtb.gui` |
| 実機で TP01 を実行 | [AD3 の設定・配線](docs/Instrument_Manual.md#ad3) → [結果の確認](docs/Instrument_Manual.md#results) |

試験は `python -m pytest -q tp --reports` で実行します。パスを省略しても tp が選ばれます。[Pico 単体の配線と実行例](docs/pico_setup.md#bench)

## 対応機器

Pico を治具に使う場合は **Pico 2 無印（Arm 版 MicroPython）** を使用します。AD3 単体でも試験できます。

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

| 機能 | AD3 | Pico 2 | Logic 8 |
|---|---|---|---|
| UART | 115200、8N1 | 115200、8N1 ／ [8E1 異常送信](docs/faults.md) | — |
| SPI | マスター、Mode 0 | マスター・[スレーブ](docs/advanced.md#virtual)、Mode 0 ／ [異常送信](docs/faults.md) | — |
| I²C | — | ターゲット 0x50・[NACK](docs/faults.md)（I2CTarget 必須） | — |
| GPIO・ADC | — | [入出力・ADC 3入力](docs/pico_io.md) | — |
| 波形生成 | 矩形波・DC | [PWM・単発・同期出力（最大1,024状態）](docs/pico_io.md)・[指定数パルス](tp/test_timer.py) | — |
| 回転信号 | — | [AB相・Hall](docs/advanced.md#virtual) | — |
| [相補 PWM](docs/automation.md#pwm)・[応答時間](docs/advanced.md#timing) | 同時取得 | — | 同時取得 |

CAN / CAN FD は[拡張案](docs/faults.md)のみ。外部 LAN は不要。Logic 2 は同じ PC 内で通信する。

## 目的別の資料

| 目的 | 最初に読む資料 | 関連資料 |
|---|---|---|
| 全体を把握する | [説明スライド（HTML）](docs/MTB_Overview.html)（保存してブラウザで開く） | [GUI で動作確認](docs/gui.md) |
| 測定器を設定する | [測定器設定 JSON リファレンス](docs/rig.md) | [設定テンプレート](profiles/) |
| 基板の図面・発注 | [回路図 PDF](hardware/solo/pdf/MTB_Solo_Schematics.pdf) ／ [PCB PDF](hardware/solo/pdf/MTB_Solo_PCB.pdf) | [JLCPCB 実装・発注](hardware/solo/jlcpcb/README.md) |
| MCU ボードを接続する | [Pico 2 1台固定・交換パネル](hardware/README.md) ／ [AD3 接続](hardware/ad3.md) | [TP 別配線カード（HTML）](hardware/wiring.html) |
| 実機を動かす | [測定器操作説明書](docs/Instrument_Manual.md) | [TP 別の配線・設定](docs/instruments.md) ／ [ボード別に用意する DUT 側の処理](dut/agent.h) |
| TP を書く | [TP01 で見るコードと試験仕様の対応](docs/tp_authoring.md) | [仕様 JSON](docs/tp_catalog.json) ／ [AI 用指示書](docs/AI_TP_Guide.md) |
| 試験を自動化する | [初期化・結果と証跡](docs/automation.md) | [要求対応・連続試験・マトリクス](docs/advanced.md) |
| 実機での確認状況を見る | [確認状況](docs/status.md) | [実行環境の記録](docs/automation.md#evidence) |
| AI に作業を依頼する | [AI エージェント向けの入口](AGENTS.md) | [TP 作成の指示書](docs/AI_TP_Guide.md) |
| 機器を追加する | [ドライバ追加](docs/instruments.md#drivers) | [機器設定例](profiles/) |

## 設計と保守

[設計資料](docs/MTB_Design.html) ・ [用語集](docs/glossary.md) ・ [変更履歴](CHANGELOG.md)
