# cortex-m-hil

Cortex-M 向け統合テスト自動化フレームワーク（Python 3.12 / pytest）

**検証状況**　PC 模擬試験済み・実機未確認。対象は Cortex-M0～M33 を想定。ボードごとに配線と DUT（試験対象）の診断処理を用意します。

## 対応機器

標準構成は全機器 USB 接続。外部 LAN は不要です。Logic 2 の API は同じ PC 内で通信します。

| 機器 | PC 接続・制御 | 実装済みの機能 | 設定例 |
|---|---|---|---|
| Digilent Analog Discovery 3（AD3） | USB / WaveForms SDK | オシロ、ロジアナ、矩形波・DC 出力、UART、SPI | [AD3](profiles/ad3.json) |
| Saleae Logic 8 | USB / Logic 2 Automation | ロジアナ（D0～D7 同時取得）、周波数・パルス数・Duty | [接続手順](docs/logic8.md) |
| Raspberry Pi Pico / Pico 2 | USB CDC / MicroPython | [GPIO・PWM・ADC・シーケンス](docs/pico_io.md)、UART、SPI、I²C、パルス生成、通信異常注入 | [通常](profiles/pico.json)・[異常](profiles/pico_faults.json) |
| CMSIS-DAP（Raspberry Pi Debug Probe 等） / SEGGER J-Link | USB / SWD | リセット、停止・再開、メモリ読出し、RAM変数操作、[PackでFW書込み](docs/automation.md) | [接続手順](docs/debug.md) |
| RIGOL DHO802・804・812・814・914・924・914S・924S | USB / VISA / SCPI | オシロ波形取得 | [AD3＋Pico＋DHO](profiles/mixed.json) |
| RIGOL DP832 / DP832A | USB / VISA / SCPI | 電圧・電流制限設定、出力 ON/OFF、電圧読出し | [電源](profiles/power.json) |
| ALIENTEK DP100 | USB HID（USBD） | 電圧・電流制限設定、出力 ON/OFF、電圧・電流読出し | [接続手順](docs/Instrument_Manual.md#dp100)・[設定](profiles/dp100.json) |

## 対応インターフェース

| 種別 | AD3 | Pico | Logic 8 | 条件・用途 |
|---|---|---|---|---|
| UART | 送受信 | 送受信 | — | 115200 bps、8N1、ASCII コマンド |
| SPI | マスター | マスター | — | Mode 0、500 kHz、MSB first |
| SPIスレーブ | — | 1バイト | — | [仮想センサ・Mode 0](docs/advanced.md) |
| エンコーダ・Hall | — | AB相・3信号 | — | [PIO出力](docs/advanced.md) |
| I²C | — | ターゲット | — | 7 bit アドレス 0x50、8 bit レジスタ。I2CTarget 必須 |
| GPIO / ADC | — | 入出力 / ADC 3入力 | — | [Pico 自己試験](tp/test_pico_io.py) |
| PWM / 単発パルス | — | 100 Hz～1 MHz / 1～100000 µs | — | [4本の同期出力にも対応](docs/pico_io.md) |
| パルス生成 | 連続矩形波 | 指定数出力 | — | Pico は 1～20 kHz、1～16 パルス |
| デジタル入力 | ロジアナ | パルス帰還確認 | ロジアナ | [タイマ入力と MCU 計数の照合](tp/test_timer.py) |
| 相補PWM | 同時取得 | — | 同時取得 | [デッドタイム・パルス幅・ジッタ・位相差](docs/automation.md) |
| SWD | — | debugprobe FW | — | [CMSIS-DAP または J-Link で CPU 識別](tp/test_debug.py) |
| CAN / CAN FD | — | — | — | [未実装・拡張案](docs/faults.md) |

「—」は本フレームワークで未対応の機能です。

## 異常注入（Pico）

| 通信 | 注入する異常 | DUT 側の役割 |
|---|---|---|
| UART | パリティ反転、ストップビット異常（8E1） | 受信 |
| SPI | CS 途中解除によるクロック不足、不正データ | スレーブ受信 |
| I²C | 不正なレジスタ値、アドレス NACK | マスター読出し |

[異常検出・正常復帰のテスト例](tp/test_faults.py) ／ [配線と DUT 側の実装](docs/faults.md)

## クイックスタート（実機不要）

リポジトリ直下で実行します。

```sh
python -m pip install -r requirements.txt
python -m pytest -v tp --reports
python -m hil.catalog
```

- 試験仕様　`artifacts/tp_catalog.json`
- 模擬結果　`artifacts/simulation/`（Excel / HTML・判定・操作ログ・波形 PNG / CSV・失敗時の証跡）
- 実機試験　[配線と安全上の注意](docs/instruments.md)を確認し、`--rig` と `--hardware` を指定して TP ファイル単位で実行

## 資料

| 目的 | リンク |
|---|---|
| ドライバ統合試験 | [時間測定・SWD拡張・仮想周辺・要求対応・連続／マトリクス試験](docs/advanced.md) |
| MCU ごとの設定・自動実行 | [Pack 書込み、信号名、初期化、条件待ち、波形解析、レポート](docs/automation.md) |
| 測定器を操作する | [測定器操作説明書（初期設定・操作例・トラブル対処）](docs/Instrument_Manual.md) |
| 全体像をつかむ | [説明スライド（HTML・ダウンロードして開く）](docs/HIL_Overview.html) |
| 機器を接続・追加する | [配線・ドライバ](docs/instruments.md) ／ [Pico セットアップ・従来の試験](docs/pico_setup.md) |
| テストを作成する | [AI 向け指示書](docs/AI_TP_Guide.md) ／ [TP の書き方](docs/tp_authoring.md) ／ [共通 API](hil/api.py) |
| 試験内容を確認する | [テストコード](tp/) ／ [仕様 JSON](docs/tp_catalog.json) |
