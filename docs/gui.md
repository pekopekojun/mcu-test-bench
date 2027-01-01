# 測定器チェック GUI

[PC の準備](../README.md#start)後、リポジトリ直下で実行します。インストールは初回だけです。

```sh
python -m pip install -r requirements.txt -r requirements-gui.txt
python -m mtb.gui
```

## まず模擬モードで確認

1. 「模擬」のまま「接続」を押します。
2. 「矩形波を出力」で 16000 Hz、Duty 25 % を指定し、「実行」を押します。
3. 信号を出したまま「オシロで取得」を選び、「実行」を押します。約 16 kHz、Duty 約 25% の波形を確認します。
4. 「PNG・CSV を保存」を押します。保存先は `artifacts/gui/simulation/<日時>/` です。
5. 「全出力停止・切断」を押します。

## USB 接続で実機を確認

[測定器設定 JSON リファレンス](rig.md)で、使用する機器の設定項目を確認できます。

[機器別の準備](Instrument_Manual.md)に従い、ドライバ、配線、機器設定を用意します。pytest や他の制御ソフトから同時に操作しないでください。

1. 機器本体の出力 OFF と配線、許容電圧・電流を確認します。
2. 「実機設定を選択…」で設定 JSON を指定し、「接続」で対象機器を確認します。起動時に `profiles/*.local.json` も一覧に表示されます。
3. 操作と設定値を選び、「実行」を押します。波形の保存先は `artifacts/gui/hardware/<日時>/` です。

## 操作が見つからないとき

GUI は機器設定の `roles` に割り当てた操作を表示します。`--dut` のボード設定は読み込みません。端子は番号で指定します。

| 操作 | 必要な役割 | 機器・入力例 |
|---|---|---|
| 矩形波・直流の出力 | `awg` | AD3。変更前に「信号 OFF」 |
| オシロで取得 | `scope` | AD3 または [DHO](Instrument_Manual.md#dho)。DHO は本体でトリガを設定 |
| DHO の現在値を読む | `scope` | [DHO 単体](../profiles/dho.json) の周波数と PDUTy 生値を表示。再取得なし |
| ロジアナで取得 | `logic` | AD3 または [Logic 8](logic8.md)。複数入力は `0,1` |
| 電源 ON・実測値の読出し | `power` | [DP832 系](Instrument_Manual.md#power) は電圧、[DP100](Instrument_Manual.md#dp100) は電圧と電流。変更前に「電源 OFF」 |
| UART・SPI 送受信 | `uart` / `spi` | AD3 または Pico 2。UART は `PING`、SPI は16進数 `A5 5A` など |
| GPIO 入力・ADC | `gpio` / `adc` | [Pico 2 実機](pico_io.md)。GP21 は `21`、GP26 は `26`。GPIO は入力に切り替わる |
| CPUID 読出し | `debug` | [CMSIS-DAP / J-Link](debug.md)。機器設定に `target` が必要 |

<a id="input"></a>

数値の書式や範囲の誤りは機器へ送る前に「入力エラー」と表示します。接続と出力中の信号はそのまま維持されます。

波形は「実行」ごとに1回取得します。自動で合否を判定する場合は [TP](tp_authoring.md) を使います。

**取得後も出力は続きます。** 作業後に「全出力停止・切断」を押します。切断・終了・機器操作エラー時には GUI から開始した出力の停止を試みます。通信中は操作完了まで待つため、緊急時や通信異常時は機器本体で停止してください。
